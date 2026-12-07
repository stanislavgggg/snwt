"""Розыгрыш: хранилище участников, снимков билетов и победителей (та же SQLite, что у бота)."""
import datetime as dt
import secrets

import aiosqlite

from config import DB_PATH
from gw_config import TICKETS_EMAIL, TICKETS_TELEGRAM

# Одна запись = один участник одного розыгрыша.
# entry_path: form (пришёл с email из попапа) / telegram (кнопка Telegram в попапе, email позже в боте)
COLUMNS = """
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    site             TEXT NOT NULL,
    email            TEXT,
    token            TEXT NOT NULL UNIQUE,
    entry_path       TEXT DEFAULT 'form',
    origin           TEXT,
    page             TEXT,
    lang             TEXT,
    source           TEXT,
    ip               TEXT,
    created_at       TEXT,
    age_confirmed_at TEXT,
    consent          INTEGER DEFAULT 0,
    marketing        INTEGER DEFAULT 0,
    marketing_at     TEXT,
    marketing_source TEXT,
    mailchimp_at     TEXT,
    mailchimp_tg     INTEGER,
    mailchimp_error  TEXT,
    email_added_at   TEXT,
    tg_user_id       INTEGER,
    tg_username      TEXT,
    tg_first_name    TEXT,
    linked_at        TEXT,
    tg_subscribed    INTEGER DEFAULT 0,
    subscribed_at    TEXT,
    checked_at       TEXT,
    awaiting_email   INTEGER DEFAULT 0,
    email_asked_at   TEXT,
    reminder1_at     TEXT,
    reminder2_at     TEXT,
    final_reminder_at TEXT,
    UNIQUE (site, email)
"""

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS gw_entries ({COLUMNS});
CREATE INDEX IF NOT EXISTS idx_gw_site ON gw_entries(site);
CREATE INDEX IF NOT EXISTS idx_gw_tg   ON gw_entries(tg_user_id);

-- Снимок билетов на момент розыгрыша: по нему розыгрыш можно воспроизвести
CREATE TABLE IF NOT EXISTS gw_freezes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    site      TEXT,
    frozen_at TEXT,
    admin_id  INTEGER
);
CREATE TABLE IF NOT EXISTS gw_snapshot (
    freeze_id  INTEGER,
    entry_id   INTEGER,
    email      TEXT,
    tg_user_id INTEGER,
    in_channel INTEGER,
    tickets    INTEGER,
    PRIMARY KEY (freeze_id, entry_id)
);

