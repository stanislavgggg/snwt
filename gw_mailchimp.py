"""
Mailchimp: отправка email участника в аудиторию, только если он согласился на рассылку
(галочка в форме или «Да» в боте). Без MAILCHIMP_API_KEY / MAILCHIMP_LIST_ID ничего не делает.
"""
import hashlib
import logging

import aiohttp

import gw_db
from gw_config import MAILCHIMP_API_KEY, MAILCHIMP_LIST_ID, MAILCHIMP_STATUS, MAILCHIMP_TAG

log = logging.getLogger("gw_mailchimp")


def configured() -> bool:
    return bool(MAILCHIMP_API_KEY and MAILCHIMP_LIST_ID and "-" in MAILCHIMP_API_KEY)


async def sync_entry(entry: dict) -> bool:
    """Добавляет или обновляет контакт и ставит теги. True — успешно."""
    if not configured() or not entry.get("email") or not entry.get("marketing"):
        return False
    dc = MAILCHIMP_API_KEY.rsplit("-", 1)[1]
    base = f"https://{dc}.api.mailchimp.com/3.0/lists/{MAILCHIMP_LIST_ID}/members"
    member = hashlib.md5(entry["email"].lower().encode()).hexdigest()
    auth = aiohttp.BasicAuth("anystring", MAILCHIMP_API_KEY)
    tags = [t for t in (MAILCHIMP_TAG, f"draw-{entry['site']}", entry.get("origin"),
                        f"lang-{entry['lang']}" if entry.get("lang") else None) if t]
    try:
        async with aiohttp.ClientSession(auth=auth, timeout=aiohttp.ClientTimeout(total=15)) as s:
            async with s.put(f"{base}/{member}", json={
                "email_address": entry["email"],
                "status_if_new": MAILCHIMP_STATUS,
            }) as r:
                if r.status >= 300:
                    log.warning("Mailchimp member %s: %s %s", entry["id"], r.status, await r.text())
                    return False
            async with s.post(f"{base}/{member}/tags", json={
                "tags": [{"name": t, "status": "active"} for t in tags],
            }) as r:
                if r.status >= 300:
                    log.warning("Mailchimp tags %s: %s %s", entry["id"], r.status, await r.text())
    except Exception as e:  # noqa: BLE001
        log.warning("Mailchimp error for entry %s: %s", entry["id"], e)
        return False
    await gw_db.update(entry["id"], mailchimp_at=gw_db.now())
    return True


async def sync_pending() -> tuple[int, int]:
    """Догоняет всех согласившихся, кто ещё не ушёл в Mailchimp. (успешно, всего)"""
    if not configured():
        return 0, 0
    pending = await gw_db.need_mailchimp()
    ok = 0
    for e in pending:
        ok += await sync_entry(e)
    return ok, len(pending)
