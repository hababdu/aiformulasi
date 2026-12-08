import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonWebApp,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from dotenv import load_dotenv

import admin_setup
import archive
import feedback
import config as cfg
import db
import keepalive
import deadline as dl
import persist
import reminders
import service
import stats
import ui
import webapp
from ui import (
    BTN_ADMIN_TASKS,
    BTN_NEWTASK,
    BTN_PENDING,
    BTN_RESULTS,
    BTN_STUDENTS,
    BTN_TASKS,
    MENU_BUTTONS,
    NOT_CMD,
    NOT_MENU,
    TEXT_OR_SKIP,
    admin_menu,
    cancel_kb,
    student_menu,
)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = cfg.ADMIN_IDS

router = Router()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# ======================= FSM =======================
class NewTask(StatesGroup):
    title = State()
    description = State()
    deadline = State()
    audience = State()


class Submit(StatesGroup):
    waiting = State()


class Review(StatesGroup):
    comment = State()


# ======================= GURUH: o'quvchilarni yig'ish =======================
# Telegram botlarga guruh a'zolarining ro'yxatini bermaydi, shuning uchun a'zolar
# kirish/chiqish hodisalaridan, guruhdagi xabarlardan va /start paytidagi tekshiruvdan yig'iladi.
MEMBER_STATUSES = {"creator", "administrator", "member"}


def _in_chat(cm) -> bool:
    return cm.status in MEMBER_STATUSES or (
        cm.status == "restricted" and getattr(cm, "is_member", False)
    )


def _is_student(u) -> bool:
    return bool(u) and not u.is_bot and not is_admin(u.id)


def is_group(chat_id: int) -> bool:
    """O'quvchilar guruhi admin tomonidan botning o'zida ulanadi (cfg.group_id)."""
    return bool(cfg.group_id) and chat_id == cfg.group_id


async def _track(bot: Bot, u, in_group: bool) -> None:
    """A'zolik holatini yozadi; o'zgargan bo'lsa, kanalga arxiv xabari yuboradi."""
    if _is_student(u) and db.set_in_group(u.id, u.full_name, u.username, in_group):
        archive.fire(archive.log_student(bot, u.full_name, u.username, in_group))


# Guruh handlerlari boshqalardan oldin turishi kerak.
@router.chat_member(F.func(lambda e: is_group(e.chat.id)))
async def group_member_update(event: ChatMemberUpdated, bot: Bot):
    await _track(bot, event.new_chat_member.user, _in_chat(event.new_chat_member))


@router.message(F.func(lambda m: is_group(m.chat.id)))
async def group_message(message: Message, bot: Bot):
    await _track(bot, message.from_user, True)
    for m in message.new_chat_members or []:
        await _track(bot, m, True)
    await _track(bot, message.left_chat_member, False)


async def refresh_membership(bot: Bot, u) -> None:
    """/start bosgan foydalanuvchining guruh a'zoligini Telegramdan so'rab tekshiradi."""
    if not cfg.group_id or not _is_student(u):
        return
    try:
        cm = await bot.get_chat_member(cfg.group_id, u.id)
    except Exception:
        logging.warning("Guruh a'zoligini tekshirib bo'lmadi: %s", u.id)
        return
    await _track(bot, u, _in_chat(cm))


@router.message(Command("students"), F.func(lambda m: is_admin(m.from_user.id)))
@router.message(F.text == BTN_STUDENTS, F.func(lambda m: is_admin(m.from_user.id)))
async def admin_students(message: Message, bot: Bot, state: FSMContext):
    await state.clear()
    if not cfg.group_id:
        await message.answer("Guruh ulanmagan. «⚙️ Sozlamalar» tugmasi orqali guruhni ulang.")
        return
    rows = db.group_members()
    try:
        total = await bot.get_chat_member_count(cfg.group_id)
    except Exception:
        total = None
    started = sum(1 for r in rows if r["started"])
    head = f"👥 Ro'yxatda: {len(rows)} ta o'quvchi (botni ishga tushirgan: {started})"
    if total is not None:
        head += f"\nGuruhda jami: {total} ta a'zo (admin va botlar bilan)"
    head += (
        "\nGuruhda yozmagan va botni ishga tushirmagan a'zolar ro'yxatda ko'rinmaydi: "
        "Telegram botga a'zolar ro'yxatini bermaydi."
    )
    lines = [
        f"{i}. {r['full_name']}"
        + (f" (@{r['username']})" if r["username"] else "")
        + ("" if r["started"] else " ⚠️ botni ishga tushirmagan")
        for i, r in enumerate(rows, 1)
    ]
    text = head + ("\n\n" + "\n".join(lines) if lines else "")
    for i in range(0, len(text), 4000):
        await message.answer(text[i : i + 4000])