CREATE TABLE IF NOT EXISTS gw_winners (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    site      TEXT,
    entry_id  INTEGER,
    tickets   INTEGER,
    pool      INTEGER,
    freeze_id INTEGER,
    seed      TEXT,
    drawn_at  TEXT,
    admin_id  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_gw_win_site ON gw_winners(site);

CREATE TABLE IF NOT EXISTS gw_meta (key TEXT PRIMARY KEY, value TEXT);
"""


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def tickets_of(entry: dict) -> int:
    """1 за email + 1 за подписку на канал. Без email и без канала — 0."""
    return (TICKETS_EMAIL if entry.get("email") else 0) + \
           (TICKETS_TELEGRAM if entry.get("tg_subscribed") else 0)


async def init() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await _migrate_entries(db)
        await db.executescript(SCHEMA)
        await _migrate_winners(db)
        await db.commit()


async def _migrate_entries(db) -> None:
    """Старая таблица: email был NOT NULL и не было новых колонок. Пересобираем с сохранением данных."""
    cur = await db.execute("PRAGMA table_info(gw_entries)")
    info = await cur.fetchall()
    if not info:
        return
    cols = {r[1]: r for r in info}
    email_notnull = cols.get("email") and cols["email"][3] == 1
    missing = {"entry_path", "age_confirmed_at", "marketing", "awaiting_email", "origin", "page"} - set(cols)
    if not email_notnull and not missing:
        for col, typ in (("mailchimp_tg", "INTEGER"), ("mailchimp_error", "TEXT")):
            if col not in cols:
                await db.execute(f"ALTER TABLE gw_entries ADD COLUMN {col} {typ}")
        return
    await db.execute("ALTER TABLE gw_entries RENAME TO gw_entries_old")
    await db.execute(f"CREATE TABLE gw_entries ({COLUMNS})")
    cur = await db.execute("PRAGMA table_info(gw_entries)")
    new_cols = {r[1] for r in await cur.fetchall()}
    common = [c for c in cols if c in new_cols]
    lst = ", ".join(common)
    await db.execute(f"INSERT INTO gw_entries ({lst}) SELECT {lst} FROM gw_entries_old")
    # у старых записей галочка consent и была подтверждением 18+
    await db.execute("UPDATE gw_entries SET age_confirmed_at = created_at "
                     "WHERE age_confirmed_at IS NULL AND consent = 1")
    await db.execute("UPDATE gw_entries SET email_added_at = created_at "
                     "WHERE email IS NOT NULL AND email_added_at IS NULL")
    await db.execute("DROP TABLE gw_entries_old")


async def _migrate_winners(db) -> None:
    cur = await db.execute("PRAGMA table_info(gw_winners)")
    cols = {r[1] for r in await cur.fetchall()}
    for col, typ in (("freeze_id", "INTEGER"), ("seed", "TEXT")):
        if col not in cols:
            await db.execute(f"ALTER TABLE gw_winners ADD COLUMN {col} {typ}")


async def _one(sql: str, args: tuple = ()) -> dict | None:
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


async def _exec(sql: str, args: tuple = ()) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(sql, args)
        await db.commit()


async def update(entry_id: int, **fields) -> None:
    if not fields:
        return
    # новый email — прежняя причина отказа Mailchimp больше не действует
    if "email" in fields and "mailchimp_error" not in fields:
        fields["mailchimp_error"] = None
    sets = ", ".join(f"{k} = ?" for k in fields)
    await _exec(f"UPDATE gw_entries SET {sets} WHERE id = ?", (*fields.values(), entry_id))


# ---------------------------------------------------------------- создание
def _token() -> str:
    return secrets.token_urlsafe(9)  # 12 символов [A-Za-z0-9_-], годится для deep-link


async def create_form_entry(site: str, email: str, *, marketing: bool, origin, page, lang,
                            source, ip) -> tuple[dict, bool]:
    """Путь email-формы. Возвращает (участник, создан_сейчас). Тот же email на том же розыгрыше = тот же участник."""
    existing = await get_by_email(site, email)
    if existing:
        if marketing and not existing.get("marketing"):
            await update(existing["id"], marketing=1, marketing_at=now(), marketing_source="form")
            existing = await get_entry(existing["id"])
        return existing, False
    token, ts = _token(), now()
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                """INSERT INTO gw_entries (site, email, token, entry_path, origin, page, lang, source,
                       ip, created_at, age_confirmed_at, consent, marketing, marketing_at,
                       marketing_source, email_added_at)
                   VALUES (?,?,?,'form',?,?,?,?,?,?,?,1,?,?,?,?)""",
                (site, email, token, origin, page, lang, source, ip, ts, ts,
                 int(marketing), ts if marketing else None, "form" if marketing else None, ts),
            )
            await db.commit()
        except aiosqlite.IntegrityError:
            pass  # параллельный запрос с тем же email успел первым
    entry = await get_by_email(site, email)
    return entry, entry["token"] == token


async def create_telegram_entry(site: str, *, origin, page, lang, source, ip) -> dict:
    """Путь кнопки Telegram: участник без email, email спросит бот."""
    token, ts = _token(), now()
    await _exec(
        """INSERT INTO gw_entries (site, email, token, entry_path, origin, page, lang, source, ip,
               created_at, age_confirmed_at, consent)
           VALUES (?,NULL,?,'telegram',?,?,?,?,?,?,?,1)""",
        (site, token, origin, page, lang, source, ip, ts, ts),
    )
    return await get_by_token(token)


# ---------------------------------------------------------------- чтение
async def get_by_email(site: str, email: str) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE site = ? AND email = ?", (site, email))


async def get_by_token(token: str) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE token = ?", (token,))


async def get_entry(entry_id: int) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE id = ?", (entry_id,))


async def entries_of_user(tg_user_id: int) -> list[dict]:
    return await _all("SELECT * FROM gw_entries WHERE tg_user_id = ? ORDER BY id", (tg_user_id,))


async def user_entry_for_site(tg_user_id: int, site: str) -> dict | None:
    return await _one("SELECT * FROM gw_entries WHERE tg_user_id = ? AND site = ?",
                      (tg_user_id, site))


async def awaiting_email_entry(tg_user_id: int) -> dict | None:
    return await _one(
        "SELECT * FROM gw_entries WHERE tg_user_id = ? AND awaiting_email = 1 AND email IS NULL "
        "ORDER BY id DESC LIMIT 1", (tg_user_id,))


async def site_entries(site: str | None = None) -> list[dict]:
    """Все участники (непривязанные клики по кнопке Telegram без email не считаются)."""
    real = "(email IS NOT NULL OR tg_user_id IS NOT NULL)"
    if site:
        return await _all(f"SELECT * FROM gw_entries WHERE site = ? AND {real} ORDER BY id", (site,))
    return await _all(f"SELECT * FROM gw_entries WHERE {real} ORDER BY site, id")


async def linked_entries(site: str | None = None) -> list[dict]:
    if site:
        return await _all("SELECT * FROM gw_entries WHERE site = ? AND tg_user_id IS NOT NULL", (site,))
    return await _all("SELECT * FROM gw_entries WHERE tg_user_id IS NOT NULL")


# ---------------------------------------------------------------- привязка и слияние
async def link_telegram(entry_id: int, tg_user_id: int, username, first_name) -> None:
    await _exec(
        """UPDATE gw_entries SET tg_user_id = ?, tg_username = ?, tg_first_name = ?, linked_at = ?
           WHERE id = ? AND tg_user_id IS NULL""",
        (tg_user_id, username, first_name, now(), entry_id),
    )


async def merge_tg_into(target_id: int, tg_entry: dict) -> None:
    """Переносит Telegram-данные участника без email (tg_entry) в участника с email и удаляет дубль."""
    target = await get_entry(target_id)
    fields = dict(
        tg_user_id=tg_entry["tg_user_id"], tg_username=tg_entry["tg_username"],
        tg_first_name=tg_entry["tg_first_name"], linked_at=tg_entry["linked_at"] or now(),
        tg_subscribed=tg_entry["tg_subscribed"] or target.get("tg_subscribed") or 0,
        subscribed_at=target.get("subscribed_at") or tg_entry["subscribed_at"],
        checked_at=tg_entry["checked_at"] or target.get("checked_at"),
        awaiting_email=0,
    )
    if tg_entry.get("marketing") and not target.get("marketing"):
        fields.update(marketing=1, marketing_at=tg_entry["marketing_at"],
                      marketing_source=tg_entry["marketing_source"])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM gw_entries WHERE id = ?", (tg_entry["id"],))
        sets = ", ".join(f"{k} = ?" for k in fields)
        await db.execute(f"UPDATE gw_entries SET {sets} WHERE id = ?", (*fields.values(), target_id))
        await db.commit()


async def delete_unlinked(entry_id: int) -> None:
    await _exec("DELETE FROM gw_entries WHERE id = ? AND tg_user_id IS NULL AND email IS NULL",
                (entry_id,))


async def set_subscribed(entry_id: int, subscribed: bool) -> None:
    if subscribed:
        await _exec(
            """UPDATE gw_entries SET tg_subscribed = 1, checked_at = ?,
                   subscribed_at = COALESCE(subscribed_at, ?) WHERE id = ?""",
            (now(), now(), entry_id),
        )
    else:
        await _exec("UPDATE gw_entries SET tg_subscribed = 0, checked_at = ? WHERE id = ?",
                    (now(), entry_id))


# ---------------------------------------------------------------- напоминания
async def need_first_reminder(before_iso: str) -> list[dict]:
    return await _all(
        """SELECT * FROM gw_entries WHERE tg_user_id IS NOT NULL AND email IS NULL
           AND email_asked_at IS NOT NULL AND email_asked_at <= ? AND reminder1_at IS NULL
           AND reminder2_at IS NULL""", (before_iso,))


async def need_last_reminder() -> list[dict]:
    return await _all(
        """SELECT * FROM gw_entries WHERE tg_user_id IS NOT NULL AND email IS NULL
           AND reminder2_at IS NULL""")


async def need_final_reminder() -> list[dict]:
    return await _all(
        "SELECT * FROM gw_entries WHERE tg_user_id IS NOT NULL AND final_reminder_at IS NULL")


async def meta_get(key: str) -> str | None:
    row = await _one("SELECT value FROM gw_meta WHERE key = ?", (key,))
    return row["value"] if row else None


async def meta_set(key: str, value: str) -> None:
    await _exec("INSERT OR REPLACE INTO gw_meta (key, value) VALUES (?, ?)", (key, value))


# ---------------------------------------------------------------- Mailchimp
async def need_mailchimp() -> list[dict]:
    """Ещё не ушли в Mailchimp или с тех пор поменялся статус подписки на канал.
    Согласие на рассылку здесь не фильтруем: теги розыгрыша нужны всем участникам
    (кого отправлять — решает gw_mailchimp.wanted)."""
    return await _all("SELECT * FROM gw_entries WHERE email IS NOT NULL "
                      "AND mailchimp_error IS NULL "
                      "AND (mailchimp_at IS NULL OR mailchimp_tg IS NULL "
                      "OR mailchimp_tg != COALESCE(tg_subscribed, 0))")


async def entries_with_page() -> list[dict]:
    """Для разовой починки домена у заявок, созданных до правки резолва."""
    return await _all("SELECT id, site, origin, page FROM gw_entries WHERE page IS NOT NULL")


async def mailchimp_reset() -> int:
    """Снимает отметку об отправке, чтобы все участники ушли в Mailchimp заново."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("UPDATE gw_entries SET mailchimp_at = NULL, mailchimp_tg = NULL "
                               "WHERE email IS NOT NULL AND mailchimp_error IS NULL")
        await db.commit()
        return cur.rowcount


