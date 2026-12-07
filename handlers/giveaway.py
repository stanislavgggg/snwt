"""
Розыгрыш Snow Ticket: пользовательская часть и админ-команды.

Пользователь: /start gw_<код> (оба пути попапа), подписка на канал, email в боте
для пришедших через Telegram, вопрос о рассылке, статус билетов.
Админ: /gw_stats /gw_check /gw_links /gw_freeze /gw_draw /gw_winners /gw_export
/gw_remind_all /gw_mailchimp.
"""
import asyncio
import csv
import datetime as dt
import io
import logging
import os
import random
import re
import secrets
from html import escape

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import db
import gw_db
import gw_mailchimp
import relay
from config import ADMIN_IDS, IMAGES_DIR
from gate import check_member
from gw_config import (
    DEEP_LINK_PREFIX,
    known_domain,
    public_domain,
    GW_CLOSES_AT,
    GW_ONLY,
    PUBLIC_URL,
    SITES,
    domain_label,
    get_site,
    is_closed,
)
from gw_texts import gt

router = Router()
log = logging.getLogger(__name__)

SITE_LIST = ", ".join(SITES)
EMAIL_RE = re.compile(r"^[^@\s<>\"']{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
LEFT = ("left", "kicked", "restricted")
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")


# Ссылки на фоновые задачи: без них задачу может собрать сборщик мусора на полпути
_tasks: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


async def alert_admins(bot: Bot, text: str) -> None:
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, text)
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------
# Картинка и отправка
# --------------------------------------------------------------------------
def gw_image(site_code: str | None = None):
    """image/gw_<site>.* → image/gw.*  (нет файла — None)."""
    for name in ([f"gw_{site_code}"] if site_code else []) + ["gw"]:
        for ext in IMG_EXTS:
            path = os.path.join(IMAGES_DIR, name + ext)
            if os.path.isfile(path):
                return FSInputFile(path)
    return None


async def send_with_image(bot: Bot, chat_id: int, text: str, kb, site_code: str | None = None):
    photo = gw_image(site_code)
    if photo:
        try:
            await bot.send_photo(chat_id, photo=photo, caption=text, reply_markup=kb)
            return
        except Exception as e:  # noqa: BLE001
            log.warning("Could not send giveaway image: %s", e)
    await bot.send_message(chat_id, text, reply_markup=kb)


async def edit_or_send(call: CallbackQuery, text: str, kb) -> None:
    try:
        if call.message.photo:
            await call.message.edit_caption(caption=text, reply_markup=kb)
        else:
            await call.message.edit_text(text, reply_markup=kb)
    except Exception as e:  # noqa: BLE001
        if "not modified" not in str(e):
            await call.message.answer(text, reply_markup=kb)


def intro_lang(language_code: str | None) -> str:
    code = (language_code or "").lower()[:2]
    if code == "lt":
        return "lt"
    if code in ("hr", "sr", "bs", "sh"):
        return "hr"
    return "en"


def intro_kb(lang: str) -> InlineKeyboardMarkup:
    sites = [s for s in SITES.values() if s.lang == lang] if lang != "en" else []
    sites = sites or list(SITES.values())
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🌐 {s.name}", url=s.site_url)] for s in sites if s.site_url
    ])


async def send_intro(bot: Bot, chat_id: int, language_code: str | None) -> None:
    lang = intro_lang(language_code)
    await send_with_image(bot, chat_id, gt(lang, "intro"), intro_kb(lang))


# --------------------------------------------------------------------------
# Экраны участника
# --------------------------------------------------------------------------
def display_name(entry: dict, site) -> str:
    """Для розыгрыша с несколькими доменами показываем домен, с которого пришёл человек."""
    origin = entry.get("origin")
    if site.multi_domain and origin:
        return domain_label(origin) or site.name
    return site.name


