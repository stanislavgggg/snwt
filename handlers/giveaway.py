"""
Розыгрыш: пользовательская часть (deep-link gw_<token>, проверка подписки,
статус билетов) и админ-команды (/gw_stats, /gw_draw, /gw_export, /gw_check,
/gw_links, /gw_winners).
"""
import asyncio
import csv
import datetime as dt
import io
import logging
import os
import secrets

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
from html import escape

import db
import gw_db
import relay
from config import ADMIN_IDS, IMAGES_DIR
from gate import check_member
from gw_config import (
    DEEP_LINK_PREFIX,
    GW_CLOSES_AT,
    GW_ONLY,
    PUBLIC_URL,
    SITES,
    TICKETS_EMAIL,
    TICKETS_TELEGRAM,
    get_site,
)
from gw_texts import gt

router = Router()
log = logging.getLogger(__name__)

SITE_LIST = ", ".join(SITES)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def is_closed() -> bool:
    if not GW_CLOSES_AT:
        return False
    try:
        closes = dt.datetime.fromisoformat(GW_CLOSES_AT)
        if closes.tzinfo is None:
            closes = closes.replace(tzinfo=dt.timezone.utc)
        return dt.datetime.now(dt.timezone.utc) >= closes
    except ValueError:
        log.error("GW_CLOSES_AT has a wrong format: %s", GW_CLOSES_AT)
        return False


async def alert_admins(bot: Bot, text: str) -> None:
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, text)
        except Exception:  # noqa: BLE001
            pass


IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def gw_image(site_code: str | None = None):
    """Картинка розыгрыша: image/gw_<site>.* → image/gw.*  (нет файла — None)."""
    names = ([f"gw_{site_code}"] if site_code else []) + ["gw"]
    for name in names:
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
    """Обновляет сообщение под кнопкой (фото — через подпись), иначе шлёт новое."""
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
# Экраны
# --------------------------------------------------------------------------
def join_kb(entry: dict, site) -> InlineKeyboardMarkup:
    lang = site.lang
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=gt(lang, "btn_join", title=site.channel_title), url=site.channel_url)],
        [InlineKeyboardButton(text=gt(lang, "btn_check"), callback_data=f"gwchk:{entry['id']}")],
    ])


