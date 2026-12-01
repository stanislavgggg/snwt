"""
Новогодний розыгрыш на SEO-сайтах: настройки.

Один бот на все сайты. У каждого сайта свой язык, свой Telegram-канал
и свой розыгрыш. Всё, что может поменяться, вынесено в переменные окружения,
чтобы не трогать код.
"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in ("1", "true", "yes")


@dataclass
class Site:
    code: str          # код сайта в API и в deep-link: casinoguru / lazybuguru / sbg / geek
    name: str          # как сайт называется в тексте бота
    lang: str          # язык текстов бота: lt / en / hr
    chat_id: int       # канал, подписка на который даёт Telegram-билет (бот должен быть админом)
    channel_url: str   # публичная ссылка на канал для кнопки
    channel_title: str
    site_url: str      # ссылка на сам сайт (для приветствия тех, кто открыл бота без заявки)

    @property
    def channel_ready(self) -> bool:
        return bool(self.chat_id and self.channel_url)


def _site(code: str, name: str, lang: str, title: str, url: str) -> Site:
    key = code.upper()
    return Site(
        code=code,
        name=os.getenv(f"GW_{key}_NAME", name),
        lang=os.getenv(f"GW_{key}_LANG", lang),
        chat_id=_int(f"GW_{key}_CHAT", 0),
        channel_url=os.getenv(f"GW_{key}_URL", ""),
        channel_title=os.getenv(f"GW_{key}_TITLE", title),
        site_url=os.getenv(f"GW_{key}_SITE_URL", url),
    )


# Каналы по умолчанию не заданы (chat_id = 0): их нужно прописать
# переменными GW_<SITE>_CHAT / GW_<SITE>_URL / GW_<SITE>_TITLE.
# Пока канала нет, сайт всё равно принимает email (email-билет),
# а бот предупреждает админов, что канал не настроен.
SITES: dict[str, Site] = {
    "casinoguru": _site("casinoguru", "CasinoGuru.lt", "lt", "CasinoGuru", "https://casinoguru.lt"),
    "lazybuguru": _site("lazybuguru", "LazybuGuru.lt", "lt", "LazybuGuru", "https://lazybuguru.lt"),
    "sbg": _site("sbg", "SmartBettingGuide", "en", "Telegram channel", "https://smartbettingguide.com"),
    "geek": _site("geek", "GeeK.hr", "hr", "Balkan Jackpot", "https://geek.hr"),
}

# Билеты
TICKETS_EMAIL = _int("GW_TICKETS_EMAIL", 1)        # за оставленный email
TICKETS_TELEGRAM = _int("GW_TICKETS_TELEGRAM", 1)  # за подписку на канал сайта

# Приём заявок. Пусто = открыт. Формат ISO в UTC: 2027-01-01T00:00:00+00:00
GW_CLOSES_AT = os.getenv("GW_CLOSES_AT", "").strip()

# Требовать галочку согласия в форме
GW_REQUIRE_CONSENT = _bool("GW_REQUIRE_CONSENT", True)

# Откуда разрешены запросы к API (CORS). Через запятую. "*" = отовсюду.
_default_origins = ",".join(
    f"https://{www}{d}"
    for d in ("casinoguru.lt", "lazybuguru.lt", "smartbettingguide.com", "geek.hr")
    for www in ("", "www.")
)
GW_ALLOWED_ORIGINS = {
    o.strip().rstrip("/").lower()
    for o in os.getenv("GW_ALLOWED_ORIGINS", _default_origins).split(",")
    if o.strip()
}

# Защита от спама: не больше N заявок с одного IP за окно (секунды)
GW_RATE_LIMIT = _int("GW_RATE_LIMIT", 20)
GW_RATE_WINDOW = _int("GW_RATE_WINDOW", 600)

# Веб-сервер для API
PORT = _int("PORT", 8080)
# Публичный адрес сервиса (для /gw_links). Railway сам кладёт RAILWAY_PUBLIC_DOMAIN.
PUBLIC_URL = os.getenv("PUBLIC_URL") or (
    f"https://{os.environ['RAILWAY_PUBLIC_DOMAIN']}"
    if os.getenv("RAILWAY_PUBLIC_DOMAIN") else f"http://localhost:{PORT}"
)

DEEP_LINK_PREFIX = "gw_"

# Бот работает только как бот розыгрыша: обычный /start и любые сообщения
# от людей без заявки получают приглашение участвовать, а не старый бонус-хаб.
# GW_ONLY=0 вернёт старый сценарий гейта и бонус-хаба для тех, кто не в розыгрыше.
GW_ONLY = _bool("GW_ONLY", True)

# Картинка для сообщений розыгрыша: image/gw_<site>.jpg → image/gw.jpg (png/webp тоже)


def get_site(code: str | None) -> Site | None:
    if not code:
        return None
    return SITES.get(code.strip().lower())