def status_text(entry: dict, site) -> str:
    lang = site.lang
    text = gt(
        lang, "status",
        site=escape(display_name(entry, site)), total=gw_db.tickets_of(entry),
        email_line=gt(lang, "email_yes" if entry.get("email") else "email_no"),
        tg_line=gt(lang, "tg_yes" if entry.get("tg_subscribed") else "tg_no"),
    )
    if entry.get("tg_subscribed"):
        text += "\n\n" + gt(lang, "stay")
    return text


def join_rows(entry: dict, site) -> list:
    return [
        [InlineKeyboardButton(text=gt(site.lang, "btn_join", title=site.channel_title),
                              url=site.channel_url)],
        [InlineKeyboardButton(text=gt(site.lang, "btn_check"), callback_data=f"gwchk:{entry['id']}")],
    ]


def status_kb(entry: dict, site) -> InlineKeyboardMarkup:
    rows = []
    open_ = not is_closed()
    if open_ and site.channel_ready and not entry.get("tg_subscribed"):
        rows += join_rows(entry, site)
    if open_ and not entry.get("email"):
        rows.append([InlineKeyboardButton(text=gt(site.lang, "btn_add_email"),
                                          callback_data=f"gwmail:{entry['id']}")])
    rows.append([InlineKeyboardButton(text=gt(site.lang, "btn_status"),
                                      callback_data=f"gwst:{entry['id']}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def refresh_subscription(bot: Bot, entry: dict, site) -> tuple[dict, str | None]:
    """
    Проверяет подписку на канал и сохраняет. После дедлайна ничего не меняет:
    билеты не начисляются, а финальная проверка делается командой /gw_freeze.
    """
    if not site.channel_ready or not entry.get("tg_user_id") or is_closed():
        return entry, None
    ok, status = await check_member(bot, site.chat_ref, entry["tg_user_id"])
    error = None if (ok or status in LEFT) else status
    if error is None:
        await gw_db.set_subscribed(entry["id"], ok)
    return await gw_db.get_entry(entry["id"]), error


async def report_check_error(bot: Bot, site, error: str) -> None:
    await alert_admins(bot, f"⚠️ <b>Snow Ticket: channel check is failing</b> for {site.code}\n"
                            f"<code>{escape(str(site.chat_ref))}</code>\n<code>{escape(error)}</code>\n\n"
                            "Run /gw_check.")


async def ask_email(bot: Bot, chat_id: int, entry: dict, site, key: str = "ask_email") -> None:
    fields = {"awaiting_email": 1}
    if not entry.get("email_asked_at"):
        fields["email_asked_at"] = gw_db.now()
    await gw_db.update(entry["id"], **fields)
    await bot.send_message(chat_id, gt(site.lang, key, site=escape(display_name(entry, site))))


async def show_entry(bot: Bot, chat_id: int, entry: dict, site) -> None:
    """После /start: приглашение в канал или статус, плюс вопрос про email, если его нет."""
    entry, error = await refresh_subscription(bot, entry, site)
    if error:
        await report_check_error(bot, site, error)
    name = escape(display_name(entry, site))

    if is_closed():
        await bot.send_message(chat_id, gt(site.lang, "closed"))
        await bot.send_message(chat_id, status_text(entry, site), reply_markup=status_kb(entry, site))
        return

    if not site.channel_ready:
        await alert_admins(bot, f"⚠️ Snow Ticket: channel for <b>{site.code}</b> is not set "
                                f"(GW_{site.code.upper()}_CHAT / _URL). Nobody can get the channel ticket.")
        await send_with_image(bot, chat_id, gt(site.lang, "no_channel", site=name), None, site.code)
        await bot.send_message(chat_id, status_text(entry, site), reply_markup=status_kb(entry, site))
    elif entry.get("tg_subscribed"):
        await send_with_image(bot, chat_id, status_text(entry, site), status_kb(entry, site), site.code)
    else:
        key = "join_email" if entry.get("email") else "join_tg"
        await send_with_image(bot, chat_id, gt(site.lang, key, site=name),
                              InlineKeyboardMarkup(inline_keyboard=join_rows(entry, site)), site.code)

    if not entry.get("email"):
        await ask_email(bot, chat_id, entry, site)


def newsletter_kb(entry: dict, site) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=gt(site.lang, "btn_yes"), callback_data=f"gwnl:{entry['id']}:y"),
        InlineKeyboardButton(text=gt(site.lang, "btn_no"), callback_data=f"gwnl:{entry['id']}:n"),
    ]])