# ======================= /start =======================
@router.message(CommandStart())
async def start(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    u = message.from_user
    db.upsert_user(u.id, u.full_name, u.username, started=True)
    await refresh_membership(bot, u)
    if is_admin(u.id):
        await message.answer(
            "Salom, o'qituvchi! 👨‍🏫\n\n"
            "Quyidagi tugmalardan foydalaning. Birinchi marta bo'lsa, «⚙️ Sozlamalar» "
            "orqali yopiq kanal va o'quvchilar guruhini ulang.",
            reply_markup=admin_menu(),
        )
    else:
        await message.answer(
            f"Salom, {u.first_name}! 👋\n"
            "Bu yerda vazifalarni topshirishingiz va natijalarni ko'rishingiz mumkin.",
            reply_markup=student_menu(),
        )


# ======================= TEACHER: yangi vazifa =======================
@router.message(Command("newtask"), F.func(lambda m: is_admin(m.from_user.id)))
@router.message(F.text == BTN_NEWTASK, F.func(lambda m: is_admin(m.from_user.id)))
async def newtask_start(message: Message, state: FSMContext):
    await state.set_state(NewTask.title)
    await message.answer("Vazifa nomini yozing:", reply_markup=cancel_kb())


@router.message(NewTask.title, F.text, NOT_MENU, NOT_CMD)
async def newtask_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text.strip())
    await state.set_state(NewTask.description)
    await message.answer("Vazifa tavsifini yozing (nima qilish kerak):", reply_markup=cancel_kb())


@router.message(NewTask.description, F.text, NOT_MENU, NOT_CMD)
async def newtask_desc(message: Message, state: FSMContext):
    await state.update_data(description=message.text.strip())
    await state.set_state(NewTask.deadline)
    await message.answer(
        "Topshirish muddatini yozing (masalan: 25.12.2026 18:00) yoki tugmani bosing:",
        reply_markup=cancel_kb("⏭ Muddatsiz"),
    )


@router.message(NewTask.deadline, F.text, NOT_MENU, TEXT_OR_SKIP)
async def newtask_deadline(message: Message, state: FSMContext, bot: Bot):
    deadline = None if message.text.strip() == "/skip" else message.text.strip()
    await finish_newtask(bot, message.chat.id, state, deadline)


