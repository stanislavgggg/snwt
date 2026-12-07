"""
Новогодний розыгрыш Snow Ticket на SEO-сайтах: настройки.

Розыгрыши (по числу призовых фондов): casinoguru, lazybuguru, ltbet, sbg и все
хорватские сайты одним розыгрышем hr. У каждого свой язык и свой Telegram-канал
(ltbet делит канал с lazybuguru, см. ниже).
Всё, что может поменяться, вынесено в переменные окружения.
"""
import datetime as dt
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in ("1", "true", "yes")


def _when(name: str, default: str) -> dt.datetime | None:
    """ISO-дата из переменной. Без часового пояса считается UTC. Пусто = не задано."""
    raw = os.getenv(name, default).strip()
    if not raw:
        return None
    try:
        d = dt.datetime.fromisoformat(raw)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


@dataclass
class Site:
    code: str          # код розыгрыша: casinoguru / lazybuguru / sbg / hr
    name: str          # название в тексте бота
    lang: str          # язык бота: lt / en / hr
    chat: str          # канал для проверки подписки: @username или -100… (бот должен быть админом)
    channel_url: str   # ссылка для кнопки «Подписаться»
    channel_title: str
    site_url: str      # ссылка на сайт (для приветствия тех, кто открыл бота без ссылки)
    domains: list[str] = field(default_factory=list)

    @property
    def multi_domain(self) -> bool:
        return len(self.domains) > 1

    @property
    def chat_ref(self) -> int | str | None:
        c = (self.chat or "").strip()
        if not c:
            return None
        if c.lstrip("-").isdigit():
            return int(c)
        return c if c.startswith("@") else "@" + c

    @property
    def channel_ready(self) -> bool:
        return bool(self.chat_ref and self.channel_url)


def _site(code: str, name: str, lang: str, chat: str, url: str, title: str,
          site_url: str, domains: list[str], old_key: str | None = None) -> Site:
    key = code.upper()

    def env(suffix: str, default: str = "") -> str:
        # old_key — прежнее имя переменных (GW_GEEK_*), чтобы старые настройки не потерялись
        val = os.getenv(f"GW_{key}_{suffix}")
        if val is None and old_key:
            val = os.getenv(f"GW_{old_key}_{suffix}")
        return default if val is None else val

    extra = [d.strip().lower() for d in env("DOMAINS", "").split(",") if d.strip()]
    return Site(
        code=code,
        name=env("NAME", name),
        lang=env("LANG", lang),
        chat=env("CHAT", chat),
        channel_url=env("URL", url),
        channel_title=env("TITLE", title),
        site_url=env("SITE_URL", site_url),
        domains=domains + [d for d in extra if d not in domains],
    )


HR_DOMAINS = [
    "geek.hr", "hrk.hr", "hrsport.hr", "svijetkladjenja.hr",
    "rizik.hr", "slotovi.hr", "casina.hr", "dalmacijaportal.hr",
]

# Каналы — из таблицы сайтов в ТЗ. Хорватский канал приватный (ссылка-приглашение),
# поэтому его chat_id (-100…) нужно прописать в GW_HR_CHAT: по ссылке-приглашению
# бот проверить подписку не может.
SITES: dict[str, Site] = {
    "casinoguru": _site("casinoguru", "CasinoGuru.lt", "lt",
                        "@casinoguru_lt", "https://t.me/casinoguru_lt", "CasinoGuru",
                        "https://casinoguru.lt", ["casinoguru.lt"]),
    # penalty.lt — тот же розыгрыш, что и LazybuGuru: общий приз, аудитория Mailchimp и ссылка в канал.
    # Ссылка-приглашение общая для LazybuGuru, LTbet и penalty.lt; подписка проверяется по @lazybuguru.
    "lazybuguru": _site("lazybuguru", "LazybuGuru.lt", "lt",
                        "@lazybuguru", "https://t.me/+xNSa_oGvAdY4YmVk", "LazybuGuru",
                        "https://lazybuguru.lt", ["lazybuguru.lt", "penalty.lt"]),
    # У ltbet нет своего Telegram-канала — Карина попросила использовать канал LazybuGuru
    # (проверка подписки идёт по тому же @lazybuguru), но у ltbet свой приз, своя статистика
    # и своя аудитория в Mailchimp (MAILCHIMP_LIST_ID_LTBET, Карина прислала 899113).
    "ltbet": _site("ltbet", "LTbet.com", "lt",
                   "@lazybuguru", "https://t.me/+xNSa_oGvAdY4YmVk", "LazybuGuru",
                   "https://ltbet.com", ["ltbet.com"]),
    "sbg": _site("sbg", "SmartBettingGuide", "en",
                 "@footballbettingtipsters", "https://t.me/footballbettingtipsters",
                 "Football Betting Tipsters",
                 "https://smartbettingguide.com",
                 ["smartbettingguide.com", "smartbettinguide.com"]),
    "hr": _site("hr", "Hrvatska", "hr",
                "", "https://t.me/+2H4oQtqlfwwzYjg0", "Telegram",
                "https://geek.hr", HR_DOMAINS, old_key="GEEK"),
}

