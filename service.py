"""Bot va Mini App umumiy biznes-mantiq: vazifa yaratish va ishni baholash."""
import asyncio
import logging

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

import archive
import config as cfg
import badges
import db
import deadline as dl


def fmt_points(v) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


def late_note(t) -> str:
    """O'quvchiga muddatdan keyin nima bo'lishini tushuntiradi."""
    if not t["deadline_at"]:
        return ""
    if t["late_mode"] == "block":
        return "\n🔒 Muddatdan keyin topshirib bo'lmaydi."
    if t["late_penalty"]:
        return f"\n⚠️ Muddatdan keyin topshirsangiz, −{t['late_penalty']} ball ayriladi."
    return "\n⚠️ Muddatdan keyin topshirsangiz, «kechikdi» deb belgilanadi."


def webapp_button():
    import webapp  # kech import: webapp bu modulni ishlatadi
    url = webapp.webapp_url()
    return [InlineKeyboardButton(text="📱 Ilovada ochish", web_app=WebAppInfo(url=url))] if url else []


def task_keyboard(task_id: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="📤 Topshirish", callback_data=f"submit:{task_id}")]]
    app = webapp_button()
    if app:
        rows.append(app)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def can_submit(t, prev, class_id=...) -> tuple[bool, bool, str]:
    """O'quvchi shu vazifani hozir topshira oladimi? Qaytaradi: (mumkinmi, kechikkanmi, sabab).
    class_id berilsa, vazifa shu sinfga tegishli ekani ham tekshiriladi."""
    if not t or not t["active"]:
        return False, False, "Bu vazifa yopilgan."
    if class_id is not ... and not db.for_user(t, class_id):
        return False, False, "Bu vazifa sizning sinfingiz uchun emas."
    if prev and prev["status"] == "pending":
        return False, False, "Ishingiz tekshirilmoqda, kuting."
    if prev and prev["status"] == "graded":
        return False, False, f"Siz allaqachon topshirgansiz. Baho: {prev['grade']}"
    if prev and prev["status"] == "redo":  # qaytarilgan ishni qayta topshirish: muddat bilan jazolanmaydi
        return True, bool(prev["late"]), ""
    if dl.is_overdue(t["deadline_at"]):
        if t["late_mode"] == "block":
            return False, True, "Muddat tugagan, bu vazifani topshirish yopilgan."
        return True, True, ""
    return True, False, ""


async def send_file(bot: Bot, chat_id: int, file_id: str, kind: str, caption: str | None = None, **kw):
    if kind == "photo":
        return await bot.send_photo(chat_id, file_id, caption=caption, **kw)
    return await bot.send_document(chat_id, file_id, caption=caption, **kw)


async def _deliver(bot: Bot, ids, text: str, kb=None, files=()) -> list[int]:
    """Matnni (va fayllarni) o'quvchilarga yuboradi. Qaytaradi: xabar yetib borgan foydalanuvchilar."""
    got = []
    for uid in ids:
        if cfg.is_admin(uid):
            continue
        try:
            await bot.send_message(uid, text, reply_markup=kb)
            got.append(uid)
        except Exception:
            await asyncio.sleep(0.04)
            continue
        for f in files:
            try:
                await send_file(bot, uid, f["file_id"], f["kind"])
            except Exception:
                pass
        await asyncio.sleep(0.04)  # Telegram chegarasidan oshmaslik uchun
    return got


async def _send_many(bot: Bot, ids, text: str, kb=None) -> int:
    return len(await _deliver(bot, ids, text, kb))


QUICK_GOOD = ["Zo'r ish! 👏", "Barakalla!", "Yaxshi, lekin batafsilroq yozing", "Xatolar bor, e'tiborliroq bo'ling", "Yechim to'g'ri ✅"]
QUICK_REDO = ["Yechimni to'liq ko'rsating", "Rasm aniq emas, qayta yuboring", "Hisoblashda xato bor, tekshiring", "Vazifa shartiga to'liq javob bering", "Muddatga ulgurib qayta topshiring"]