@router.callback_query(F.data.startswith("aud:"), NewTask.audience)
async def newtask_audience(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await cb.answer()
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    await finish_newtask(bot, cb.message.chat.id, state, data.get("deadline"), int(cb.data.split(":")[1]))


@router.callback_query(F.data == "skip", NewTask.deadline)
async def newtask_deadline_skip(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await cb.answer()
    await finish_newtask(bot, cb.message.chat.id, state, None)


async def finish_newtask(bot: Bot, chat_id: int, state: FSMContext, deadline: str | None, class_id: int | None = None):
    classes = db.list_classes()
    if classes and class_id is None and (await state.get_state()) != NewTask.audience.state:
        # sinflar bor: vazifa kimga ekanini so'raymiz
        await state.update_data(deadline=deadline)
        await state.set_state(NewTask.audience)
        rows = [[InlineKeyboardButton(text="👥 Hamma o'quvchilarga", callback_data="aud:0")]] + [
            [InlineKeyboardButton(text=f"🎓 {k['name']} ({k['students']} ta)", callback_data=f"aud:{k['id']}")] for k in classes
        ] + [[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")]]
        await bot.send_message(chat_id, "Vazifa kimga beriladi?", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return
    data = await state.get_data()
    await state.clear()
    await bot.send_message(chat_id, "Vazifa yaratilmoqda, o'quvchilarga yuborilmoqda...")
    deadline = data.get("deadline", deadline) if class_id is not None else deadline
    task_id, sent = await service.create_task(bot, data["title"], data["description"], deadline, class_id=class_id or None)
    note = ""
    if deadline and dl.parse(deadline)[1] is None:
        note = ("\n⚠️ Muddat sana sifatida o'qilmadi, shuning uchun eslatma va kechikish nazorati ishlamaydi. "
                "Format: 25.12.2026 18:00")
    await bot.send_message(chat_id, f"✅ Vazifa #{task_id} yaratildi.\n📨 {sent} ta o'quvchiga yuborildi.{note}")


# ======================= TEACHER: ro'yxatlar =======================
def tasks_view():
    """Faol vazifalar matni va har biri uchun «Yopish» tugmasi."""
    tasks = db.active_tasks()
    if not tasks:
        return "Faol vazifalar yo'q.", None
    pend = db.pending_count_by_task()
    lines = [
        f"#{t['id']} – {t['title']} (tekshirilmagan: {pend.get(t['id'], 0)})"
        for t in tasks
    ]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔒 Yopish: #{t['id']} {t['title'][:30]}",
                    callback_data=f"close:{t['id']}",
                )
            ]
            for t in tasks
        ]
    )
    return "\n".join(lines), kb


@router.message(Command("tasks"), F.func(lambda m: is_admin(m.from_user.id)))
@router.message(F.text == BTN_ADMIN_TASKS, F.func(lambda m: is_admin(m.from_user.id)))
async def admin_tasks(message: Message, state: FSMContext):
    await state.clear()
    text, kb = tasks_view()
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("close:"))
async def on_close(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        await cb.answer("Faqat o'qituvchi uchun", show_alert=True)
        return
    ok = db.close_task(int(cb.data.split(":")[1]))
    await cb.answer("✅ Vazifa yopildi." if ok else "Bunday vazifa topilmadi.")
    text, kb = tasks_view()
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass


@router.message(Command("close"), F.func(lambda m: is_admin(m.from_user.id)))
async def admin_close(message: Message):
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Foydalanish: /close <vazifa_id>")
        return
    ok = db.close_task(int(parts[1]))
    await message.answer("✅ Vazifa yopildi." if ok else "Bunday vazifa topilmadi.")


def review_keyboard(sub_id: int) -> InlineKeyboardMarkup:
    def row(nums):
        return [InlineKeyboardButton(text=str(g), callback_data=f"grade:{sub_id}:{g}") for g in nums]

    redo = [InlineKeyboardButton(text="🔁 Qayta topshirsin", callback_data=f"grade:{sub_id}:redo")]
    return InlineKeyboardMarkup(inline_keyboard=[row(range(10, 5, -1)), row(range(5, 0, -1)), redo])


async def send_submission(bot: Bot, chat_id: int, sub_id: int, left: int = 0):
    s = db.get_submission(sub_id)
    if not s:
        return
    who = s["full_name"] + (f" (@{s['username']})" if s["username"] else "")
    header = f"📝 #{s['id']} | {s['task_title']}\n👤 {who}\n"
    if left:
        header += f"📥 Navbatda yana {left} ta\n"
    body = s["text"] or ""
    kb = review_keyboard(s["id"])
    extras = db.get_files("sub", s["id"])[1:]
    for i, f in enumerate(extras, 2):  # qo'shimcha fayllar baho tugmalaridan oldin
        try:
            await service.send_file(bot, chat_id, f["file_id"], f["kind"], caption=f"📎 #{s['id']} · {i}-fayl")
        except Exception:
            pass
    if s["content_type"] == "photo":
        await bot.send_photo(chat_id, s["file_id"], caption=(header + body)[:1024], reply_markup=kb)
    elif s["content_type"] == "document":
        await bot.send_document(chat_id, s["file_id"], caption=(header + body)[:1024], reply_markup=kb)
    else:
        await bot.send_message(chat_id, (header + "\n" + body)[:4096], reply_markup=kb)


@router.message(Command("pending"), F.func(lambda m: is_admin(m.from_user.id)))
@router.message(F.text == BTN_PENDING, F.func(lambda m: is_admin(m.from_user.id)))
async def admin_pending(message: Message, bot: Bot, state: FSMContext):
    await state.clear()
    await send_next_pending(bot, message.chat.id)


async def send_next_pending(bot: Bot, chat_id: int, after_review: bool = False):
    """Tekshirilmagan ishlardan faqat bittasini yuboradi; keyingisi shu ish baholangach chiqadi."""
    rows = db.pending_submissions()
    if not rows:
        await bot.send_message(
            chat_id, "Hammasi tekshirildi 🎉" if after_review else "Tekshirilmagan ishlar yo'q 🎉"
        )
        return
    await send_submission(bot, chat_id, rows[0]["id"], left=len(rows) - 1)


# ======================= TEACHER: baholash =======================
@router.callback_query(F.data.startswith("grade:"))
async def on_grade(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        await cb.answer("Faqat o'qituvchi uchun", show_alert=True)
        return
    _, sub_id, grade = cb.data.split(":")
    s = db.get_submission(int(sub_id))
    if not s or s["status"] != "pending":
        await _mark_card(cb.bot, cb.message.chat.id, cb.message.message_id, s)  # eski tugmalarni olib tashlaymiz
        await cb.answer("Bu ish allaqachon tekshirilgan.", show_alert=True)
        return
    await state.set_state(Review.comment)
    await state.update_data(
        sub_id=int(sub_id), grade=grade, card_chat=cb.message.chat.id, card_msg=cb.message.message_id
    )
    if grade == "redo":
        # Qaytarilgan ishda izoh majburiy: o'quvchi nimani tuzatishini bilishi kerak.
        await cb.message.answer(
            "🔁 Qayta topshirish. O'quvchiga nimani tuzatish kerakligini yozing yoki tayyor izohni tanlang:",
            reply_markup=quick_kb(True),
        )
    else:
        await cb.message.answer(
            f"Baho: {grade}/10. Izoh yozing yoki tayyor izohni tanlang:", reply_markup=quick_kb(False)
        )
    await cb.answer()


def quick_kb(redo: bool):
    """Tayyor izohlar: bosilsa, shu izoh bilan baholanadi."""
    items = service.QUICK_REDO if redo else service.QUICK_GOOD
    rows = [[InlineKeyboardButton(text=t, callback_data=f"qc:{i}")] for i, t in enumerate(items)]
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")])
    if not redo:
        rows.insert(-1, [InlineKeyboardButton(text="⏭ Izohsiz", callback_data="skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("qc:"), Review.comment)
async def on_quick_comment(cb: CallbackQuery, state: FSMContext, bot: Bot):
    redo = (await state.get_data()).get("grade") == "redo"
    items = service.QUICK_REDO if redo else service.QUICK_GOOD
    try:
        comment = items[int(cb.data.split(":")[1])]
    except (ValueError, IndexError):
        await cb.answer()
        return
    await cb.answer()
    await finish_review(bot, cb.message.chat.id, state, comment)


@router.message(Review.comment, F.text, NOT_MENU, TEXT_OR_SKIP)
async def on_comment(message: Message, state: FSMContext, bot: Bot):
    comment = None if message.text.strip() == "/skip" else message.text.strip()
    if comment is None and (await state.get_data()).get("grade") == "redo":
        await message.answer("Qaytarilgan ishga izoh yozing: o'quvchi nimani tuzatishini bilishi kerak.", reply_markup=cancel_kb())
        return
    await finish_review(bot, message.chat.id, state, comment)


@router.callback_query(F.data == "skip", Review.comment)
async def on_comment_skip(cb: CallbackQuery, state: FSMContext, bot: Bot):
    if (await state.get_data()).get("grade") == "redo":
        await cb.answer("Qaytarilgan ishga izoh yozish kerak.", show_alert=True)
        return
    await cb.answer()
    await finish_review(bot, cb.message.chat.id, state, None)


async def _mark_card(bot: Bot, chat_id: int, message_id: int, s) -> None:
    """Tekshirilgan ish kartasidagi baho tugmalarini bitta natija tugmasiga almashtiradi,
    shunda eski kartalar bosib ketilmaydi."""
    if not s:
        return
    label = f"✅ Baho: {s['grade']}/10" if s["status"] == "graded" else "🔁 Qaytarilgan" if s["status"] == "redo" else None
    if not label:
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data="noop")]])
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=kb)
    except Exception:
        pass


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer("Bu ish tekshirilgan. Ro'yxat: «✅ Tekshirilganlar»")


