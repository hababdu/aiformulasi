"""O'qituvchi statistikasi: umumiy ko'rinish, vazifalar, reyting va topshirmaganlar."""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config as cfg
import badges
import db
import deadline as dl
from ui import BTN_CHECKED, BTN_PROFILE, BTN_RANKING, BTN_STATS

router = Router()
MAX_LEN = 3900
MEDALS = ["🥇", "🥈", "🥉"]


def bar(done: int, total: int, width: int = 10) -> str:
    """▓▓▓▓░░░░░░ 40%"""
    pct = round(100 * done / total) if total else 0
    filled = round(width * pct / 100)
    return "▓" * filled + "░" * (width - filled) + f" {pct}%"


def fmt_avg(v) -> str:
    return f"{v:.1f}" if v is not None else "–"


def name(st: dict) -> str:
    return st["full_name"] + (f" (@{st['username']})" if st["username"] else "")


def _cut(text: str) -> str:
    return text if len(text) <= MAX_LEN else text[: MAX_LEN - 20].rstrip() + "\n…(davomi qisqartirildi)"


def nav(current: str) -> InlineKeyboardMarkup:
    tabs = [
        ("home", "📊 Umumiy"),
        ("tasks", "📚 Vazifalar"),
        ("top", "🏆 Reyting"),
        ("missing", "⚠️ Topshirmagan"),
    ]
    row1 = [
        InlineKeyboardButton(text=("• " + t if k == current else t), callback_data=f"st:{k}")
        for k, t in tabs[:2]
    ]
    row2 = [
        InlineKeyboardButton(text=("• " + t if k == current else t), callback_data=f"st:{k}")
        for k, t in tabs[2:]
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[row1, row2, [InlineKeyboardButton(text="🔄 Yangilash", callback_data=f"st:{current}")]]
    )


def view_home(snap: dict) -> str:
    students, tasks, subs = snap["students"], snap["tasks"], snap["subs"]
    active = [t for t in tasks if t["active"]]
    if not students and not tasks:
        return "📊 Statistika\n\nHali ma'lumot yo'q: o'quvchilar botga /start bosganida va vazifa berilganda to'ladi."
    pending = sum(1 for s in subs if s["status"] == "pending")
    graded = sum(1 for s in subs if s["status"] == "graded")
    redo = sum(1 for s in subs if s["status"] == "redo")
    # Topshirish ko'rsatkichi: faol vazifalar bo'yicha (o'quvchi × vazifa) juftliklaridan nechtasi topshirilgan
    active_ids = {t["id"] for t in active}
    done = sum(1 for s in subs if s["task_id"] in active_ids)
    possible = len(students) * len(active)
    lines = [
        "📊 Statistika",
        "",
        f"👥 O'quvchilar: {len(students)}",
        f"📚 Vazifalar: {len(active)} faol, jami {len(tasks)}",
        "",
        "Faol vazifalar topshirilishi",
        bar(done, possible) + f"  ({done}/{possible})",
        "",
        "Topshirilgan ishlar",
        f"✅ Tekshirilgan: {graded}",
        f"⏳ Tekshirilmagan: {pending}",
        f"🔁 Qayta topshirish: {redo}",
        "",
        f"⭐ O'rtacha baho: {fmt_avg(snap['avg'])}",
    ]
    if pending:
        lines += ["", f"👉 {pending} ta ish tekshirishni kutmoqda («📥 Tekshirilmagan»)"]
    return "\n".join(lines)


def view_tasks(snap: dict) -> str:
    tasks, n = snap["tasks"][:10], len(snap["students"])
    if not tasks:
        return "📚 Vazifalar bo'yicha\n\nHali vazifa yo'q."
    out = ["📚 Vazifalar bo'yicha (oxirgi 10 ta)", f"Foiz = o'quvchilarning nechtasi topshirgani ({n} ta o'quvchidan)", ""]
    for t in tasks:
        extra = []
        if t["avg"] is not None:
            extra.append(f"⭐ {fmt_avg(t['avg'])}")
        if t["pending"]:
            extra.append(f"⏳ {t['pending']} tekshirilmagan")
        if t["redo"]:
            extra.append(f"🔁 {t['redo']} qayta")
        out.append(f"{'🟢' if t['active'] else '🔒'} #{t['id']} {t['title']}")
        out.append(f"{bar(t['submitted'], n)}  {t['submitted']}/{n}" + ("  ·  " + "  ·  ".join(extra) if extra else ""))
        out.append("")
    return _cut("\n".join(out).rstrip())


def ranked(snap: dict) -> list[dict]:
    """Reyting: yig'ilgan ball bo'yicha (teng bo'lsa o'rtacha baho, so'ng ism)."""
    r = [s for s in snap["students"] if s["graded"]]
    r.sort(key=lambda s: (-s["points"], -(s["avg"] or 0), s["full_name"]))
    return r


