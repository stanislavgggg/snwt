"""
Фоновые задачи розыгрыша (раз в минуту):
- напоминание про email через N часов после старта (путь Telegram)
- второе напоминание про email 30 декабря
- проверка подписки у всех в момент дедлайна (чтобы засчитать тех, кто вступил, но не нажал кнопку)
- напоминание всем «оставайтесь в канале» в GW_FINAL_REMINDER_AT
- догон Mailchimp
"""
import asyncio
import datetime as dt
import logging
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

import db
import gw_db
import gw_mailchimp
from gate import check_member
from gw_config import (
    GW_EMAIL_REMINDER_HOURS,
    GW_FINAL_REMINDER_AT,
    GW_LAST_EMAIL_REMINDER_AT,
    get_site,
    is_closed,
    now,
)
from gw_texts import gt

log = logging.getLogger("gw_jobs")


async def _send(bot: Bot, uid: int, text: str, kb=None) -> bool:
    for _ in range(2):
        try:
            await bot.send_message(uid, text, reply_markup=kb)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except TelegramForbiddenError:
            await db.mark_blocked(uid)
            return False
        except Exception as e:  # noqa: BLE001
            log.warning("send to %s failed: %s", uid, e)
            return False
    return False


def _name(entry: dict, site) -> str:
    from handlers.giveaway import display_name
    return escape(display_name(entry, site))


async def email_reminders(bot: Bot) -> None:
    if is_closed():
        return
    before = (now() - dt.timedelta(hours=GW_EMAIL_REMINDER_HOURS)).isoformat()
    for e in await gw_db.need_first_reminder(before):
        site = get_site(e["site"])
        if not site:
            continue
        await gw_db.update(e["id"], reminder1_at=gw_db.now(), awaiting_email=1)
        await _send(bot, e["tg_user_id"], gt(site.lang, "reminder_email", site=_name(e, site)))
        await asyncio.sleep(0.05)

    if GW_LAST_EMAIL_REMINDER_AT and now() >= GW_LAST_EMAIL_REMINDER_AT:
        cutoff = GW_LAST_EMAIL_REMINDER_AT.astimezone(dt.timezone.utc).isoformat()
        for e in await gw_db.need_last_reminder():
            site = get_site(e["site"])
            # только тем, кого спросили до этой даты — новым участникам и так задали вопрос при старте
            if not site or not e.get("email_asked_at") or e["email_asked_at"] >= cutoff:
                continue
            await gw_db.update(e["id"], reminder2_at=gw_db.now(), awaiting_email=1)
            await _send(bot, e["tg_user_id"], gt(site.lang, "reminder_email", site=_name(e, site)))
            await asyncio.sleep(0.05)


async def deadline_sweep(bot: Bot) -> None:
    """Один раз в момент дедлайна: кто уже в канале, но не нажал кнопку — получает билет за канал."""
    if not is_closed() or await gw_db.meta_get("deadline_sweep"):
        return
    await gw_db.meta_set("deadline_sweep", gw_db.now())
    added = 0
    for e in await gw_db.linked_entries():
        site = get_site(e["site"])
        if not site or not site.channel_ready or e["tg_subscribed"]:
            continue
        ok, _ = await check_member(bot, site.chat_ref, e["tg_user_id"])
        if ok:
            await gw_db.set_subscribed(e["id"], True)
            added += 1
        await asyncio.sleep(0.05)
    log.info("deadline sweep: %s channel tickets added", added)


async def send_final_reminders(bot: Bot) -> tuple[int, int]:
    """Напоминание всем участникам оставаться в канале. Каждому один раз."""
    sent = 0
    pending = await gw_db.need_final_reminder()
    for e in pending:
        site = get_site(e["site"])
        if not site:
            continue
        await gw_db.update(e["id"], final_reminder_at=gw_db.now())
        sent += await _send(bot, e["tg_user_id"], gt(site.lang, "reminder_final", site=_name(e, site)))
        await asyncio.sleep(0.05)
    return sent, len(pending)


async def run_once(bot: Bot) -> None:
    await email_reminders(bot)
    await deadline_sweep(bot)
    if GW_FINAL_REMINDER_AT and now() >= GW_FINAL_REMINDER_AT and not await gw_db.meta_get("final_reminder"):
        await gw_db.meta_set("final_reminder", gw_db.now())
        sent, total = await send_final_reminders(bot)
        log.info("final reminder: %s/%s", sent, total)
    if gw_mailchimp.configured():
        await gw_mailchimp.sync_pending()


async def loop(bot: Bot) -> None:
    while True:
        try:
            await run_once(bot)
        except Exception:  # noqa: BLE001
            log.exception("giveaway jobs error")
        await asyncio.sleep(60)