async def finish_review(bot: Bot, chat_id: int, state: FSMContext, comment: str | None):
    data = await state.get_data()
    await state.clear()
    status, delivered = await service.apply_review(bot, data["sub_id"], data["grade"], comment)
    if status == "already":
        await bot.send_message(chat_id, "Bu ish allaqachon tekshirilgan.")
        return
    if data.get("card_msg"):
        await _mark_card(bot, data["card_chat"], data["card_msg"], db.get_submission(data["sub_id"]))
    await bot.send_message(
        chat_id, "Natija o'quvchiga yuborildi ✅" if delivered else "Saqlandi, lekin o'quvchiga xabar yuborib bo'lmadi."
    )
    await send_next_pending(bot, chat_id, after_review=True)  # keyingi ish


# ======================= STUDENT: vazifalar =======================
@router.message(F.text == BTN_TASKS)
async def student_tasks(message: Message, state: FSMContext):
    await state.clear()
    tasks = db.active_tasks(db.user_class(message.from_user.id))
    if not tasks:
        await message.answer("Hozircha faol vazifalar yo'q.")
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t["title"], callback_data=f"task:{t['id']}")]
            for t in tasks
        ]
    )
    await message.answer("Vazifani tanlang:", reply_markup=kb)


@router.callback_query(F.data.startswith("task:"))
async def show_task(cb: CallbackQuery):
    t = db.get_task(int(cb.data.split(":")[1]))
    if not t or (not is_admin(cb.from_user.id) and not db.for_user(t, db.user_class(cb.from_user.id))):
        await cb.answer("Vazifa topilmadi", show_alert=True)
        return
    text = f"{t['title']}\n\n{t['description']}"
    if t["deadline"]:
        text += f"\n\n⏰ Muddat: {t['deadline']}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📤 Topshirish", callback_data=f"submit:{t['id']}")]]
    )
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("submit:"))
async def start_submit(cb: CallbackQuery, state: FSMContext):
    if is_admin(cb.from_user.id):
        await cb.answer("O'qituvchi vazifa topshira olmaydi", show_alert=True)
        return
    task_id = int(cb.data.split(":")[1])
    t = db.get_task(task_id)
    prev = db.get_user_submission(task_id, cb.from_user.id)
    ok, late, why = service.can_submit(t, prev, db.user_class(cb.from_user.id))
    if not ok:
        await cb.answer(why, show_alert=True)
        return
    await state.set_state(Submit.waiting)
    await state.update_data(task_id=task_id)
    warn = "\n\n⚠️ Muddat tugagan: ish «kechikdi» deb belgilanadi." + (
        f" −{t['late_penalty']} ball ayiriladi." if t["late_penalty"] else ""
    ) if late and not (prev and prev["status"] == "redo") else ""
    await cb.message.answer(
        f"«{t['title']}» uchun javobingizni yuboring (matn, rasm yoki fayl).{warn}",
        reply_markup=cancel_kb(),
    )
    await cb.answer()


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.")


