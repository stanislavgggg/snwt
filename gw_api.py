"""
HTTP API для попапа розыгрыша на сайтах.

POST /api/giveaway/entry  — оба пути попапа (email-форма и кнопка Telegram) → личная ссылка в бота
GET  /api/giveaway/health — проверка, что сервис жив

Контракт для IT-команды: GIVEAWAY_API.md.
"""
import asyncio
import logging
import re
import time
from collections import defaultdict, deque

from aiohttp import web

import gw_db
import gw_mailchimp
from gw_config import (
    DEEP_LINK_PREFIX,
    GW_RATE_LIMIT,
    GW_RATE_WINDOW,
    get_site,
    is_closed,
    known_domain,
    origin_allowed,
    public_domain,
)

log = logging.getLogger("gw_api")

EMAIL_RE = re.compile(r"^[^@\s<>\"']{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
SAFE_RE = re.compile(r"[^A-Za-z0-9_.\-]")
TRUE_VALUES = {"1", "true", "yes", "on"}

_hits: dict[str, deque] = defaultdict(deque)
# Ссылки на фоновые задачи: без них задачу может собрать сборщик мусора на полпути
_tasks: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _client_ip(request: web.Request) -> str:
    fwd = request.headers.get("X-Forwarded-For", "")
    return fwd.split(",")[0].strip() if fwd else (request.remote or "")


def _rate_limited(ip: str) -> bool:
    now = time.monotonic()
    q = _hits[ip]
    while q and now - q[0] > GW_RATE_WINDOW:
        q.popleft()
    if len(q) >= GW_RATE_LIMIT:
        return True
    q.append(now)
    return False


def _cors(request: web.Request, resp: web.StreamResponse) -> web.StreamResponse:
    origin = (request.headers.get("Origin") or "").rstrip("/")
    if origin and origin_allowed(origin):
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Max-Age"] = "86400"
    return resp


def _json(request, payload: dict, status: int = 200) -> web.Response:
    return _cors(request, web.json_response(payload, status=status))


def _err(request, code: str, status: int = 400) -> web.Response:
    return _json(request, {"ok": False, "error": code}, status)


def _truthy(v) -> bool:
    return v is True or (isinstance(v, (int, float)) and v == 1) or str(v).strip().lower() in TRUE_VALUES


async def options(request: web.Request) -> web.Response:
    return _cors(request, web.Response(status=204))


async def health(request: web.Request) -> web.Response:
    return _json(request, {"ok": True, "closed": is_closed()})


async def entry(request: web.Request) -> web.Response:
    if request.content_type == "application/json":
        try:
            data = await request.json()
            if not isinstance(data, dict):
                raise ValueError
        except Exception:  # noqa: BLE001
            return _err(request, "bad_request")
        is_form = False
    else:
        data = dict(await request.post())
        is_form = True

    def field(name: str) -> str:
        v = data.get(name)
        return "" if v is None else str(v).strip()

    # Honeypot: скрытое поле, которое заполняют только боты
    if field("website"):
        return _json(request, {"ok": True, "bot_url": "", "already": False})

    if is_closed():
        return _err(request, "closed", 403)

    # Домен, с которого реально пришёл человек. Поле site приходит из вёрстки сайта и
    # на части доменов заполнено одинаково (все хорватские слали hrk.hr), поэтому сначала
    # смотрим Origin/Referer/page и только потом поле site.
    page = field("page")[:500] or None
    signals = (request.headers.get("Origin"), request.headers.get("Referer"), page, field("site"))
    site = origin = None
    for candidate in signals:
        d = known_domain(candidate)
        if d:
            site, origin = get_site(d), d
            break
    # Домена нет (поддомен, стейджинг, пустые заголовки) — принимаем код розыгрыша
    site = site or get_site(field("site"))
    if not site:
        log.warning("unknown_site: site=%r origin=%r referer=%r page=%r", field("site"),
                    request.headers.get("Origin"), request.headers.get("Referer"), page)
        return _err(request, "unknown_site")

    # age_confirmed — галочка 18+ (старое имя поля consent тоже принимается)
    age_ok = _truthy(data.get("age_confirmed")) or _truthy(data.get("consent"))
    if not age_ok:
        return _err(request, "age_confirmation_required")

    raw_email = field("email").lower()
    path = field("channel").lower() or ("form" if raw_email else "telegram")
    if path not in ("form", "telegram"):
        return _err(request, "bad_channel")
    if path == "form" or raw_email:
        if len(raw_email) > 254 or not EMAIL_RE.match(raw_email):
            return _err(request, "invalid_email")

    ip = _client_ip(request)
    if _rate_limited(ip):
        return _err(request, "rate_limited", 429)

    origin = public_domain(site, origin)
    if origin not in site.domains:
        origin = None
    lang = SAFE_RE.sub("", field("lang"))[:8] or None
    source = SAFE_RE.sub("", field("source"))[:64] or None
    marketing = _truthy(data.get("marketing"))

    if raw_email:
        row, created = await gw_db.create_form_entry(
            site.code, raw_email, marketing=marketing, origin=origin, page=page,
            lang=lang, source=source, ip=ip)
        already = not created
        # Теги розыгрыша нужны всем участникам, не только согласившимся на рассылку
        if not row.get("mailchimp_at"):
            _spawn(gw_mailchimp.sync_entry(row))
    else:
        row = await gw_db.create_telegram_entry(
            site.code, origin=origin, page=page, lang=lang, source=source, ip=ip)
        already = False

    bot_url = f"https://t.me/{request.app['bot_username']}?start={DEEP_LINK_PREFIX}{row['token']}"
    log.info("giveaway entry: site=%s path=%s origin=%s already=%s", site.code, path, origin, already)

    # Обычная HTML-форма без JS: сразу редирект в бота
    if is_form and field("redirect").lower() in TRUE_VALUES:
        raise web.HTTPSeeOther(bot_url)

    return _json(request, {
        "ok": True,
        "bot_url": bot_url,
        "already": already,
        "already_registered": already,  # старое имя поля
        "tickets": gw_db.tickets_of(row),
    })


def build_app(bot_username: str) -> web.Application:
    app = web.Application(client_max_size=16 * 1024)
    app["bot_username"] = bot_username
    app.router.add_post("/api/giveaway/entry", entry)
    app.router.add_route("OPTIONS", "/api/giveaway/entry", options)
    app.router.add_get("/api/giveaway/health", health)
    app.router.add_get("/", health)
    return app


async def start(bot_username: str, port: int) -> web.AppRunner:
    runner = web.AppRunner(build_app(bot_username), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    log.info("Giveaway API listening on :%s", port)
    return runner