# Старые коды, которые тоже принимаются
SITE_ALIASES = {"geek": "hr"}

# Билеты: максимум 2 — за email и за подписку на канал
TICKETS_EMAIL = _int("GW_TICKETS_EMAIL", 1)
TICKETS_TELEGRAM = _int("GW_TICKETS_TELEGRAM", 1)

# Дедлайн: после него билеты не начисляются (31.12.2026 23:59 по Вильнюсу, UTC+2)
GW_CLOSES_AT = _when("GW_CLOSES_AT", "2026-12-31T23:59:59+02:00")

# Напоминания тем, кто пришёл через Telegram и не оставил email:
# через N часов после старта и ещё одно в заданный момент (30 декабря)
GW_EMAIL_REMINDER_HOURS = _int("GW_EMAIL_REMINDER_HOURS", 24)
GW_LAST_EMAIL_REMINDER_AT = _when("GW_LAST_EMAIL_REMINDER_AT", "2026-12-30T12:00:00+02:00")
# Напоминание всем участникам «оставайтесь в канале» перед розыгрышем.
# Пусто = только вручную командой /gw_remind_all
GW_FINAL_REMINDER_AT = _when("GW_FINAL_REMINDER_AT", "")

# Mailchimp: email уходит туда только при согласии на рассылку
# Общие ключ и аудитория. Для отдельного розыгрыша можно задать свои:
# MAILCHIMP_LIST_ID_CASINOGURU, MAILCHIMP_API_KEY_HR и т. д. (иначе берутся общие)
MAILCHIMP_API_KEY = os.getenv("MAILCHIMP_API_KEY", "").strip()
MAILCHIMP_LIST_ID = os.getenv("MAILCHIMP_LIST_ID", "").strip()


def mailchimp_for(site_code: str) -> tuple[str, str]:
    """(api_key, list_id) для розыгрыша; пустые строки — не настроено."""
    key = os.getenv(f"MAILCHIMP_API_KEY_{site_code.upper()}", "").strip() or MAILCHIMP_API_KEY
    lst = os.getenv(f"MAILCHIMP_LIST_ID_{site_code.upper()}", "").strip() or MAILCHIMP_LIST_ID
    return (key, lst) if key and lst and "-" in key else ("", "")
MAILCHIMP_STATUS = os.getenv("MAILCHIMP_STATUS", "subscribed").strip()  # subscribed / pending
MAILCHIMP_TAG = os.getenv("MAILCHIMP_TAG", "snow-ticket-2026").strip()
# Все участники с email уходят в Mailchimp обычными подписчиками, независимо от галочки
# про рассылку: иначе письма розыгрыша до них не доходят (Mailchimp шлёт маркетинговые
# письма только подписанным). Галочка остаётся в тегах newsletter-yes / newsletter-no —
# по ним можно исключать людей из промо, никого при этом не ограничивая в розыгрыше.
# MAILCHIMP_STATUS_NO_CONSENT="transactional" вернёт прежнее поведение для несогласившихся.
MAILCHIMP_STATUS_NO_CONSENT = os.getenv("MAILCHIMP_STATUS_NO_CONSENT", "").strip()
GW_MAILCHIMP_ALL = _bool("GW_MAILCHIMP_ALL", True)

# Откуда разрешены запросы к API (CORS). По умолчанию все домены всех розыгрышей.
_default_origins = ",".join(
    f"https://{www}{d}" for site in SITES.values() for d in site.domains for www in ("", "www.")
)
GW_ALLOWED_ORIGINS = {
    o.strip().rstrip("/").lower()
    for o in os.getenv("GW_ALLOWED_ORIGINS", _default_origins).split(",")
    if o.strip()
}