async def mailchimp_rejected() -> list[dict]:
    """Адреса, которые Mailchimp отверг навсегда: повторять бесполезно."""
    return await _all("SELECT id, site, email, mailchimp_error FROM gw_entries "
                      "WHERE mailchimp_error IS NOT NULL ORDER BY id")


# ---------------------------------------------------------------- статистика
async def site_stats() -> list[dict]:
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
    return await _all(
        """SELECT site,
                  SUM(CASE WHEN email IS NOT NULL THEN 1 ELSE 0 END)            AS emails,
                  SUM(CASE WHEN email IS NULL AND tg_user_id IS NOT NULL THEN 1 ELSE 0 END) AS tg_only,
                  SUM(CASE WHEN tg_user_id IS NOT NULL THEN 1 ELSE 0 END)       AS linked,
                  SUM(tg_subscribed)                                            AS subscribed,
                  SUM(marketing)                                                AS newsletter,
                  SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END)              AS last24h
           FROM gw_entries WHERE email IS NOT NULL OR tg_user_id IS NOT NULL
           GROUP BY site""",
        (since,),
    )


async def origin_stats(site: str) -> list[dict]:
    return await _all(
        """SELECT COALESCE(origin, '—') AS origin, COUNT(*) AS entries, SUM(tg_subscribed) AS subscribed
           FROM gw_entries WHERE site = ? AND (email IS NOT NULL OR tg_user_id IS NOT NULL)
           GROUP BY origin ORDER BY entries DESC""",
        (site,),
    )