async def add_teacher(bot: Bot, who: str) -> tuple[str, str | None]:
    """ID yoki @username bo'yicha o'qituvchi qo'shadi. Qaytaradi: (ok | notfound | owner, ism)."""
    u = db.find_user(who)
    if not u:
        return "notfound", None
    if cfg.is_owner(u["id"]):
        return "owner", u["full_name"]
    db.add_teacher(u["id"], u["full_name"])
    db.set_user_class(u["id"], None)
    cfg.set_teachers(t["id"] for t in db.list_teachers())
    try:
        import ui
        await bot.send_message(u["id"], "👨‍🏫 Sizga o'qituvchi huquqi berildi. Menyu yangilandi.", reply_markup=ui.admin_menu())
    except Exception:
        pass
    return "ok", u["full_name"]


async def remove_teacher(bot: Bot, user_id: int) -> bool:
    if not db.remove_teacher(user_id):
        return False
    cfg.set_teachers(t["id"] for t in db.list_teachers())
    try:
        import ui
        await bot.send_message(user_id, "O'qituvchi huquqingiz olib tashlandi.", reply_markup=ui.student_menu())
    except Exception:
        pass
    return True


FB_KINDS = {"problem": "🐞 Muammo", "idea": "💡 Taklif"}
FB_STATUS = {"new": "🆕 Yangi", "seen": "👀 Ko'rildi", "done": "✅ Hal qilindi"}


def feedback_receivers(role: str) -> list[int]:
    """Murojaat kimga boradi: o'quvchiniki – hamma o'qituvchilarga, o'qituvchiniki – egalarga."""
    return sorted(cfg.ADMIN_IDS if role == "student" else cfg.OWNER_IDS)


async def send_feedback(bot: Bot, user_id: int, kind: str, text: str, file_id: str | None = None) -> tuple[str, int]:
    """Murojaatni saqlaydi va qabul qiluvchilarga xabar beradi. Qaytaradi: (holat, id).
    holat: ok | empty | too_long | bad_kind | limit"""
    text = (text or "").strip()
    if kind not in FB_KINDS:
        return "bad_kind", 0
    if not text:
        return "empty", 0
    if len(text) > 3000:
        return "too_long", 0
    if db.recent_feedback_count(user_id) >= 5:
        return "limit", 0
    role = "teacher" if cfg.is_admin(user_id) else "student"
    fid = db.add_feedback(user_id, role, kind, text, file_id)
    u = db.get_feedback(fid)
    who = u["full_name"] or str(user_id)
    head = f"💬 Yangi murojaat #{fid}\n{FB_KINDS[kind]} · {'👨‍🏫 o‘qituvchi' if role == 'teacher' else '🎓 o‘quvchi'}: {who}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="↩️ Javob berish", callback_data=f"fb:reply:{fid}"),
        InlineKeyboardButton(text="✅ Hal qilindi", callback_data=f"fb:done:{fid}"),
    ]])
    for rid in feedback_receivers(role):
        if rid == user_id:
            continue
        try:
            if file_id:
                await bot.send_photo(rid, file_id, caption=f"{head}\n\n{text}"[:1000], reply_markup=kb)
            else:
                await bot.send_message(rid, f"{head}\n\n{text}", reply_markup=kb)
        except Exception:
            pass
    return "ok", fid


async def answer_feedback(bot: Bot, fid: int, reply: str | None, done: bool = True) -> str:
    """Murojaatga javob beradi (yozgan odamga yuboriladi) yoki holatini o'zgartiradi. Qaytaradi: ok | missing | empty."""
    f = db.get_feedback(fid)
    if not f:
        return "missing"
    reply = (reply or "").strip()
    if reply:
        db.set_feedback(fid, "done" if done else "seen", reply)
        try:
            await bot.send_message(
                f["user_id"],
                f"💬 Murojaatingizga javob ({FB_KINDS.get(f['kind'], '')} #{fid})\n\nSiz yozgansiz:\n«{f['text'][:300]}»\n\n↩️ Javob: {reply}",
            )
        except Exception:
            pass
        return "ok"
    if not done:
        return "empty"
    db.set_feedback(fid, "done")
    return "ok"