async def process_email(bot: Bot, message: Message, entry: dict, site, email: str) -> None:
    lang = site.lang
    if is_closed():
        await message.answer(gt(lang, "closed"))
        return
    existing = await gw_db.get_by_email(site.code, email)
    if existing and existing["id"] != entry["id"]:
        if existing.get("tg_user_id") and existing["tg_user_id"] != message.from_user.id:
            await message.answer(gt(lang, "email_taken"))
            return
        # Этот email уже пришёл через форму — объединяем, чтобы не было двух участников
        await gw_db.merge_tg_into(existing["id"], entry)
        entry = await gw_db.get_entry(existing["id"])
    else:
        await gw_db.update(entry["id"], email=email, email_added_at=gw_db.now(), awaiting_email=0)
        entry = await gw_db.get_entry(entry["id"])

    await message.answer(gt(lang, "email_saved"))
    # Теги розыгрыша ставим сразу, не дожидаясь ответа про рассылку
    if not entry.get("mailchimp_at"):
        _spawn(gw_mailchimp.sync_entry(entry))
    if entry.get("marketing"):
        await message.answer(status_text(entry, site), reply_markup=status_kb(entry, site))
    else:
        await message.answer(gt(lang, "ask_newsletter"), reply_markup=newsletter_kb(entry, site))


# --------------------------------------------------------------------------
# Пользователь
# --------------------------------------------------------------------------
@router.message(CommandStart(deep_link=True, magic=F.args.startswith(DEEP_LINK_PREFIX)))
async def start_giveaway(message: Message, command: CommandObject, bot: Bot):
    token = command.args[len(DEEP_LINK_PREFIX):].strip()
    entry = await gw_db.get_by_token(token)
    site = get_site(entry["site"]) if entry else None
    lang = site.lang if site else intro_lang(message.from_user.language_code)

    u = message.from_user
    await db.upsert_user(user_id=u.id, username=u.username, first_name=u.first_name,
                         lang=u.language_code, geo=None,
                         source=f"gw_{entry['site']}" if entry else "gw_badlink")

    if not entry or not site:
        await message.answer(gt(lang, "bad_link"))
        return
    if entry.get("tg_user_id") and entry["tg_user_id"] != u.id:
        await message.answer(gt(lang, "link_taken"))
        return

    if not entry.get("tg_user_id"):
        mine = await gw_db.user_entry_for_site(u.id, site.code)
        if mine:
            if not entry.get("email"):
                # повторный клик по кнопке Telegram — у человека уже есть участие
                await gw_db.delete_unlinked(entry["id"])
                entry = mine
            elif not mine.get("email"):
                # был участником без email, теперь пришёл с email из формы — объединяем
                await gw_db.merge_tg_into(entry["id"], mine)
                entry = await gw_db.get_entry(entry["id"])
            else:
                await message.answer(gt(lang, "already_in"))
                await message.answer(status_text(mine, site), reply_markup=status_kb(mine, site))
                return
        else:
            if is_closed():
                await message.answer(gt(lang, "closed"))
                return
            await gw_db.link_telegram(entry["id"], u.id, u.username, u.first_name)
            entry = await gw_db.get_entry(entry["id"])

    await show_entry(bot, message.chat.id, entry, site)