def weekly_text(user_id: int | None = None, limit: int = 5) -> str:
    """Haftalik reyting matni (shu hafta topshirilgan va baholangan ishlar)."""
    wk = db.weekly_points(dl.week_start_utc(), cfg.ADMIN_IDS)
    if not wk:
        return "📅 Haftalik reyting\n\nBu hafta hali baholangan ish yo'q."
    out = ["📅 Haftalik reyting (dushanbadan beri)", ""]
    for i, s in enumerate(wk[:limit], 1):
        me = "  👈 siz" if s["id"] == user_id else ""
        out.append(f"{MEDALS[i - 1] if i <= 3 else f'{i}.'} {s['full_name']} – ⭐ {fmt_pts(s['points'])}{me}")
    if user_id is not None:
        place = next((i for i, s in enumerate(wk, 1) if s["id"] == user_id), None)
        if place and place > limit:
            out += ["…", f"{place}. Siz – ⭐ {fmt_pts(wk[place - 1]['points'])}"]
    return "\n".join(out)


def fmt_pts(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


def view_top(snap: dict) -> str:
    rk = ranked(snap)
    if not rk:
        return "🏆 Reyting\n\nHali baholangan ish yo'q."
    out = ["🏆 Reyting (yig'ilgan ball bo'yicha)", ""]
    for i, s in enumerate(rk[:15], 1):
        mark = MEDALS[i - 1] if i <= 3 else f"{i}."
        out.append(f"{mark} {s['full_name']}  ⭐ {fmt_pts(s['points'])} ball  ·  o'rtacha {fmt_avg(s['avg'])}  ·  {s['graded']} ta ish")
    rest = len(rk) - 15
    if rest > 0:
        out.append(f"… va yana {rest} ta o'quvchi")
    nograde = len(snap["students"]) - len(rk)
    if nograde:
        out += ["", f"Hali bahosi yo'q: {nograde} ta o'quvchi"]
    out += ["", weekly_text(None, 5)]
    return _cut("\n".join(out))


def view_missing(snap: dict) -> str:
    active = [t for t in snap["tasks"] if t["active"]]
    if not active:
        return "⚠️ Topshirmaganlar\n\nFaol vazifa yo'q."
    out = ["⚠️ Topshirmaganlar (faol vazifalar)", ""]
    for t in active:
        miss = t["missing"]
        if not miss:
            out.append(f"#{t['id']} {t['title']}: hamma topshirgan ✅")
        else:
            out.append(f"#{t['id']} {t['title']}: {len(miss)} ta")
            out += [f"  • {name(s)}" for s in miss[:20]]
            if len(miss) > 20:
                out.append(f"  … va yana {len(miss) - 20} ta")
        out.append("")
    return _cut("\n".join(out).rstrip())


VIEWS = {"home": view_home, "tasks": view_tasks, "top": view_top, "missing": view_missing}


def render(kind: str) -> tuple[str, InlineKeyboardMarkup]:
    kind = kind if kind in VIEWS else "home"
    return VIEWS[kind](db.stats_snapshot(cfg.ADMIN_IDS)), nav(kind)


@router.message(Command("stats"), F.func(lambda m: cfg.is_admin(m.from_user.id)))
@router.message(F.text == BTN_STATS, F.func(lambda m: cfg.is_admin(m.from_user.id)))
async def admin_stats(message: Message, state: FSMContext):
    await state.clear()
    text, kb = render("home")
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("st:"))
async def stats_tab(cb: CallbackQuery):
    if not cfg.is_admin(cb.from_user.id):
        await cb.answer("Faqat o'qituvchi uchun", show_alert=True)
        return
    text, kb = render(cb.data.split(":", 1)[1])
    try:
        await cb.message.edit_text(text, reply_markup=kb)
        await cb.answer()
    except Exception:  # matn o'zgarmagan bo'lsa Telegram xato qaytaradi
        await cb.answer("Yangilandi, o'zgarish yo'q")


# ======================= Tekshirilgan ishlar ro'yxati =======================
PAGE = 8


def _short(text: str | None, n: int = 80) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def checked_view(kind: str, page: int) -> tuple[str, InlineKeyboardMarkup]:
    kind = "redo" if kind == "redo" else "graded"
    page = max(page, 0)
    rows, total = db.checked_submissions(kind, PAGE, page * PAGE)
    pages = max((total + PAGE - 1) // PAGE, 1)
    if page >= pages:  # oxirgi sahifadan keyin qolgan bo'lsa
        page = pages - 1
        rows, total = db.checked_submissions(kind, PAGE, page * PAGE)
    title = "✅ Baholangan ishlar" if kind == "graded" else "🔁 Qaytarilgan ishlar (qayta topshirilmagan)"
    out = [f"{title}: {total} ta", ""]
    if not rows:
        out.append("Hozircha yo'q.")
    for r in rows:
        who = r["full_name"] + (f" (@{r['username']})" if r["username"] else "")
        head = f"⭐ {r['grade']}/10" if kind == "graded" else "🔁 qaytarilgan"
        out.append(f"{head} · {who}")
        out.append(f"   📚 {r['task_title']}")
        if r["comment"]:
            out.append(f"   💬 {_short(r['comment'])}")
        out.append("")
    if pages > 1:
        out.append(f"Sahifa {page + 1}/{pages}")
    tabs = [
        InlineKeyboardButton(text=("• " if kind == "graded" else "") + "✅ Baholangan", callback_data="ck:graded:0"),
        InlineKeyboardButton(text=("• " if kind == "redo" else "") + "🔁 Qaytarilgan", callback_data="ck:redo:0"),
    ]
    pager = []
    if page > 0:
        pager.append(InlineKeyboardButton(text="◀️", callback_data=f"ck:{kind}:{page - 1}"))
    if page < pages - 1:
        pager.append(InlineKeyboardButton(text="▶️", callback_data=f"ck:{kind}:{page + 1}"))
    kb = [tabs] + ([pager] if pager else [])
    return _cut("\n".join(out).rstrip()), InlineKeyboardMarkup(inline_keyboard=kb)


@router.message(F.text == BTN_CHECKED, F.func(lambda m: cfg.is_admin(m.from_user.id)))
@router.message(Command("checked"), F.func(lambda m: cfg.is_admin(m.from_user.id)))
async def admin_checked(message: Message, state: FSMContext):
    await state.clear()
    text, kb = checked_view("graded", 0)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("ck:"))
