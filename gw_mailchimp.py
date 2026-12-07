"""
Mailchimp: контакт участника розыгрыша и теги.

Теги ставятся всем, у кого есть email, — на них завязаны письма розыгрыша:
  snow-ticket-2026 (MAILCHIMP_TAG), draw-<розыгрыш>, домен, lang-<язык>
  tg-joined / tg-not-joined — статус подписки на канал (взаимоисключающие,
  обновляются при каждой смене подписки)

Согласие на рассылку решает только статус контакта:
  согласился    → subscribed (MAILCHIMP_STATUS), попадает в маркетинговые рассылки
  не согласился → transactional (MAILCHIMP_STATUS_NO_CONSENT): контакт в аудитории есть,
                  теги и письма розыгрыша работают, в рассылки он не попадает
Прежнее поведение (в Mailchimp уходят только согласившиеся) возвращает GW_MAILCHIMP_ALL=0.
Без MAILCHIMP_API_KEY / MAILCHIMP_LIST_ID модуль ничего не делает.
"""
import hashlib
import logging

import aiohttp

import gw_db
from gw_config import (
    GW_MAILCHIMP_ALL,
    MAILCHIMP_STATUS,
    MAILCHIMP_STATUS_NO_CONSENT,
    MAILCHIMP_TAG,
    SITES,
    mailchimp_for,
)

TAG_TG_JOINED = "tg-joined"
TAG_TG_NOT_JOINED = "tg-not-joined"

# Отказы Mailchimp по самому адресу: повторять бесполезно, адрес не примут никогда.
# Удалённый контакт может вернуться только сам, через форму подписки Mailchimp.
PERMANENT = {
    "Forgotten Email Not Subscribed",   # контакт удалён навсегда, повторный импорт запрещён
    "Invalid Resource",                 # адрес выглядит поддельным или неверным
    "Member In Compliance State",       # контакт заблокирован правилами Mailchimp
}

log = logging.getLogger("gw_mailchimp")


def configured(site_code: str | None = None) -> bool:
    """Настроен для розыгрыша, а без кода — хотя бы для одного."""
    codes = [site_code] if site_code else list(SITES)
    return any(mailchimp_for(c)[0] for c in codes)


def wanted(entry: dict) -> bool:
    """Нужно ли отправлять этого участника в Mailchimp."""
    return bool(entry.get("email")) and (GW_MAILCHIMP_ALL or bool(entry.get("marketing")))


async def sync_entry(entry: dict) -> bool:
    """Добавляет или обновляет контакт и ставит теги. True — успешно."""
    api_key, list_id = mailchimp_for(entry["site"])
    if not api_key or not wanted(entry):
        return False
    marketing = bool(entry.get("marketing"))
    dc = api_key.rsplit("-", 1)[1]
    base = f"https://{dc}.api.mailchimp.com/3.0/lists/{list_id}/members"
    member = hashlib.md5(entry["email"].lower().encode()).hexdigest()
    auth = aiohttp.BasicAuth("anystring", api_key)
    tags = [t for t in (MAILCHIMP_TAG, f"draw-{entry['site']}", entry.get("origin"),
                        f"lang-{entry['lang']}" if entry.get("lang") else None) if t]
    joined = 1 if entry.get("tg_subscribed") else 0
    tag_payload = [{"name": t, "status": "active"} for t in tags] + [
        {"name": TAG_TG_JOINED, "status": "active" if joined else "inactive"},
        {"name": TAG_TG_NOT_JOINED, "status": "inactive" if joined else "active"},
    ]
    body = {
        "email_address": entry["email"],
        "status_if_new": MAILCHIMP_STATUS if marketing else MAILCHIMP_STATUS_NO_CONSENT,
    }

    async def reject(resp) -> None:
        """Отказ по самому адресу — запоминаем, чтобы не долбить Mailchimp каждую минуту."""
        text = await resp.text()
        try:
            title = (await resp.json()).get("title", "")
        except Exception:  # noqa: BLE001
            title = ""
        if title in PERMANENT:
            log.warning("Mailchimp rejected %s (%s): %s — больше не повторяем",
                        entry["id"], entry["email"], title)
            await gw_db.update(entry["id"], mailchimp_error=f"{title}: {text[:300]}")
        else:
            log.warning("Mailchimp member %s: %s %s", entry["id"], resp.status, text)

    try:
        async with aiohttp.ClientSession(auth=auth, timeout=aiohttp.ClientTimeout(total=15)) as s:
            # Согласие пришло позже, чем контакт: поднимаем transactional до подписчика.
            # Статус остальных (в том числе отписавшихся) не трогаем.
            if marketing:
                async with s.get(f"{base}/{member}", params={"fields": "status"}) as r:
                    current = (await r.json()).get("status") if r.status < 300 else None
                if current == "transactional":
                    body["status"] = MAILCHIMP_STATUS
            async with s.put(f"{base}/{member}", json=body) as r:
                if r.status >= 300:
                    await reject(r)
                    return False
            async with s.post(f"{base}/{member}/tags", json={"tags": tag_payload}) as r:
                if r.status >= 300:
                    log.warning("Mailchimp tags %s: %s %s", entry["id"], r.status, await r.text())
                    return False
    except Exception as e:  # noqa: BLE001
        log.warning("Mailchimp error for entry %s: %s", entry["id"], e)
        return False
    await gw_db.update(entry["id"], mailchimp_at=entry.get("mailchimp_at") or gw_db.now(),
                       mailchimp_tg=joined)
    return True


async def sync_pending() -> tuple[int, int]:
    """Догоняет новых участников и тех, у кого сменился статус канала. (успешно, всего)"""
    if not configured():
        return 0, 0
    pending = [e for e in await gw_db.need_mailchimp() if configured(e["site"]) and wanted(e)]
    ok = 0
    for e in pending:
        ok += await sync_entry(e)
    return ok, len(pending)