@router.message(CommandStart())
async def start_plain(message: Message, bot: Bot):
    """Обычный /start: участнику — его билеты, остальным — приглашение (или старый сценарий при GW_ONLY=0)."""
    entries = await gw_db.entries_of_user(message.from_user.id)
    if not entries:
        if not GW_ONLY:
            raise SkipHandler()
        u = message.from_user
        await db.upsert_user(user_id=u.id, username=u.username, first_name=u.first_name,
                             lang=u.language_code, geo=None, source="gw_nolink")
        await send_intro(bot, message.chat.id, u.language_code)
        return
    for entry in entries:
        site = get_site(entry["site"])
        if site:
            entry, _ = await refresh_subscription(bot, entry, site)
            await message.answer(status_text(entry, site), reply_markup=status_kb(entry, site))


async def _own_entry(call: CallbackQuery, idx: int = 1):
    try:
        entry_id = int(call.data.split(":")[idx])
    except (ValueError, IndexError):
        return None, None
    entry = await gw_db.get_entry(entry_id)
    if not entry or entry.get("tg_user_id") != call.from_user.id:
        return None, None
    return entry, get_site(entry["site"])


@router.callback_query(F.data.startswith("gwchk:"))
async def check_join(call: CallbackQuery, bot: Bot):
    entry, site = await _own_entry(call)
    if not entry or not site:
        await call.answer()
        return
    if is_closed() and not entry.get("tg_subscribed"):
        await call.answer(gt(site.lang, "closed"), show_alert=True)
        return
    was = bool(entry.get("tg_subscribed"))
    entry, error = await refresh_subscription(bot, entry, site)
    if error:
        await report_check_error(bot, site, error)
    if not entry.get("tg_subscribed"):
        await call.answer(gt(site.lang, "not_subscribed"), show_alert=True)
        return
    await call.answer(gt(site.lang, "got_ticket") if not was else None)
    await edit_or_send(call, status_text(entry, site), status_kb(entry, site))


@router.callback_query(F.data.startswith("gwst:"))
async def show_status(call: CallbackQuery, bot: Bot):
    entry, site = await _own_entry(call)
    if not entry or not site:
        await call.answer()
        return
    entry, _ = await refresh_subscription(bot, entry, site)
    await call.answer()
    await edit_or_send(call, status_text(entry, site), status_kb(entry, site))


@router.callback_query(F.data.startswith("gwmail:"))
async def add_email(call: CallbackQuery, bot: Bot):
    entry, site = await _own_entry(call)
    if not entry or not site:
        await call.answer()
        return
    await call.answer()
    if is_closed():
        await call.message.answer(gt(site.lang, "closed"))
        return
    if not entry.get("email"):
        await ask_email(bot, call.message.chat.id, entry, site)


@router.callback_query(F.data.startswith("gwnl:"))
async def newsletter(call: CallbackQuery):
    entry, site = await _own_entry(call)
    if not entry or not site:
        await call.answer()
        return
    yes = call.data.endswith(":y")
    await call.answer()
    if yes and not entry.get("marketing"):
        await gw_db.update(entry["id"], marketing=1, marketing_at=gw_db.now(), marketing_source="bot")
        entry = await gw_db.get_entry(entry["id"])
    # Теги розыгрыша ставим в обоих случаях: от ответа зависит только статус контакта
    _spawn(gw_mailchimp.sync_entry(entry))
    try:
        await call.message.edit_text(gt(site.lang, "newsletter_yes" if yes else "newsletter_no"))
    except Exception:  # noqa: BLE001
        pass
    await call.message.answer(status_text(entry, site), reply_markup=status_kb(entry, site))


# --------------------------------------------------------------------------
# Админ
# --------------------------------------------------------------------------
def _args(command: CommandObject) -> list[str]:
    return (command.args or "").split()


def _fmt_close() -> str:
    return GW_CLOSES_AT.isoformat() if GW_CLOSES_AT else "not set"


