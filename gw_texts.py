"""
Тексты розыгрыша для пользователя: LT / EN / HR.
LT и HR — машинный перевод, перед запуском нужна вычитка носителем.
"""

T: dict[str, dict[str, str]] = {
    "en": {
        "intro": (
            "❄️ <b>Snow Ticket — holiday prize draw</b>\n\n"
            "Win gift vouchers this winter! To take part, leave your email on one of "
            "our websites — you'll get a personal link to this bot and your first ticket.\n\n"
            "Then join our Telegram channel for an extra ticket. The draw takes place after New Year."
        ),
        "join": (
            "🎁 <b>{site} holiday prize draw</b>\n\n"
            "Your email is registered — that's <b>{email_t}</b> ticket already.\n\n"
            "Join our Telegram channel and get <b>+{tg_t}</b> more ticket, "
            "then press «I've joined»."
        ),
        "join_no_channel": (
            "🎁 <b>{site} holiday prize draw</b>\n\n"
            "Your email is registered — you're in the draw with <b>{email_t}</b> ticket. "
            "The Telegram part will be available soon."
        ),
        "status": (
            "🎟 <b>You're in the {site} holiday prize draw!</b>\n\n"
            "Your tickets: <b>{total}</b>\n"
            "• Email: ✅ {email_t}\n"
            "• Telegram channel: {tg_line}\n\n"
            "The draw takes place after New Year. Winners are announced by email "
            "and in our Telegram channel.\n\n"
            "Stay subscribed: before the draw we check subscriptions, and if you leave "
            "the channel, you lose the Telegram ticket."
        ),
        "tg_yes": "✅ {tg_t}",
        "tg_no": "❌ join the channel to get +{tg_t}",
        "btn_join": "📢 Join {title}",
        "btn_check": "✅ I've joined",
        "btn_status": "🎟 My tickets",
        "not_subscribed": "❌ We can't see you in the channel yet. Join it and press the button again.",
        "got_ticket": "🎉 +1 ticket!",
        "bad_link": (
            "This link doesn't work. Please leave your email on the website again "
            "and use the new link."
        ),
        "link_taken": (
            "This link is already connected to another Telegram account. "
            "If that's a mistake, just write here and we'll help."
        ),
        "already_in": (
            "You're already in this draw with another email. "
            "One Telegram account can take part once per site."
        ),
        "closed": "The prize draw is closed. Thanks for taking part!",
    },
    "lt": {
        "intro": (
            "❄️ <b>Snow Ticket — šventinis prizų traukimas</b>\n\n"
            "Laimėk dovanų čekių šią žiemą! Norėdamas dalyvauti, palik savo el. paštą "
            "vienoje iš mūsų svetainių — gausi asmeninę nuorodą į šį botą ir pirmąjį bilietą.\n\n"
            "Tada prisijunk prie mūsų Telegram kanalo ir gauk papildomą bilietą. Traukimas vyks po Naujųjų metų."
        ),
        "join": (
            "🎁 <b>{site} šventinis prizų traukimas</b>\n\n"
            "Tavo el. paštas užregistruotas — jau turi <b>{email_t}</b> bilietą.\n\n"
            "Prisijunk prie mūsų Telegram kanalo ir gauk dar <b>+{tg_t}</b> bilietą, "
            "tada spausk «Prisijungiau»."
        ),
        "join_no_channel": (
            "🎁 <b>{site} šventinis prizų traukimas</b>\n\n"
            "Tavo el. paštas užregistruotas — dalyvauji traukime su <b>{email_t}</b> bilietu. "
            "Telegram dalis netrukus bus prieinama."
        ),
        "status": (
            "🎟 <b>Dalyvauji {site} šventiniame prizų traukime!</b>\n\n"
            "Tavo bilietai: <b>{total}</b>\n"
            "• El. paštas: ✅ {email_t}\n"
            "• Telegram kanalas: {tg_line}\n\n"
            "Traukimas vyks po Naujųjų metų. Laimėtojus skelbsime el. paštu "
            "ir mūsų Telegram kanale.\n\n"
            "Likite prenumeratoriumi: prieš traukimą tikriname prenumeratas, ir jei "
            "išeisi iš kanalo, prarasi Telegram bilietą."
        ),
        "tg_yes": "✅ {tg_t}",
        "tg_no": "❌ prisijunk prie kanalo ir gauk +{tg_t}",
        "btn_join": "📢 Prisijungti prie {title}",
        "btn_check": "✅ Prisijungiau",
        "btn_status": "🎟 Mano bilietai",
        "not_subscribed": "❌ Kol kas nematome tavęs kanale. Prisijunk ir spausk mygtuką dar kartą.",
        "got_ticket": "🎉 +1 bilietas!",
        "bad_link": (
            "Ši nuoroda neveikia. Palik savo el. paštą svetainėje dar kartą "
            "ir naudok naują nuorodą."
        ),
        "link_taken": (
            "Ši nuoroda jau susieta su kita Telegram paskyra. "
            "Jei tai klaida, parašyk čia ir mes padėsime."
        ),
        "already_in": (
            "Tu jau dalyvauji šiame traukime su kitu el. paštu. "
            "Viena Telegram paskyra gali dalyvauti vieną kartą kiekvienoje svetainėje."
        ),
        "closed": "Prizų traukimas baigtas. Ačiū, kad dalyvavai!",
    },
    "hr": {
        "intro": (
            "❄️ <b>Snow Ticket — blagdanska nagradna igra</b>\n\n"
            "Osvoji poklon bonove ove zime! Za sudjelovanje ostavi svoj e-mail na jednoj "
            "od naših stranica — dobit ćeš osobnu poveznicu na ovaj bot i prvi listić.\n\n"
            "Zatim se pridruži našem Telegram kanalu za dodatni listić. Izvlačenje je nakon Nove godine."
        ),
        "join": (
            "🎁 <b>{site} blagdanska nagradna igra</b>\n\n"
            "Tvoj e-mail je registriran — već imaš <b>{email_t}</b> listić.\n\n"
            "Pridruži se našem Telegram kanalu i dobij još <b>+{tg_t}</b> listić, "
            "zatim pritisni «Pridružio/la sam se»."
        ),
        "join_no_channel": (
            "🎁 <b>{site} blagdanska nagradna igra</b>\n\n"
            "Tvoj e-mail je registriran — sudjeluješ u izvlačenju s <b>{email_t}</b> listićem. "
            "Telegram dio bit će dostupan uskoro."
        ),
        "status": (
            "🎟 <b>Sudjeluješ u {site} blagdanskoj nagradnoj igri!</b>\n\n"
            "Tvoji listići: <b>{total}</b>\n"
            "• E-mail: ✅ {email_t}\n"
            "• Telegram kanal: {tg_line}\n\n"
            "Izvlačenje je nakon Nove godine. Dobitnike objavljujemo e-mailom "
            "i u našem Telegram kanalu.\n\n"
            "Ostani pretplaćen/a: prije izvlačenja provjeravamo pretplate, a ako "
            "napustiš kanal, gubiš Telegram listić."
        ),
        "tg_yes": "✅ {tg_t}",
        "tg_no": "❌ pridruži se kanalu za +{tg_t}",
        "btn_join": "📢 Pridruži se: {title}",
        "btn_check": "✅ Pridružio/la sam se",
        "btn_status": "🎟 Moji listići",
        "not_subscribed": "❌ Još te ne vidimo u kanalu. Pridruži se i ponovno pritisni gumb.",
        "got_ticket": "🎉 +1 listić!",
        "bad_link": (
            "Ova poveznica ne radi. Ostavi svoj e-mail na stranici ponovno "
            "i koristi novu poveznicu."
        ),
        "link_taken": (
            "Ova poveznica je već povezana s drugim Telegram računom. "
            "Ako je to greška, napiši nam ovdje i pomoći ćemo."
        ),
        "already_in": (
            "Već sudjeluješ u ovoj igri s drugim e-mailom. "
            "Jedan Telegram račun može sudjelovati jednom po stranici."
        ),
        "closed": "Nagradna igra je završena. Hvala na sudjelovanju!",
    },
}


def gt(lang: str | None, key: str, **kw) -> str:
    block = T.get((lang or "en").lower(), T["en"])
    text = block.get(key) or T["en"][key]
    return text.format(**kw) if kw else text