async def checked_tab(cb: CallbackQuery):
    if not cfg.is_admin(cb.from_user.id):
        await cb.answer("Faqat o'qituvchi uchun", show_alert=True)
        return
    _, kind, page = cb.data.split(":")
    text, kb = checked_view(kind, int(page))
    try:
        await cb.message.edit_text(text, reply_markup=kb)
        await cb.answer()
    except Exception:
        await cb.answer("O'zgarish yo'q")


# ======================= O'quvchi: profil va reyting =======================
def profile_text(user, rows) -> str:
    sm = db.student_summary(user.id)
    seen, latest = set(), []
    for r in rows:  # rows: yangisi birinchi; har bir vazifa uchun faqat oxirgi topshiriq
        if r["task_id"] not in seen:
            seen.add(r["task_id"])
            latest.append(r)
    rows = latest
    out = [f"👤 {user.full_name}", ""]
    out.append(f"⭐ Yig'ilgan ball: {fmt_pts(sm['points'])}")
    if sm["graded"]:
        out.append(f"📈 O'rtacha baho: {fmt_avg(sm['avg'])}/10  ({sm['graded']} ta baholangan ish)")
        out.append(f"🏅 Reytingda: {sm['rank']}-o'rin ({sm['ranked_total']} o'quvchidan)")
    else:
        out.append("📈 Hali baholangan ish yo'q")
    out.append(f"📚 Topshirilgan: {sm['submitted']}/{sm['total_tasks']} vazifa")
    pend = sum(1 for r in rows if r["status"] == "pending")
    redo = sum(1 for r in rows if r["status"] == "redo")
    if pend or redo:
        out.append("  " + "  ".join(x for x in (f"⏳ tekshirilmoqda: {pend}" if pend else "", f"🔁 qaytarilgan: {redo}" if redo else "") if x))
    if sm["active_missing"]:
        out.append("⚠️ Topshirilmagan: " + ", ".join(sm["active_missing"][:5]))
    bl = [b for b in badges.for_user(user.id) if b["earned"]]
    if bl:
        out += ["", "🎖 Nishonlar: " + "  ".join(f"{b['emoji']} {b['title']}" for b in bl)]
    graded = [r for r in rows if r["status"] == "graded"]
    if graded:
        out += ["", "Ishlar bo'yicha ballar:"]
        out += [f"• {r['task_title']} – {r['grade']}/10" for r in graded[:15]]
    return _cut("\n".join(out))


@router.message(F.text == BTN_PROFILE)
@router.message(Command("profile"))
async def my_profile(message: Message, state: FSMContext):
    await state.clear()
    u = message.from_user
    db.upsert_user(u.id, u.full_name, u.username)
    await message.answer(profile_text(u, db.user_results(u.id)))


@router.message(F.text == BTN_RANKING, ~F.func(lambda m: cfg.is_admin(m.from_user.id)))
async def student_ranking(message: Message, state: FSMContext):
    await state.clear()
    snap = db.stats_snapshot(cfg.ADMIN_IDS)
    rk = ranked(snap)
    if not rk:
        await message.answer("🏆 Reyting\n\nHali baholangan ish yo'q.")
        return
    out = ["🏆 Reyting (yig'ilgan ball bo'yicha)", ""]
    for i, s in enumerate(rk[:10], 1):
        mark = MEDALS[i - 1] if i <= 3 else f"{i}."
        me = "  👈 siz" if s["id"] == message.from_user.id else ""
        out.append(f"{mark} {s['full_name']} – ⭐ {fmt_pts(s['points'])}{me}")
    sm = db.student_summary(message.from_user.id)
    if sm["rank"] and sm["rank"] > 10:
        out += ["…", f"{sm['rank']}. Siz – ⭐ {fmt_pts(sm['points'])}"]
    elif not sm["rank"]:
        out += ["", "Siz hali reytingda yo'qsiz: birinchi bahoni kuting."]
    out += ["", weekly_text(message.from_user.id)]
    await message.answer(_cut("\n".join(out)))
