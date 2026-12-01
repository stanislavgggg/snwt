"""Розыгрыш: хранилище заявок и победителей (та же SQLite, что у бота)."""
import datetime as dt
import secrets

import aiosqlite

from config import DB_PATH
from gw_config import TICKETS_EMAIL, TICKETS_TELEGRAM

SCHEMA = """
CREATE TABLE IF NOT EXISTS gw_entries (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    site          TEXT NOT NULL,
    email         TEXT NOT NULL,
    token         TEXT NOT NULL UNIQUE,
    consent       INTEGER DEFAULT 0,
    source        TEXT,
    origin        TEXT,
    lang          TEXT,
    ip            TEXT,
    created_at    TEXT,
    tg_user_id    INTEGER,
    tg_username   TEXT,
    tg_first_name TEXT,
    linked_at     TEXT,
    tg_subscribed INTEGER DEFAULT 0,
    subscribed_at TEXT,
    checked_at    TEXT,
    UNIQUE (site, email)
);
CREATE INDEX IF NOT EXISTS idx_gw_site ON gw_entries(site);
CREATE INDEX IF NOT EXISTS idx_gw_tg   ON gw_entries(tg_user_id);

CREATE TABLE IF NOT EXISTS gw_winners (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    site      TEXT,
    entry_id  INTEGER,
    tickets   INTEGER,
    pool      INTEGER,
    drawn_at  TEXT,
    admin_id  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_gw_win_site ON gw_winners(site);
"""


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def tickets_of(entry: dict) -> int:
    """Билеты считаются на лету, чтобы смена правил в переменных сразу применялась."""
    return TICKETS_EMAIL + (TICKETS_TELEGRAM if entry.get("tg_subscribed") else 0)


async def init() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        cur = await db.execute("PRAGMA table_info(gw_entries)")
        cols = {r[1] for r in await cur.fetchall()}
        if "origin" not in cols:  # базы, созданные до появления колонки
            await db.execute("ALTER TABLE gw_entries ADD COLUMN origin TEXT")
        await db.commit()


async def _one(sql: str, args: tuple) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(sql, args)
        row = await cur.fetchone()
        return dict(row) if row else None


async def _all(sql: str, args: tuple = ()) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(sql, args)
        return [dict(r) for r in await cur.fetchall()]


async def _exec(sql: str, args: tuple) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(sql, args)
        await db.commit()


# ---------------------------------------------------------------- заявки
async def create_or_get_entry(
    site: str, email: str, consent: bool, source: str | None,
    lang: str | None, ip: str | None, origin: str | None = None,
) -> tuple[dict, bool]:
    """Возвращает (заявка, создана_сейчас). Повторный email на том же сайте = та же заявка."""
    existing = await get_by_email(site, email)
    if existing:
        return existing, False
    token = secrets.token_urlsafe(9)  # 12 символов [A-Za-z0-9_-], годится для deep-link
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                """INSERT INTO gw_entries (site, email, token, consent, source, origin, lang, ip, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (site, email, token, int(consent), source, origin, lang, ip, now()),
            )
            await db.commit()
        except aiosqlite.IntegrityError:
            pass  # параллельный запрос с тем же email успел первым
    entry = await get_by_email(site, email)
    return entry, entry["token"] == token


async def get_by_email(site: str, email: str) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE site = ? AND email = ?", (site, email))


async def get_by_token(token: str) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE token = ?", (token,))


async def get_entry(entry_id: int) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE id = ?", (entry_id,))


async def entries_of_user(tg_user_id: int) -> list[dict]:
    return await _all(
        "SELECT * FROM gw_entries WHERE tg_user_id = ? ORDER BY id", (tg_user_id,)
    )


async def user_entry_for_site(tg_user_id: int, site: str) -> dict | None:
    return await _one(
        "SELECT * FROM gw_entries WHERE tg_user_id = ? AND site = ?", (tg_user_id, site)
    )


async def link_telegram(entry_id: int, tg_user_id: int, username: str | None,
                        first_name: str | None) -> None:
    await _exec(
        """UPDATE gw_entries SET tg_user_id = ?, tg_username = ?, tg_first_name = ?, linked_at = ?
           WHERE id = ? AND tg_user_id IS NULL""",
        (tg_user_id, username, first_name, now(), entry_id),
    )


async def set_subscribed(entry_id: int, subscribed: bool) -> None:
    if subscribed:
        await _exec(
            """UPDATE gw_entries
               SET tg_subscribed = 1, checked_at = ?,
                   subscribed_at = COALESCE(subscribed_at, ?)
               WHERE id = ?""",
            (now(), now(), entry_id),
        )
    else:
        await _exec(
            "UPDATE gw_entries SET tg_subscribed = 0, checked_at = ? WHERE id = ?",
            (now(), entry_id),
        )


async def site_entries(site: str | None = None) -> list[dict]:
    if site:
        return await _all("SELECT * FROM gw_entries WHERE site = ? ORDER BY id", (site,))
    return await _all("SELECT * FROM gw_entries ORDER BY site, id")


async def linked_entries(site: str) -> list[dict]:
    return await _all(
        "SELECT * FROM gw_entries WHERE site = ? AND tg_user_id IS NOT NULL", (site,)
    )


async def site_stats() -> list[dict]:
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
    return await _all(
        """SELECT site,
                  COUNT(*)                                        AS entries,
                  SUM(CASE WHEN tg_user_id IS NOT NULL THEN 1 ELSE 0 END) AS linked,
                  SUM(tg_subscribed)                              AS subscribed,
                  SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS last24h
           FROM gw_entries GROUP BY site""",
        (since,),
    )


async def origin_stats(site: str) -> list[dict]:
    return await _all(
        """SELECT COALESCE(origin, '—') AS origin, COUNT(*) AS entries,
                  SUM(tg_subscribed) AS subscribed
           FROM gw_entries WHERE site = ? GROUP BY origin ORDER BY entries DESC""",
        (site,),
    )


# ---------------------------------------------------------------- победители
async def winner_entry_ids(site: str) -> set[int]:
    rows = await _all("SELECT entry_id FROM gw_winners WHERE site = ?", (site,))
    return {r["entry_id"] for r in rows}


async def save_winner(site: str, entry_id: int, tickets: int, pool: int, admin_id: int) -> None:
    await _exec(
        """INSERT INTO gw_winners (site, entry_id, tickets, pool, drawn_at, admin_id)
           VALUES (?,?,?,?,?,?)""",
        (site, entry_id, tickets, pool, now(), admin_id),
    )


async def winners(site: str | None = None) -> list[dict]:
    sql = """SELECT w.*, e.email, e.tg_user_id, e.tg_username, e.tg_first_name
             FROM gw_winners w JOIN gw_entries e ON e.id = w.entry_id"""
    if site:
        return await _all(sql + " WHERE w.site = ? ORDER BY w.id", (site,))
    return await _all(sql + " ORDER BY w.site, w.id")