async def send_announcement(bot: Bot, text: str) -> tuple[int, int]:
    """E'lonni hamma o'quvchilarga yuboradi va tarixga yozadi. (e'lon id, yuborilganlar soni)."""
    sent = await _send_many(bot, db.broadcast_ids(bool(cfg.group_id)), f"📣 E'lon\n\n{text}")
    return db.add_announcement(text, sent), sent


async def create_task(bot: Bot, title: str, description: str, deadline: str | None,
                      late_mode: str = "mark", late_penalty: int = 0, files=None, class_id: int | None = None) -> tuple[int, int]:
    """Vazifa yaratadi, arxivga yozadi va o'quvchilarga yuboradi. (vazifa id, yuborilganlar soni)."""
    shown, at = dl.parse(deadline)
    late_mode = late_mode if late_mode in ("mark", "block") else "mark"
    late_penalty = max(0, min(int(late_penalty or 0), 5))
    class_id = class_id if db.get_class(class_id) else None
    task_id = db.add_task(title, description, shown, at, late_mode, late_penalty, class_id)
    archive.fire(archive.log_task(bot, task_id))
    t = db.get_task(task_id)
    text = f"📢 Yangi vazifa!\n\n{title}\n\n{description}"
    if shown:
        text += f"\n\n⏰ Muddat: {shown}" + late_note(t)
    if files:
        db.add_files("task", task_id, files)
        text += f"\n\n📎 Biriktirilgan fayllar: {len(files)} ta"
    rows = db.get_files("task", task_id)
    sent = len(await _deliver(bot, db.broadcast_ids(bool(cfg.group_id), class_id), text, task_keyboard(task_id), rows))
    return task_id, sent


async def update_task(bot: Bot, task_id: int, title: str, description: str, deadline: str | None,
                      late_mode: str, late_penalty: int, notify: bool, class_id=...) -> tuple[str, int]:
    """Vazifani tahrirlaydi. Muddat o'zgargan bo'lsa, topshirmagan o'quvchilarga xabar yuboradi (notify bo'lsa)."""
    old = db.get_task(task_id)
    if not old:
        return "missing", 0
    shown, at = dl.parse(deadline)
    late_mode = late_mode if late_mode in ("mark", "block") else "mark"
    late_penalty = max(0, min(int(late_penalty or 0), 5))
    changed = at != old["deadline_at"] or shown != old["deadline"]
    if class_id is not ... and not db.get_class(class_id):
        class_id = None
    class_changed = class_id is not ... and (class_id or None) != (old["class_id"] or None)
    db.update_task(task_id, title, description, shown, at, late_mode, late_penalty, reset_reminders=changed, class_id=class_id)
    notified = 0
    t = db.get_task(task_id)
    if notify and class_changed:  # yangi auditoriyaga vazifa to'liq yuboriladi
        text = f"📢 Yangi vazifa!\n\n{title}\n\n{description}" + (f"\n\n⏰ Muddat: {shown}" + late_note(t) if shown else "")
        ids = db.users_needing_task(task_id, db.broadcast_ids(bool(cfg.group_id), t["class_id"]))
        return "ok", len(await _deliver(bot, ids, text, task_keyboard(task_id), db.get_files("task", task_id)))
    if notify and changed:
        text = f"📝 «{title}» vazifasi yangilandi.\n" + (f"⏰ Yangi muddat: {shown}" + late_note(t) if shown else "⏰ Muddat olib tashlandi.")
        ids = db.users_needing_task(task_id, db.broadcast_ids(bool(cfg.group_id), t["class_id"]))
        notified = await _send_many(bot, ids, text, task_keyboard(task_id))
    return "ok", notified