@router.message(Command("gw_stats"))
async def gw_stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    rows = {r["site"]: r for r in await gw_db.site_stats()}
    lines = ["❄️ <b>Snow Ticket</b>", f"Entries close: {_fmt_close()}"
             + (" 🔒 closed" if is_closed() else ""), ""]
    for code, site in SITES.items():
        r = rows.get(code) or {}
        emails, tg_only = r.get("emails") or 0, r.get("tg_only") or 0
        subs = r.get("subscribed") or 0
        lines.append(
            f"<b>{escape(site.name)}</b> ({code}){'' if site.channel_ready else ' ⚠️ no channel'}\n"
            f"With email: {emails} · Telegram only (no email): {tg_only} · opened bot: {r.get('linked') or 0}\n"
            f"In channel: {subs} · newsletter yes: {r.get('newsletter') or 0} · new 24h: {r.get('last24h') or 0}"
        )
        if site.multi_domain and (emails or tg_only):
            for o in await gw_db.origin_stats(code):
                lines.append(f"   · {escape(o['origin'])}: {o['entries']} · in channel {o['subscribed'] or 0}")
    lines.append("" if gw_mailchimp.configured() else "\n⚠️ Mailchimp is not configured (MAILCHIMP_API_KEY / MAILCHIMP_LIST_ID).")
    await message.answer("\n".join(lines))


@router.message(Command("gw_check"))
async def gw_check(message: Message, bot: Bot):
    if not is_admin(message.from_user.id):
        return
    me = await bot.get_me()
    lines = ["🔎 <b>Snow Ticket channels</b>"]
    for code, site in SITES.items():
        if not site.channel_ready:
            lines.append(f"⚠️ {code}: channel not set (GW_{code.upper()}_CHAT, GW_{code.upper()}_URL)")
            continue
        ok, status = await check_member(bot, site.chat_ref, me.id)
        lines.append(f"{'✅' if status == 'administrator' else '❌'} {code}: "
                     f"<code>{escape(str(site.chat_ref))}</code> → bot status: <code>{escape(status)}</code>")
    lines.append("\nThe bot must be an admin in every channel, otherwise memberships can't be checked.")
    lines.append("Mailchimp: " + " · ".join(
        f"{c} {'✅' if gw_mailchimp.configured(c) else '⚠️'}" for c in SITES))
    await message.answer("\n".join(lines))


