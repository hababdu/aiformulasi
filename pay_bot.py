"""To'lovlar: o'qituvchi uchun xulosa va Excel, o'quvchi uchun o'z holati. Boshqarish Mini App'da."""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message, WebAppInfo)

import config as cfg
import pay
import pay_xlsx
import ui
from ui import BTN_MYPAY, BTN_PAY

router = Router()
admin_only = F.func(lambda m: bool(m.from_user) and cfg.is_admin(m.from_user.id))


@router.message(Command("pay"), admin_only)
@router.message(F.text == BTN_PAY, admin_only)
async def cmd_pay(message: Message, state: FSMContext):
    await state.clear()
    month = pay.month_now()
    rows = []
    if ui.WEBAPP_URL:
        rows.append([InlineKeyboardButton(text="📱 Mini App'da boshqarish", web_app=WebAppInfo(url=ui.WEBAPP_URL + "#/pay"))])
    rows.append([InlineKeyboardButton(text="📒 Excel hisobot", callback_data=f"payxl:{month}")])
    await message.answer(pay.summary_text(month), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("payxl:"), F.func(lambda c: cfg.is_admin(c.from_user.id)))
async def cb_excel(cb: CallbackQuery):
    month = cb.data.split(":", 1)[1]
    if not pay.valid_month(month):
        return await cb.answer("Noto'g'ri oy", show_alert=True)
    await cb.answer("Tayyorlanmoqda…")
    import asyncio
    data = await asyncio.to_thread(pay_xlsx.build, month)
    await cb.message.answer_document(BufferedInputFile(data, filename=f"tolovlar_{month}.xlsx"), caption=f"💰 To'lovlar — {pay.month_name(month)}")


@router.message(Command("mypay"))
@router.message(F.text == BTN_MYPAY)
async def cmd_mypay(message: Message, state: FSMContext):
    await state.clear()
    month = pay.month_now()
    x = pay.one(message.from_user.id, month)
    if not x:
        return await message.answer("Avval /start bosing.")
    text = pay.status_text(x, month)
    if x["status"] == "none":
        text += "\nO'qituvchingiz narxni belgilagach shu yerda ko'rinadi."
    await message.answer(text)
