"""Bot va Mini App umumiy biznes-mantiq: vazifa yaratish va ishni baholash."""
import logging

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import archive
import config as cfg
import db


def fmt_points(v) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


async def create_task(bot: Bot, title: str, description: str, deadline: str | None) -> tuple[int, int]:
    """Vazifa yaratadi, arxivga yozadi va o'quvchilarga yuboradi. (vazifa id, yuborilganlar soni)."""
    task_id = db.add_task(title, description, deadline)
    archive.fire(archive.log_task(bot, task_id))
    text = f"📢 Yangi vazifa!\n\n{title}\n\n{description}"
    if deadline:
        text += f"\n\n⏰ Muddat: {deadline}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📤 Topshirish", callback_data=f"submit:{task_id}")]]
    )
    sent = 0
    for uid in db.broadcast_ids(bool(cfg.group_id)):
        if cfg.is_admin(uid):
            continue
        try:
            await bot.send_message(uid, text, reply_markup=kb)
            sent += 1
        except Exception:
            pass
    return task_id, sent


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
        text += f"\n⭐ Jami ballingiz: {fmt_points(db.student_summary(s['user_id'])['points'])}"
        if comment:
            text += f"\n💬 Izoh: {comment}"
    archive.fire(archive.log_review(bot, s["id"]))
    try:
        await bot.send_message(s["user_id"], text, reply_markup=redo_kb)
        return "ok", True
    except Exception:
        logging.info("O'quvchi %s ga baho xabarini yuborib bo'lmadi", s["user_id"])
        return "ok", False