@router.message(Command("gw_links"))
async def gw_links(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer(
        "🔗 <b>Snow Ticket API</b>\n\n"
        f"<code>POST {PUBLIC_URL}/api/giveaway/entry</code>\n"
        f"Health: <code>{PUBLIC_URL}/api/giveaway/health</code>\n\n"
        f"Draws: <code>{SITE_LIST}</code>. The popup sends the domain in <code>site</code>.\n"
        "Contract for the IT team: GIVEAWAY_API.md in the repo."
    )


async def _final_check(bot: Bot, site) -> tuple[int, int, int]:
    """Финальная проверка: у кого был билет за канал и кто всё ещё в канале. (проверено, вышли, ошибок)"""
    checked = left = errors = 0
    for e in await gw_db.linked_entries(site.code):
        if not e["tg_subscribed"]:
            continue
        ok, status = await check_member(bot, site.chat_ref, e["tg_user_id"])
        if ok or status in LEFT:
            checked += 1
            if not ok:
                left += 1
                await gw_db.set_subscribed(e["id"], False)
        else:
            errors += 1
        await asyncio.sleep(0.05)
    return checked, left, errors


@router.message(Command("gw_freeze"))
async def gw_freeze(message: Message, command: CommandObject, bot: Bot):
    """/gw_freeze <site> [force] — финальная проверка канала и снимок билетов для розыгрыша."""
    if not is_admin(message.from_user.id):
        return
    args = _args(command)
    site = get_site(args[0]) if args else None
    force = "force" in args[1:]
    if not site:
        await message.answer(f"Usage: <code>/gw_freeze site [force]</code>\nDraws: <code>{SITE_LIST}</code>")
        return
    if not is_closed() and not force:
        await message.answer(f"Entries are still open (until {_fmt_close()}). "
                             "Freeze after the deadline, or add <code>force</code> for a test.")
        return
    if site.channel_ready:
        await message.answer(f"⏳ Checking who is still in the channel for {site.code}…")
        checked, left, errors = await _final_check(bot, site)
        await message.answer(f"Checked {checked}, left the channel {left}, check errors {errors}.")
        if errors and not force:
            await message.answer("⚠️ Some checks failed, so nothing was frozen. Run /gw_check, fix it "
                                 "and try again (or add <code>force</code> to keep the last known status).")
            return
    entries = await gw_db.site_entries(site.code)
    rows = [(e["id"], e["email"], e["tg_user_id"], e["tg_subscribed"], gw_db.tickets_of(e)) for e in entries]
    fid = await gw_db.save_freeze(site.code, message.from_user.id, rows)
    eligible = [r for r in rows if r[1] and r[4] > 0]
    no_email = [r for r in rows if not r[1] and r[4] > 0]
    await message.answer(
        f"🧊 <b>Frozen #{fid}</b> — {escape(site.name)}\n"
        f"Participants: {len(rows)} · can win (have email): {len(eligible)} · "
        f"tickets in the draw: {sum(r[4] for r in eligible)}\n"
        f"Telegram only without email (can't win): {len(no_email)}\n\n"
        f"Now run <code>/gw_draw {site.code}</code>."
    )


@router.message(Command("gw_draw"))
async def gw_draw(message: Message, command: CommandObject):
    """/gw_draw <site> [N] — случайный победитель по последнему снимку, с учётом билетов. Воспроизводимо по seed."""
    if not is_admin(message.from_user.id):
        return
    args = _args(command)
    site = get_site(args[0]) if args else None
    if not site:
        await message.answer(f"Usage: <code>/gw_draw site [N]</code>\nDraws: <code>{SITE_LIST}</code>")
        return
    count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
    freeze = await gw_db.last_freeze(site.code)
    if not freeze:
        await message.answer(f"No snapshot yet. Run <code>/gw_freeze {site.code}</code> first.")
        return

    already = await gw_db.winner_entry_ids(site.code)
    snap = await gw_db.snapshot(freeze["id"])
    pool = [r for r in snap if r["email"] and r["tickets"] > 0 and r["entry_id"] not in already]
    if not pool:
        await message.answer("No participants left to draw from.")
        return

    seed = secrets.token_hex(8)
    rng = random.Random(f"{freeze['id']}:{seed}")  # снимок + seed = тот же результат при повторе
    weights = [r["tickets"] for r in pool]
    total = sum(weights)
    picked = []
    for _ in range(min(count, len(pool))):
        i = rng.choices(range(len(pool)), weights=weights, k=1)[0]
        picked.append(pool.pop(i))
        weights.pop(i)

    lines = [f"🏆 <b>{escape(site.name)} — winner{'s' if len(picked) > 1 else ''}</b>",
             f"Snapshot #{freeze['id']} ({freeze['frozen_at'][:16]} UTC) · "
             f"{len(pool) + len(picked)} participants · {total} tickets · seed <code>{seed}</code>", ""]
    for r in picked:
        e = await gw_db.get_entry(r["entry_id"])
        await gw_db.save_winner(site.code, r["entry_id"], r["tickets"], total, freeze["id"], seed,
                                message.from_user.id)
        dom = f" · {escape(e['origin'])}" if e and e.get("origin") else ""
        tg = (f"Telegram: <code>{e['tg_user_id']}</code>"
              + (f" @{escape(e['tg_username'])}" if e.get("tg_username") else "")
              + f"\nMessage in bot: <code>/msg {e['tg_user_id']} text</code>"
              if e and e.get("tg_user_id") else "Telegram: not connected (email only)")
        lines.append(f"📧 <code>{escape(r['email'])}</code>{dom} · tickets: {r['tickets']}\n{tg}")
    lines.append("\nNeed another one (winner didn't reply)? Run the same command again — "
                 "previous winners are excluded.")
    await message.answer("\n".join(lines))


@router.message(Command("gw_winners"))
async def gw_winners(message: Message, command: CommandObject):
    if not is_admin(message.from_user.id):
        return
    args = _args(command)
    site = get_site(args[0]) if args else None
    rows = await gw_db.winners(site.code if site else None)
    if not rows:
        await message.answer("No winners drawn yet.")
        return
    lines = ["🏆 <b>Drawn winners</b>"]
    for w in rows:
        lines.append(f"{w['site']} · {w['drawn_at'][:16]} · <code>{escape(w['email'] or '')}</code>"
                     f" · tickets {w['tickets']}/{w['pool']} · snapshot #{w['freeze_id']} · seed {w['seed']}")
    await message.answer("\n".join(lines))


@router.message(Command("gw_export"))
async def gw_export(message: Message, command: CommandObject):
    """/gw_export [site] — CSV со всеми участниками, согласиями и билетами."""
    if not is_admin(message.from_user.id):
        return
    args = _args(command)
    site = get_site(args[0]) if args else None
    entries = await gw_db.site_entries(site.code if site else None)
    winners = {(w["site"], w["entry_id"]) for w in await gw_db.winners()}
    frozen = {}
    for code in ([site.code] if site else list(SITES)):
        f = await gw_db.last_freeze(code)
        if f:
            frozen.update({r["entry_id"]: r["tickets"] for r in await gw_db.snapshot(f["id"])})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["site", "domain", "page", "lang", "entry_path", "email", "created_at",
                "age_confirmed_at", "newsletter", "newsletter_at", "newsletter_source", "mailchimp_at",
                "tg_user_id", "tg_username", "linked_at", "in_channel", "subscribed_at",
                "tickets_now", "tickets_frozen", "winner"])
    for e in entries:
        w.writerow([e["site"], e["origin"] or "", e["page"] or "", e["lang"] or "", e["entry_path"],
                    e["email"] or "", e["created_at"], e["age_confirmed_at"] or "",
                    "yes" if e["marketing"] else "no", e["marketing_at"] or "", e["marketing_source"] or "",
                    e["mailchimp_at"] or "", e["tg_user_id"] or "", e["tg_username"] or "",
                    e["linked_at"] or "", e["tg_subscribed"], e["subscribed_at"] or "",
                    gw_db.tickets_of(e), frozen.get(e["id"], ""),
                    "yes" if (e["site"], e["id"]) in winners else ""])
    name = f"snow_ticket_{site.code if site else 'all'}_{dt.date.today().isoformat()}.csv"
    await message.answer_document(
        BufferedInputFile(buf.getvalue().encode("utf-8-sig"), filename=name),
        caption=f"{len(entries)} participants",
    )


