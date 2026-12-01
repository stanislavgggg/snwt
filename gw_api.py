"""
HTTP API для формы розыгрыша на сайтах.

POST /api/giveaway/entry  — email + сайт → уникальная ссылка в бота
GET  /api/giveaway/health — проверка, что сервис жив

Контракт для IT-команды описан в GIVEAWAY_API.md.
"""
import logging
import re
import time
from collections import defaultdict, deque

from aiohttp import web

import gw_db
from gw_config import (
    DEEP_LINK_PREFIX,
    GW_ALLOWED_ORIGINS,
    GW_RATE_LIMIT,
    GW_RATE_WINDOW,
    GW_REQUIRE_CONSENT,
    TICKETS_EMAIL,
    domain_of,
    get_site,
)
from handlers.giveaway import is_closed

log = logging.getLogger("gw_api")

EMAIL_RE = re.compile(r"^[^@\s<>\"']{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
SOURCE_RE = re.compile(r"[^A-Za-z0-9_.\-]")
TRUE_VALUES = {"1", "true", "yes", "on"}

_hits: dict[str, deque] = defaultdict(deque)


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
    if origin and ("*" in GW_ALLOWED_ORIGINS or origin.lower() in GW_ALLOWED_ORIGINS):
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
        return _json(request, {"ok": True, "bot_url": "", "already_registered": False})

    if is_closed():
        return _err(request, "closed", 403)

    site = get_site(field("site"))
    if not site:
        return _err(request, "unknown_site")

    email = field("email").lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        return _err(request, "invalid_email")

    consent = field("consent").lower() in TRUE_VALUES or data.get("consent") is True
    if GW_REQUIRE_CONSENT and not consent:
        return _err(request, "consent_required")

    ip = _client_ip(request)
    if _rate_limited(ip):
        return _err(request, "rate_limited", 429)

    source = SOURCE_RE.sub("", field("source"))[:64] or None
    lang = field("lang")[:8] or None

    origin = domain_of(request.headers.get("Origin") or request.headers.get("Referer"))
    origin = origin if origin in site.domains else None  # только «свои» домены, иначе мусор в статистике
    row, created = await gw_db.create_or_get_entry(site.code, email, consent, source, lang, ip, origin)
    bot_url = f"https://t.me/{request.app['bot_username']}?start={DEEP_LINK_PREFIX}{row['token']}"
    if created:
        log.info("giveaway entry: site=%s origin=%s source=%s", site.code, origin, source)

    # Обычная HTML-форма без JS: сразу редирект в бота
    if is_form and field("redirect").lower() in TRUE_VALUES:
        raise web.HTTPSeeOther(bot_url)

    return _json(request, {
        "ok": True,
        "bot_url": bot_url,
        "already_registered": not created,
        "tickets": gw_db.tickets_of(row),
        "email_tickets": TICKETS_EMAIL,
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