@router.callback_query(F.data == "cancel")
async def cancel_cb(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer("Bekor qilindi")
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


MAX_FILES = 5
_ALBUMS: dict = {}


@router.message(Submit.waiting, (F.text & NOT_MENU) | F.photo | F.document)
async def receive_submission(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    task_id = data["task_id"]

    if message.photo:
        ctype, file_id, text, fname = "photo", message.photo[-1].file_id, message.caption, None
    elif message.document:
        ctype, file_id, text, fname = "document", message.document.file_id, message.caption, message.document.file_name
    else:
        ctype, file_id, text, fname = "text", None, message.text, None
    files = [(file_id, ctype, fname)] if file_id else []

    if message.media_group_id and file_id:  # albom: bir nechta rasm/fayl bitta topshiriq bo'ladi
        key = (message.from_user.id, message.media_group_id)
        item = (message.message_id, files[0])
        if key in _ALBUMS:
            a = _ALBUMS[key]
            a["files"].append(item)
            a["text"] = a["text"] or text
            return
        _ALBUMS[key] = {"files": [item], "text": text}
        await asyncio.sleep(1.5)  # albomning qolgan qismlari kelishini kutamiz
        a = _ALBUMS.pop(key)
        files = [f for _, f in sorted(a["files"], key=lambda x: x[0])][:MAX_FILES]  # xabarlar tartibida
        text = a["text"]
        ctype, file_id = files[0][1], files[0][0]

    u = message.from_user
    db.upsert_user(u.id, u.full_name, u.username, started=True)
    ok, late, why = service.can_submit(db.get_task(task_id), db.get_user_submission(task_id, u.id), db.user_class(u.id))
    if not ok:  # javob yozayotganda muddat tugab qolgan bo'lishi mumkin
        await state.clear()
        await message.answer(why)
        return
    sub_id = db.add_submission(task_id, u.id, ctype, text, file_id, late, files)
    archive.fire(archive.log_submission(bot, sub_id))
    await state.clear()
    await message.answer(
        "✅ Vazifa qabul qilindi" + (f" ({len(files)} ta fayl)" if len(files) > 1 else "") + (" (kechikkan deb belgilandi)" if late else "") + ". O'qituvchi tekshirgach xabar beraman."
    )
    # O'qituvchiga o'zi yuborilmaydi: ishlar «📥 Tekshirilmagan» tugmasi bosilganda ko'rsatiladi.


@router.message(Submit.waiting, F.func(lambda m: (m.text or "") not in MENU_BUTTONS))
async def submission_wrong_type(message: Message):
    await message.answer(
        "Iltimos, matn, rasm yoki fayl yuboring.", reply_markup=cancel_kb()
    )


# ======================= STUDENT: natijalar =======================
@router.message(F.text == BTN_RESULTS)
@router.message(Command("results"))
async def my_results(message: Message, state: FSMContext):
    await state.clear()
    rows = db.user_results(message.from_user.id)
    if not rows:
        await message.answer("Hali topshirilgan vazifa yo'q.")
        return
    sm = db.student_summary(message.from_user.id)
    head = f"📊 Topshirgan ishlaringiz: {sm['submitted']}/{sm['total_tasks']}  ·  ⭐ o'rtacha baho: " + (
        f"{sm['avg']:.1f}" if sm["avg"] is not None else "–"
    )
    if sm["active_missing"]:
        head += "\n⚠️ Hali topshirilmagan: " + ", ".join(sm["active_missing"][:5])
    head += "\n\n"
    status_txt = {"pending": "⏳ tekshirilmoqda", "redo": "🔁 qayta topshiring"}
    lines = []
    for r in rows:
        st = f"✅ baho: {r['grade']}/10" if r["status"] == "graded" else status_txt[r["status"]]
        line = f"• {r['task_title']} – {st}"
        if r["comment"]:
            line += f"\n   💬 {r['comment']}"
        lines.append(line)
    await message.answer(head + "\n".join(lines))


# ======================= main =======================
async def main():
    logging.basicConfig(level=logging.INFO)
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini to'ldiring.")
    if not ADMIN_IDS:
        logging.warning("ADMIN_IDS bo'sh – o'qituvchi aniqlanmaydi!")
    # HTTP server avval ishga tushadi: Render portni tezda topishi kerak.
    bot = Bot(BOT_TOKEN)
    runner = await keepalive.start_server(lambda app: webapp.setup(app, bot))
    url = webapp.webapp_url()
    ui.set_webapp_url(url)
    try:
        await bot.delete_my_commands()  # buyruqlar o'rniga tugmalar ishlatiladi
    except Exception:
        logging.warning("Buyruqlar ro'yxatini tozalab bo'lmadi")
    await cfg.load(bot)  # ulangan kanal/guruh ID lari admin chatidagi pin qilingan xabardan
    await persist.restore(bot)  # kanaldagi snapshotdan bazani tiklaydi
    db.init_db()  # eski snapshotda yangi jadvallar yo'q bo'lishi mumkin
    cfg.set_teachers(t["id"] for t in db.list_teachers())  # qo'shimcha o'qituvchilar
    webapp.ready.set()  # Mini App API endi bazadan foydalana oladi
    if url:
        try:  # chatdagi pastki chap «Ilova» tugmasi
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(text="Ilova", web_app=WebAppInfo(url=url))
            )
        except Exception:
            logging.warning("Menyu tugmasini o'rnatib bo'lmadi")
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin_setup.router)
    dp.include_router(stats.router)
    dp.include_router(feedback.router)
    dp.include_router(router)
    background = [
        asyncio.create_task(keepalive.ping_loop()),
        asyncio.create_task(persist.autosave_loop(bot)),
        asyncio.create_task(archive.report_loop(bot)),
        asyncio.create_task(reminders.reminder_loop(bot)),
    ]
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        for t in background:
            t.cancel()
        if db.is_dirty():
            try:
                await persist.push(bot)  # to'xtashdan oldin oxirgi o'zgarishlarni saqlash
            except Exception:
                logging.exception("Yakuniy snapshotni saqlab bo'lmadi")
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