@router.message(Command("gw_remind_all"))
async def gw_remind_all(message: Message, bot: Bot):
    """Разослать всем участникам напоминание «оставайтесь в канале до розыгрыша» (один раз на человека)."""
    if not is_admin(message.from_user.id):
        return
    from gw_jobs import send_final_reminders
    sent, total = await send_final_reminders(bot)
    await message.answer(f"Reminder sent to {sent} of {total} participants.")


@router.message(Command("gw_fixorigins"))
async def gw_fixorigins(message: Message, command: CommandObject):
    """/gw_fixorigins [apply] — вернуть домен заявкам, созданным до правки резолва.

    До 7 декабря домен брался из поля site, которое на хорватской сетке у всех
    доменов одинаковое. Настоящий домен сохранился в page — отсюда и берём.
    Без apply только показывает, что изменится.
    """
    if not is_admin(message.from_user.id):
        return
    apply = "apply" in _args(command)
    changes: dict[str, int] = {}
    fixed = 0
    for e in await gw_db.entries_with_page():
        site = get_site(e["site"])
        real = public_domain(site, known_domain(e["page"])) if site else None
        if not site or not real or real == e["origin"] or real not in site.domains:
            continue
        changes[f"{e['origin'] or '—'} → {real}"] = changes.get(f"{e['origin'] or '—'} → {real}", 0) + 1
        if apply:
            await gw_db.update(e["id"], origin=real)
        fixed += 1
    if not fixed:
        await message.answer("Origins are already correct, nothing to fix.")
        return
    lines = [f"{'Fixed' if apply else 'Would fix'} <b>{fixed}</b> entries:"]
    lines += [f"· {escape(k)}: {v}" for k, v in sorted(changes.items(), key=lambda kv: -kv[1])]
    if not apply:
        lines.append("\nRun <code>/gw_fixorigins apply</code> to write the changes.")
    await message.answer("\n".join(lines))