def status_kb(entry: dict, site) -> InlineKeyboardMarkup:
    rows = []
    if site.channel_ready and not entry.get("tg_subscribed"):
        rows.append([InlineKeyboardButton(
            text=gt(site.lang, "btn_join", title=site.channel_title), url=site.channel_url)])
        rows.append([InlineKeyboardButton(
            text=gt(site.lang, "btn_check"), callback_data=f"gwchk:{entry['id']}")])
    rows.append([InlineKeyboardButton(
        text=gt(site.lang, "btn_status"), callback_data=f"gwst:{entry['id']}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def display_name(entry: dict, site) -> str:
    """Для сайта с несколькими доменами показываем тот домен, с которого пришёл человек."""
    origin = entry.get("origin")
    if site.multi_domain and origin:
        return origin[:1].upper() + origin[1:]
    return site.name


def status_text(entry: dict, site) -> str:
    tg_line = gt(site.lang, "tg_yes" if entry.get("tg_subscribed") else "tg_no", tg_t=TICKETS_TELEGRAM)
    return gt(
        site.lang, "status",
        site=escape(display_name(entry, site)), total=gw_db.tickets_of(entry),
        email_t=TICKETS_EMAIL, tg_line=tg_line,
    )


async def refresh_subscription(bot: Bot, entry: dict, site) -> tuple[dict, str | None]:
    """Проверяет подписку на канал сайта и сохраняет. Возвращает (заявка, ошибка_проверки)."""
    if not site.channel_ready or not entry.get("tg_user_id"):
        return entry, None
    ok, status = await check_member(bot, site.chat_id, entry["tg_user_id"])
    error = None if (ok or status in ("left", "kicked", "restricted")) else status
    if error is None:
        await gw_db.set_subscribed(entry["id"], ok)
    return await gw_db.get_entry(entry["id"]), error


async def show_entry(bot: Bot, chat_id: int, entry: dict, site) -> None:
    """После привязки: если уже подписан — статус, иначе приглашение в канал."""
    entry, error = await refresh_subscription(bot, entry, site)
    if error:
        await alert_admins(bot, f"⚠️ <b>Giveaway: channel check is failing</b> for {site.code}\n"
                                f"<code>{site.chat_id}</code>\n<code>{escape(error)}</code>\n\nRun /gw_check.")
    if not site.channel_ready:
        await alert_admins(bot, f"⚠️ Giveaway: channel for <b>{site.code}</b> is not set "
                                f"(GW_{site.code.upper()}_CHAT / _URL). Users get only the email ticket.")
        await bot.send_message(chat_id, gt(site.lang, "join_no_channel",
                                           site=escape(display_name(entry, site)), email_t=TICKETS_EMAIL),
                               reply_markup=status_kb(entry, site))
        return
    if entry.get("tg_subscribed"):
        await bot.send_message(chat_id, status_text(entry, site), reply_markup=status_kb(entry, site))
        return
    await send_with_image(
        bot, chat_id,
        gt(site.lang, "join", site=escape(display_name(entry, site)), email_t=TICKETS_EMAIL, tg_t=TICKETS_TELEGRAM),
        join_kb(entry, site), site.code,
    )


# --------------------------------------------------------------------------
# Пользователь
# --------------------------------------------------------------------------
@router.message(CommandStart(deep_link=True, magic=F.args.startswith(DEEP_LINK_PREFIX)))
async def start_giveaway(message: Message, command: CommandObject, bot: Bot):
    token = command.args[len(DEEP_LINK_PREFIX):].strip()
    entry = await gw_db.get_by_token(token)
    site = get_site(entry["site"]) if entry else None
    lang = site.lang if site else "en"

    u = message.from_user
    await db.upsert_user(
        user_id=u.id, username=u.username, first_name=u.first_name,
        lang=u.language_code, geo=None,
        source=f"gw_{entry['site']}" if entry else "gw_badlink",
    )

    if not entry or not site:
        await message.answer(gt(lang, "bad_link"))
        return

    if entry.get("tg_user_id") and entry["tg_user_id"] != u.id:
        await message.answer(gt(lang, "link_taken"))
        return

    if not entry.get("tg_user_id"):
        other = await gw_db.user_entry_for_site(u.id, site.code)
        if other:
            await message.answer(gt(lang, "already_in"))
            await message.answer(status_text(other, site), reply_markup=status_kb(other, site))
            return
        if is_closed():
            await message.answer(gt(lang, "closed"))
            return
        await gw_db.link_telegram(entry["id"], u.id, u.username, u.first_name)
        entry = await gw_db.get_entry(entry["id"])

    await show_entry(bot, message.chat.id, entry, site)


@router.message(CommandStart())
async def start_plain(message: Message, bot: Bot):
    """Обычный /start: если человек в розыгрыше — показываем его билеты, иначе старый сценарий бота."""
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


async def _own_entry(call: CallbackQuery):
    try:
        entry_id = int(call.data.split(":", 1)[1])
    except ValueError:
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
    was = bool(entry.get("tg_subscribed"))
    entry, error = await refresh_subscription(bot, entry, site)
    if error:
        await alert_admins(bot, f"⚠️ <b>Giveaway: channel check is failing</b> for {site.code}\n"
                                f"<code>{site.chat_id}</code>\n<code>{escape(error)}</code>\n\nRun /gw_check.")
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


# --------------------------------------------------------------------------
# Админ
# --------------------------------------------------------------------------
def _site_arg(command: CommandObject) -> tuple[str | None, list[str]]:
    parts = (command.args or "").split()
    return (parts[0].lower() if parts else None), parts[1:]




@router.message(Command("gw_stats"))
async def gw_stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    rows = {r["site"]: r for r in await gw_db.site_stats()}
    lines = ["🎁 <b>Holiday prize draw</b>", f"Tickets: email {TICKETS_EMAIL}, Telegram +{TICKETS_TELEGRAM}", ""]
    for code, site in SITES.items():
        r = rows.get(code) or {}
        entries = r.get("entries") or 0
        linked = r.get("linked") or 0
        subs = r.get("subscribed") or 0
        tickets = entries * TICKETS_EMAIL + subs * TICKETS_TELEGRAM
        conv = f"{subs / entries * 100:.0f}%" if entries else "—"
        lines.append(
            f"<b>{escape(site.name)}</b> ({code}){'' if site.channel_ready else ' ⚠️ no channel'}\n"
            f"Emails: {entries} (24h: {r.get('last24h') or 0}) · opened bot: {linked} · "
            f"in channel: {subs} ({conv})\nTickets: {tickets}"
        )
        if site.multi_domain and entries:
            for o in await gw_db.origin_stats(code):
                lines.append(f"   · {escape(o['origin'])}: {o['entries']} emails, {o['subscribed'] or 0} in channel")
    if is_closed():
        lines.append("\n🔒 Entries are closed (GW_CLOSES_AT).")
    await message.answer("\n".join(lines))


@router.message(Command("gw_check"))
async def gw_check(message: Message, bot: Bot):
    """Проверяет, что бот админ в канале каждого сайта."""
    if not is_admin(message.from_user.id):
        return
    me = await bot.get_me()
    lines = ["🔎 <b>Giveaway channels</b>"]
    for code, site in SITES.items():
        if not site.channel_ready:
            lines.append(f"⚠️ {code}: channel not set (GW_{code.upper()}_CHAT, GW_{code.upper()}_URL)")
            continue
        ok, status = await check_member(bot, site.chat_id, me.id)
        good = status == "administrator"
        lines.append(f"{'✅' if good else '❌'} {code}: {escape(site.channel_title)} "
                     f"<code>{site.chat_id}</code> → bot status: <code>{escape(status)}</code>")
    lines.append("\nThe bot must be an admin in every channel, otherwise subscriptions can't be checked.")
    await message.answer("\n".join(lines))


@router.message(Command("gw_links"))
async def gw_links(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer(
        "🔗 <b>Giveaway API</b>\n\n"
        f"<code>POST {PUBLIC_URL}/api/giveaway/entry</code>\n"
        f"Health: <code>{PUBLIC_URL}/api/giveaway/health</code>\n\n"
        f"Site codes: <code>{SITE_LIST}</code> (all Croatian domains use <code>hr</code>)\n\n"
        "Body (JSON): <code>{\"email\": \"...\", \"site\": \"casinoguru\", \"consent\": true}</code>\n"
        "Answer: <code>{\"ok\": true, \"bot_url\": \"https://t.me/...\"}</code> → redirect the visitor there.\n\n"
        "Full contract for the IT team: GIVEAWAY_API.md in the repo."
    )


async def _recheck_site(bot: Bot, site) -> tuple[int, int, int]:
    """Перепроверка подписок всех привязанных участников сайта. (проверено, отписались, ошибок)."""
    checked = left = errors = 0
    for entry in await gw_db.linked_entries(site.code):
        ok, status = await check_member(bot, site.chat_id, entry["tg_user_id"])
        if ok or status in ("left", "kicked", "restricted"):
            if entry["tg_subscribed"] and not ok:
                left += 1
            await gw_db.set_subscribed(entry["id"], ok)
            checked += 1
        else:
            errors += 1
        await asyncio.sleep(0.05)
    return checked, left, errors


@router.message(Command("gw_draw"))
async def gw_draw(message: Message, command: CommandObject, bot: Bot):
    """/gw_draw <site> [count] — перепроверка подписок + случайный победитель с учётом билетов."""
    if not is_admin(message.from_user.id):
        return
    code, rest = _site_arg(command)
    site = get_site(code)
    if not site:
        await message.answer(f"Usage: <code>/gw_draw site [count]</code>\nSites: <code>{SITE_LIST}</code>")
        return
    count = int(rest[0]) if rest and rest[0].isdigit() else 1

    if site.channel_ready:
        await message.answer(f"⏳ Re-checking channel subscriptions for {site.code}…")
        checked, left, errors = await _recheck_site(bot, site)
        await message.answer(f"Checked {checked}, left the channel {left}, check errors {errors}.")
        if errors:
            await message.answer("⚠️ Some checks failed (run /gw_check). Those people keep their last known status.")

    already = await gw_db.winner_entry_ids(site.code)
    pool = [e for e in await gw_db.site_entries(site.code) if e["id"] not in already]
    if not pool:
        await message.answer("No participants left to draw from.")
        return

    rng = secrets.SystemRandom()
    weights = [gw_db.tickets_of(e) for e in pool]
    total_tickets = sum(weights)
    picked = []
    for _ in range(min(count, len(pool))):
        i = rng.choices(range(len(pool)), weights=weights, k=1)[0]
        picked.append((pool[i], weights[i]))
        pool.pop(i)
        weights.pop(i)

    lines = [f"🏆 <b>{escape(site.name)} — winner{'s' if len(picked) > 1 else ''}</b>",
             f"Pool: {len(pool) + len(picked)} participants, {total_tickets} tickets", ""]
    for entry, tickets in picked:
        await gw_db.save_winner(site.code, entry["id"], tickets, total_tickets, message.from_user.id)
        tg = (f"Telegram: <code>{entry['tg_user_id']}</code>"
              + (f" @{escape(entry['tg_username'])}" if entry.get("tg_username") else "")
              + f"\nMessage in bot: <code>/msg {entry['tg_user_id']} text</code>"
              if entry.get("tg_user_id") else "Telegram: not connected (email only)")
        dom = f" · {escape(entry['origin'])}" if entry.get("origin") else ""
        lines.append(f"📧 <code>{escape(entry['email'])}</code>{dom} · tickets: {tickets}\n{tg}")
    lines.append("\nNeed another one (winner didn't reply)? Run the same command again — "
                 "previous winners are excluded.")
    await message.answer("\n".join(lines))


@router.message(Command("gw_winners"))
async def gw_winners(message: Message, command: CommandObject):
    if not is_admin(message.from_user.id):
        return
    code, _ = _site_arg(command)
    rows = await gw_db.winners(code if get_site(code) else None)
    if not rows:
        await message.answer("No winners drawn yet.")
        return
    lines = ["🏆 <b>Drawn winners</b>"]
    for w in rows:
        lines.append(f"{w['site']} · {w['drawn_at'][:16]} · <code>{escape(w['email'])}</code> · "
                     f"tickets {w['tickets']}/{w['pool']}"
                     + (f" · <code>{w['tg_user_id']}</code>" if w.get("tg_user_id") else ""))
    await message.answer("\n".join(lines))


@router.message(Command("gw_export"))
async def gw_export(message: Message, command: CommandObject):
    """/gw_export [site] — CSV со всеми заявками (для email-рассылки и проверки)."""
    if not is_admin(message.from_user.id):
        return
    code, _ = _site_arg(command)
    site = get_site(code)
    entries = await gw_db.site_entries(site.code if site else None)
    winners = {(w["site"], w["entry_id"]) for w in await gw_db.winners()}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["site", "domain", "email", "created_at", "consent", "source", "tg_user_id", "tg_username",
                "linked_at", "in_channel", "checked_at", "tickets", "winner"])
    for e in entries:
        w.writerow([e["site"], e.get("origin") or "", e["email"], e["created_at"], e["consent"], e["source"] or "",
                    e["tg_user_id"] or "", e["tg_username"] or "", e["linked_at"] or "",
                    e["tg_subscribed"], e["checked_at"] or "", gw_db.tickets_of(e),
                    "yes" if (e["site"], e["id"]) in winners else ""])
    name = f"giveaway_{site.code if site else 'all'}_{dt.date.today().isoformat()}.csv"
    await message.answer_document(
        BufferedInputFile(buf.getvalue().encode("utf-8-sig"), filename=name),
        caption=f"{len(entries)} entries",
    )


# Должен стоять последним: ловит всё, что не поймали команды выше
@router.message()
async def giveaway_fallback(message: Message, bot: Bot):
    """Участник розыгрыша что-то написал: пересылаем админам и показываем билеты."""
    is_cmd = (message.text or "").startswith("/")
    if is_admin(message.from_user.id):
        if not GW_ONLY:
            raise SkipHandler()
        await message.answer(
            "Giveaway admin commands:\n/gw_stats · /gw_check · /gw_links\n"
            "/gw_draw site [N] · /gw_winners [site] · /gw_export [site]\n"
            f"Sites: <code>{SITE_LIST}</code>"
        )
        return
    if is_cmd and not GW_ONLY:
        raise SkipHandler()
    entries = await gw_db.entries_of_user(message.from_user.id)
    if not entries:
        if not GW_ONLY:
            raise SkipHandler()
        await relay.to_admins(bot, message)
        await send_intro(bot, message.chat.id, message.from_user.language_code)
        return
    await db.touch(message.from_user.id)
    await relay.to_admins(bot, message)
    for entry in entries:
        site = get_site(entry["site"])
        if site:
            await message.answer(status_text(entry, site), reply_markup=status_kb(entry, site))
