"""Muammo va takliflar: o'quvchi/o'qituvchi yozadi, o'qituvchi (yoki ega) javob beradi."""
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config as cfg
import db
import service
from ui import BTN_FEEDBACK, BTN_INBOX, NOT_CMD, NOT_MENU, cancel_kb

router = Router()


class FB(StatesGroup):
    kind = State()
    text = State()
    reply = State()


def _can_see(user_id: int, f) -> bool:
    """O'qituvchi o'quvchilar murojaatini, ega hammasini ko'ra oladi."""
    return cfg.is_owner(user_id) or (cfg.is_admin(user_id) and f["role"] == "student")


def _fmt(f, full: bool = False) -> str:
    body = f["text"] if full else (f["text"][:90] + ("…" if len(f["text"]) > 90 else ""))
    who = f"{f['full_name'] or f['user_id']}" + ("  👨‍🏫" if f["role"] == "teacher" else "")
    return f"#{f['id']} {service.FB_KINDS[f['kind']]} · {service.FB_STATUS[f['status']]}\n👤 {who}\n{body}"


@router.message(Command("feedback"))
@router.message(F.text == BTN_FEEDBACK)
async def start_feedback(message: Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🐞 Muammo", callback_data="fbk:problem"),
         InlineKeyboardButton(text="💡 Taklif", callback_data="fbk:idea")],
        [InlineKeyboardButton(text="📜 Mening murojaatlarim", callback_data="fbk:mine")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")],
    ])
    await state.set_state(FB.kind)
    await message.answer("💬 Botda muammo uchrasa yoki yaxshilash uchun taklifingiz bo'lsa, shu yerda yozing.\nNimani yubormoqchisiz?", reply_markup=kb)


@router.callback_query(F.data.startswith("fbk:"))
async def choose_kind(cb: CallbackQuery, state: FSMContext):
    kind = cb.data.split(":")[1]
    await cb.answer()
    if kind == "mine":
        await state.clear()
        rows = db.user_feedback(cb.from_user.id, 8)
        if not rows:
            await cb.message.answer("Siz hali murojaat yubormagansiz.")
            return
        out = []
        for f in rows:
            t = f"#{f['id']} {service.FB_KINDS[f['kind']]} · {service.FB_STATUS[f['status']]}\n{f['text'][:120]}"
            if f["reply"]:
                t += f"\n↩️ Javob: {f['reply'][:200]}"
            out.append(t)
        await cb.message.answer("\n\n".join(out))
        return
    if kind not in service.FB_KINDS:
        return
    await state.set_state(FB.text)
    await state.update_data(kind=kind)
    await cb.message.answer(
        ("🐞 Muammoni batafsil yozing: nima qildingiz va nima bo'ldi? Skrinshot (rasm) ham yuborishingiz mumkin."
         if kind == "problem" else "💡 Taklifingizni yozing:"),
        reply_markup=cancel_kb(),
    )


@router.message(FB.text, (F.text & NOT_MENU & NOT_CMD) | F.photo)
async def got_feedback(message: Message, state: FSMContext, bot: Bot):
    kind = (await state.get_data()).get("kind")
    text = message.text or message.caption or ""
    fid = message.photo[-1].file_id if message.photo else None
    st, num = await service.send_feedback(bot, message.from_user.id, kind, text, fid)
    msgs = {
        "empty": "Matn yozing (rasm bilan birga izoh ham bo'lsin).",
        "too_long": "Matn juda uzun (3000 belgigacha).",
        "limit": "Bir soatda ko'pi bilan 5 ta murojaat yuborish mumkin. Keyinroq urinib ko'ring.",
        "bad_kind": "Qaytadan boshlang: /feedback",
    }
    if st != "ok":
        if st in ("limit", "bad_kind"):
            await state.clear()
        await message.answer(msgs[st], reply_markup=cancel_kb() if st in ("empty", "too_long") else None)
        return
    await state.clear()
    await message.answer(f"✅ Rahmat! Murojaatingiz #{num} qabul qilindi. Javob bo'lsa, shu yerga yuboriladi.")


# ---------------- Qabul qiluvchi: murojaatlar qutisi ----------------
@router.message(Command("inbox"))
@router.message(F.text == BTN_INBOX)
async def show_inbox(message: Message, state: FSMContext):
    await state.clear()
    if not cfg.is_admin(message.from_user.id):
        return
    rows = db.inbox(cfg.is_owner(message.from_user.id), "open", 10)
    if not rows:
        await message.answer("📬 Yangi murojaatlar yo'q.")
        return
    await message.answer(f"📬 Ochiq murojaatlar: {len(rows)} ta (eng yangilari)")
    for f in rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="↩️ Javob berish", callback_data=f"fb:reply:{f['id']}"),
            InlineKeyboardButton(text="✅ Hal qilindi", callback_data=f"fb:done:{f['id']}"),
        ]])
        if f["status"] == "new":
            db.set_feedback(f["id"], "seen")
        await message.answer(_fmt(f, True), reply_markup=kb)


@router.callback_query(F.data.startswith("fb:"))
async def feedback_action(cb: CallbackQuery, state: FSMContext, bot: Bot):
    _, action, fid = cb.data.split(":")
    f = db.get_feedback(int(fid))
    if not f or not _can_see(cb.from_user.id, f):
        await cb.answer("Murojaat topilmadi", show_alert=True)
        return
    if action == "done":
        await service.answer_feedback(bot, f["id"], None, True)
        await cb.answer("✅ Hal qilindi deb belgilandi")
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    await state.set_state(FB.reply)
    await state.update_data(fid=f["id"])
    await cb.answer()
    await cb.message.answer(f"↩️ #{f['id']} murojaatiga javobingizni yozing (yozgan odamga yuboriladi):", reply_markup=cancel_kb())


@router.message(FB.reply, F.text, NOT_MENU, NOT_CMD)
async def got_reply(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    f = db.get_feedback(data.get("fid", 0))
    if not f or not _can_see(message.from_user.id, f):
        await state.clear()
        return
    await state.clear()
    await service.answer_feedback(bot, f["id"], message.text, True)
    await message.answer(f"✅ Javob #{f['id']} murojaat egasiga yuborildi.")