def origin_allowed(origin: str | None) -> bool:
    """Разрешён ли Origin. Кроме точного списка пускаем поддомены наших доменов
    (m.geek.hr, staging.hrsport.hr): иначе попап там молча падает."""
    o = (origin or "").strip().rstrip("/").lower()
    if not o:
        return False
    if "*" in GW_ALLOWED_ORIGINS or o in GW_ALLOWED_ORIGINS:
        return True
    return o.startswith("https://") and known_domain(o) is not None

# Защита от спама: не больше N запросов с одного IP за окно (секунды)
GW_RATE_LIMIT = _int("GW_RATE_LIMIT", 20)
GW_RATE_WINDOW = _int("GW_RATE_WINDOW", 600)

# Веб-сервер
PORT = _int("PORT", 8080)
PUBLIC_URL = os.getenv("PUBLIC_URL") or (
    f"https://{os.environ['RAILWAY_PUBLIC_DOMAIN']}"
    if os.getenv("RAILWAY_PUBLIC_DOMAIN") else f"http://localhost:{PORT}"
)

DEEP_LINK_PREFIX = "gw_"

# Бот только для розыгрыша (старый бонус-хаб скрыт). GW_ONLY=0 вернёт его.
GW_ONLY = _bool("GW_ONLY", True)


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def is_closed() -> bool:
    return bool(GW_CLOSES_AT and now() >= GW_CLOSES_AT)


def domain_of(value: str | None) -> str | None:
    """https://www.Rizik.hr/path → rizik.hr ; geek.hr/jackpot → geek.hr"""
    if not value:
        return None
    d = value.strip().lower().split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    d = d[4:] if d.startswith("www.") else d
    return d or None


_DOMAIN_TO_SITE = {d: s for s in SITES.values() for d in s.domains}


def known_domain(value: str | None) -> str | None:
    """Домен из значения, приведённый к домену из списка розыгрышей.
    Поддомен считается тем же сайтом: m.geek.hr → geek.hr, staging.hrsport.hr → hrsport.hr."""
    d = domain_of(value)
    if not d:
        return None
    if d in _DOMAIN_TO_SITE:
        return d
    parts = d.split(".")
    for i in range(1, len(parts) - 1):
        parent = ".".join(parts[i:])
        if parent in _DOMAIN_TO_SITE:
            return parent
    return None


def public_domain(site: "Site", d: str | None) -> str | None:
    """Поддомен сводим к основному домену розыгрыша: staging.ltbet.com → ltbet.com.
    Иначе участник увидит в боте «Staging.ltbet.com»."""
    if not d:
        return d
    for parent in site.domains:
        if parent != d and d.endswith("." + parent):
            return parent
    return d


def get_site(value: str | None) -> Site | None:
    """Принимает код розыгрыша (casinoguru, hr, geek) или домен (casinoguru.lt, geek.hr/jackpot)."""
    if not value:
        return None
    v = value.strip().lower()
    v = SITE_ALIASES.get(v, v)
    if v in SITES:
        return SITES[v]
    d = known_domain(v)
    return _DOMAIN_TO_SITE.get(d) if d else None


# Как домен пишется в боте, если у розыгрыша несколько доменов.
# Переопределяется переменной GW_DOMAIN_LABELS="hrk.hr=HRK.hr,geek.hr=Geek.hr"
DOMAIN_LABELS: dict[str, str] = {
    "geek.hr": "Geek.hr",
    "hrk.hr": "HRK.hr",
    "hrsport.hr": "HRsport.hr",
    "svijetkladjenja.hr": "SvijetKladjenja.hr",
    "rizik.hr": "Rizik.hr",
    "slotovi.hr": "Slotovi.hr",
    "casina.hr": "Casina.hr",
    "dalmacijaportal.hr": "DalmacijaPortal.hr",
    "lazybuguru.lt": "LazybuGuru.lt",
    "penalty.lt": "Penalty.lt",
    "casinoguru.lt": "CasinoGuru.lt",
    "ltbet.com": "LTbet.com",
    "smartbettingguide.com": "SmartBettingGuide.com",
}
for _pair in os.getenv("GW_DOMAIN_LABELS", "").split(","):
    if "=" in _pair:
        _d, _label = _pair.split("=", 1)
        DOMAIN_LABELS[_d.strip().lower()] = _label.strip()


def domain_label(domain: str | None) -> str | None:
    if not domain:
        return None
    return DOMAIN_LABELS.get(domain) or (domain[:1].upper() + domain[1:])