async def apply_review(bot: Bot, sub_id: int, grade: str, comment: str | None) -> tuple[str, bool]:
    """Ishni baholaydi yoki qaytaradi va o'quvchiga xabar yuboradi.

    grade: "1".."10" yoki "redo". Qaytaradi: (holat, o'quvchiga yuborildimi);
    holat: "ok" | "already" (ish allaqachon tekshirilgan) | "need_comment" | "bad_grade".
    """
    s = db.get_submission(sub_id)
    if not s or s["status"] != "pending":
        return "already", False
    if grade != "redo" and grade not in {str(i) for i in range(1, 11)}:
        return "bad_grade", False
    comment = (comment or "").strip() or None
    if grade == "redo" and not comment:
        return "need_comment", False

    redo_kb = None
    before = badges.earned_ids(s["user_id"])
    if grade == "redo":
        db.review_submission(s["id"], "redo", None, comment)
        text = f"🔁 «{s['task_title']}» vazifangizni qayta topshiring."
        if comment:
            text += f"\n💬 O'qituvchi izohi: {comment}"
        redo_kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="📤 Qayta topshirish", callback_data=f"submit:{s['task_id']}")]]
        )
    else:
        db.review_submission(s["id"], "graded", grade, comment)
        text = f"✅ «{s['task_title']}» vazifangiz tekshirildi.\nBaho: {grade}/10"
        t = db.get_task(s["task_id"])
        if s["late"] and t and t["late_penalty"]:
            text += f"\n⏰ Kechikkani uchun −{t['late_penalty']} ball ayirildi"
        text += f"\n⭐ Jami ballingiz: {fmt_points(db.student_summary(s['user_id'])['points'])}"
        if comment:
            text += f"\n💬 Izoh: {comment}"
        for b in badges.new_badges(before, s["user_id"]):
            text += f"\n\n🎖 Yangi nishon: {b['emoji']} {b['title']}!"
    archive.fire(archive.log_review(bot, s["id"]))
    try:
        await bot.send_message(s["user_id"], text, reply_markup=redo_kb)
        return "ok", True
    except Exception:
        logging.info("O'quvchi %s ga baho xabarini yuborib bo'lmadi", s["user_id"])
        return "ok", False


async def change_review(bot: Bot, sub_id: int, grade: str, comment: str | None) -> tuple[str, bool]:
    """Allaqachon tekshirilgan ishning bahosini yoki izohini o'zgartiradi, o'quvchiga xabar yuboradi.
    Faqat o'quvchining shu vazifadagi OXIRGI ishi o'zgartiriladi. Holat: ok | missing | pending | not_latest |
    bad_grade | need_comment | same."""
    s = db.get_submission(sub_id)
    if not s:
        return "missing", False
    if s["status"] == "pending":
        return "pending", False
    last = db.get_user_submission(s["task_id"], s["user_id"])
    if not last or last["id"] != s["id"]:
        return "not_latest", False
    if grade != "redo" and grade not in {str(i) for i in range(1, 11)}:
        return "bad_grade", False
    comment = (comment or "").strip() or None
    if grade == "redo" and not comment:
        return "need_comment", False
    new_status = "redo" if grade == "redo" else "graded"
    if new_status == s["status"] and (s["grade"] or None) == (None if grade == "redo" else grade) and (s["comment"] or None) == comment:
        return "same", False
    db.review_submission(s["id"], new_status, None if grade == "redo" else grade, comment)
    archive.fire(archive.log_review(bot, s["id"]))
    redo_kb = None
    if new_status == "redo":
        text = f"🔁 «{s['task_title']}» vazifangiz qayta topshirishga qaytarildi."
        if comment:
            text += f"\n💬 O'qituvchi izohi: {comment}"
        redo_kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="📤 Qayta topshirish", callback_data=f"submit:{s['task_id']}")]]
        )
    else:
        old = f"{s['grade']}/10" if s["status"] == "graded" else "qaytarilgan edi"
        text = f"✏️ «{s['task_title']}» bahosi o'zgartirildi: {old} → {grade}/10"
        t = db.get_task(s["task_id"])
        if s["late"] and t and t["late_penalty"]:
            text += f"\n⏰ Kechikkani uchun −{t['late_penalty']} ball ayiriladi"
        text += f"\n⭐ Jami ballingiz: {fmt_points(db.student_summary(s['user_id'])['points'])}"
        if comment:
            text += f"\n💬 Izoh: {comment}"
    try:
        await bot.send_message(s["user_id"], text, reply_markup=redo_kb)
        return "ok", True
    except Exception:
        return "ok", False