# ---------------------------------------------------------------- снимок и победители
async def save_freeze(site: str, admin_id: int, rows: list[tuple]) -> int:
    """rows: (entry_id, email, tg_user_id, in_channel, tickets)"""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("INSERT INTO gw_freezes (site, frozen_at, admin_id) VALUES (?,?,?)",
                               (site, now(), admin_id))
        fid = cur.lastrowid
        await db.executemany(
            "INSERT INTO gw_snapshot (freeze_id, entry_id, email, tg_user_id, in_channel, tickets) "
            "VALUES (?,?,?,?,?,?)", [(fid, *r) for r in rows])
        await db.commit()
    return fid


async def last_freeze(site: str) -> dict | None:
    return await _one("SELECT * FROM gw_freezes WHERE site = ? ORDER BY id DESC LIMIT 1", (site,))


async def snapshot(freeze_id: int) -> list[dict]:
    return await _all("SELECT * FROM gw_snapshot WHERE freeze_id = ? ORDER BY entry_id", (freeze_id,))


async def winner_entry_ids(site: str) -> set[int]:
    rows = await _all("SELECT entry_id FROM gw_winners WHERE site = ?", (site,))
    return {r["entry_id"] for r in rows}


async def save_winner(site, entry_id, tickets, pool, freeze_id, seed, admin_id) -> None:
    await _exec(
        """INSERT INTO gw_winners (site, entry_id, tickets, pool, freeze_id, seed, drawn_at, admin_id)
           VALUES (?,?,?,?,?,?,?,?)""",
        (site, entry_id, tickets, pool, freeze_id, seed, now(), admin_id),
    )


async def winners(site: str | None = None) -> list[dict]:
    sql = """SELECT w.*, e.email, e.origin, e.tg_user_id, e.tg_username, e.tg_first_name
             FROM gw_winners w JOIN gw_entries e ON e.id = w.entry_id"""
    if site:
        return await _all(sql + " WHERE w.site = ? ORDER BY w.id", (site,))
    return await _all(sql + " ORDER BY w.site, w.id")
