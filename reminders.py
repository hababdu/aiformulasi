"""Muddat eslatmalari: tugashiga 1 kun va 2 soat qolganda topshirmagan o'quvchilarga xabar."""
import asyncio
import logging
from datetime import timedelta

from aiogram import Bot

import config as cfg
import db
import deadline as dl
import service

CHECK = 60  # soniya
DAY, HOURS2 = timedelta(days=1), timedelta(hours=2)


async def run_once(bot: Bot) -> int:
    """Kerakli eslatmalarni yuboradi. Qaytaradi: yuborilgan xabarlar soni."""
    sent = 0
    now = dl.now_utc()
    for t in await asyncio.to_thread(db.reminder_tasks):
        d = dl.to_dt(t["deadline_at"])
        left = d - now
        if left <= timedelta(0):
            await asyncio.to_thread(db.set_reminder_flags, t["id"], True, True)  # muddat o'tdi: eslatma kerak emas
            continue
        created = dl.to_dt(t["created_at"]) or now
        kind = 0
        if left <= HOURS2 and not t["remind2"]:
            kind = 2
        elif left <= DAY and not t["remind1"] and (d - created) > DAY:
            kind = 1  # vazifa muddatdan 1 kundan kam vaqt oldin berilgan bo'lsa, 1 kunlik eslatma ma'nosiz
        # Belgilarni oldin qo'yamiz: xato bo'lsa ham bir xil eslatma ikki marta ketmasin.
        # 2 soatlik eslatma yuborilsa, 1 kunlik ham bajarilgan hisoblanadi.
        if kind == 2:
            await asyncio.to_thread(db.set_reminder_flags, t["id"], True, True)
        elif kind == 1:
            await asyncio.to_thread(db.set_reminder_flags, t["id"], True, False)
        elif left <= DAY and not t["remind1"]:
            await asyncio.to_thread(db.set_reminder_flags, t["id"], True, False)
        if not kind:
            continue
        ids = await asyncio.to_thread(db.users_needing_task, t["id"], db.broadcast_ids(bool(cfg.group_id)))
        if not ids:
            continue
        icon = "🔔" if kind == 1 else "⏰"
        text = (
            f"{icon} Eslatma: «{t['title']}» vazifasi muddati tugashiga {dl.left_text(t['deadline_at'])} qoldi "
            f"({t['deadline']}).\nSiz hali topshirmadingiz." + service.late_note(t)
        )
        sent += await service._send_many(bot, ids, text, service.task_keyboard(t["id"]))
    return sent


async def reminder_loop(bot: Bot) -> None:
    while True:
        await asyncio.sleep(CHECK)
        try:
            await run_once(bot)
        except Exception:
            logging.exception("Eslatmalarni yuborishda xato")