@router.message(Command("gw_mailchimp"))
async def gw_mailchimp_cmd(message: Message, command: CommandObject):
    """Догнать в Mailchimp всех участников с email. С `resync` — прогнать заново всех."""
    if not is_admin(message.from_user.id):
        return
    if not gw_mailchimp.configured():
        await message.answer("Mailchimp is not configured: set MAILCHIMP_API_KEY and MAILCHIMP_LIST_ID "
                             "(or MAILCHIMP_LIST_ID_<SITE> per draw).")
        return
    if "resync" in _args(command):
        reset = await gw_db.mailchimp_reset()
        await message.answer(f"Re-syncing {reset} contacts from scratch, this may take a minute…")
    ok, total = await gw_mailchimp.sync_pending()
    lines = [f"Mailchimp: synced {ok} of {total} pending contacts."]
    rejected = await gw_db.mailchimp_rejected()
    if rejected:
        lines.append(f"\nRejected by Mailchimp — not retried ({len(rejected)}):")
        for e in rejected[:20]:
            reason = (e["mailchimp_error"] or "").split(":", 1)[0]
            lines.append(f"· {escape(e['email'] or '')} ({e['site']}) — {escape(reason)}")
        if len(rejected) > 20:
            lines.append(f"…and {len(rejected) - 20} more")
    await message.answer("\n".join(lines))


# Должен стоять последним: ловит всё, что не поймали команды выше
@router.message()
async def giveaway_fallback(message: Message, bot: Bot):
    """Участник пишет боту: email (если бот его ждёт) или любое сообщение — пересылаем админам и показываем билеты."""
    text = (message.text or "").strip()
    if is_admin(message.from_user.id):
        if not GW_ONLY:
            raise SkipHandler()
        await message.answer(
            "Snow Ticket admin commands:\n/gw_stats · /gw_check · /gw_links\n"
            "/gw_freeze site · /gw_draw site [N] · /gw_winners [site] · /gw_export [site]\n"
            f"/gw_remind_all · /gw_mailchimp · /gw_fixorigins\nDraws: <code>{SITE_LIST}</code>"
        )
        return

    entries = await gw_db.entries_of_user(message.from_user.id)
    if not entries:
        if not GW_ONLY:
            raise SkipHandler()
        await relay.to_admins(bot, message)
        await send_intro(bot, message.chat.id, message.from_user.language_code)
        return

    # Ждём email: тот, кого спрашивали, или единственный участник без email
    waiting = await gw_db.awaiting_email_entry(message.from_user.id)
    no_email = [e for e in entries if not e.get("email")]
    candidate = waiting or (no_email[0] if len(no_email) == 1 else None)
    if candidate and text and not text.startswith("/"):
        site = get_site(candidate["site"])
        email = text.lower()
        if site and EMAIL_RE.match(email) and len(email) <= 254:
            await process_email(bot, message, candidate, site, email)
            return
        if site and waiting and "@" in text:
            await message.answer(gt(site.lang, "email_bad"))
            return

    await db.touch(message.from_user.id)
    await relay.to_admins(bot, message)
    for entry in entries:
        site = get_site(entry["site"])
        if site:
            await message.answer(status_text(entry, site), reply_markup=status_kb(entry, site))
