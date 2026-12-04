"""
Тексты розыгрыша Snow Ticket: LT / EN / HR.

По ТЗ: без формулировки «+1», только «дополнительный билет».
Тексты «спросить email», «вопрос о рассылке» и «оставайся в канале» взяты из ТЗ.
LT и HR перед запуском вычитывает носитель (HR — Djordje).
"""

T: dict[str, dict[str, str]] = {
    "en": {
        "intro": (
            "❄️ <b>Snow Ticket — holiday prize draw</b>\n\n"
            "Win a voucher for gifts and entertainment! To take part, open the holiday "
            "prize draw on one of our websites and leave your email or press the Telegram button.\n\n"
            "Entries are open until 31 December, the draw is on 4 January."
        ),
        "join_email": (
            "🎁 <b>{site} holiday prize draw</b>\n\n"
            "Your email is registered, so you already have a ticket.\n\n"
            "Join our Telegram channel to get an extra ticket, then press «I've joined»."
        ),
        "join_tg": (
            "🎁 <b>Welcome to the {site} holiday prize draw!</b>\n\n"
            "Join our Telegram channel to get a ticket, then press «I've joined»."
        ),
        "no_channel": "🎁 <b>{site} holiday prize draw</b>",
        "ask_email": "Where should we send the voucher if you win? Enter your email.",
        "email_bad": "That doesn't look like an email. Please check it and send it again.",
        "email_taken": (
            "This email is already in the draw with another Telegram account. "
            "If that's a mistake, just write here and we'll help."
        ),
        "email_saved": "✅ Email saved, that's a ticket.",
        "ask_newsletter": "Do you want to receive newsletters and offers by email?",
        "btn_yes": "Yes",
        "btn_no": "No",
        "newsletter_yes": "Thanks! You're subscribed to our newsletter.",
        "newsletter_no": "OK, no newsletters. Your tickets stay the same.",
        "status": (
            "🎟 <b>{site} holiday prize draw</b>\n\n"
            "Your tickets: <b>{total}</b>\n"
            "• Email: {email_line}\n"
            "• Telegram channel: {tg_line}\n\n"
            "The draw is on 4 January. Winners are announced by email and in our Telegram channel."
        ),
        "email_yes": "✅",
        "email_no": "❌ not added yet. The voucher is sent by email, so without an email you can't win.",
        "tg_yes": "✅",
        "tg_no": "❌ join it to get an extra ticket",
        "stay": "Stay in the channel until the draw, otherwise the extra ticket will not count.",
        "btn_join": "📢 Join {title}",
        "btn_check": "✅ I've joined",
        "btn_status": "🎟 My tickets",
        "btn_add_email": "✉️ Add my email",
        "not_subscribed": "❌ We can't see you in the channel yet. Join it and press the button again.",
        "got_ticket": "🎉 Ticket added!",
        "bad_link": "This link doesn't work. Please open the prize draw on the website again.",
        "link_taken": (
            "This link is already connected to another Telegram account. "
            "If that's a mistake, just write here and we'll help."
        ),
        "already_in": (
            "You're already in this draw with another email. "
            "One Telegram account takes part once per draw."
        ),
        "closed": (
            "Entries closed on 31 December, so no new tickets can be earned. "
            "The draw is on 4 January. Thanks for taking part!"
        ),
        "reminder_email": (
            "⏰ One step left in the {site} holiday prize draw: add your email. "
            "The voucher is sent by email, so without it you can't win.\n\n"
            "Where should we send the voucher if you win? Enter your email."
        ),
        "reminder_final": (
            "❄️ The {site} holiday prize draw is on 4 January.\n\n"
            "Stay in the channel until the draw, otherwise the extra ticket will not count."
        ),
    },
    "lt": {
        "intro": (
            "❄️ <b>Snow Ticket — šventinis prizų traukimas</b>\n\n"
            "Laimėk čekį dovanoms ir pramogoms! Norėdamas dalyvauti, atidaryk šventinį "
            "prizų traukimą vienoje iš mūsų svetainių ir palik el. paštą arba spausk Telegram mygtuką.\n\n"
            "Dalyvauti galima iki gruodžio 31 d., traukimas — sausio 4 d."
        ),
        "join_email": (
            "🎁 <b>{site} šventinis prizų traukimas</b>\n\n"
            "Tavo el. paštas užregistruotas, todėl jau turi bilietą.\n\n"
            "Prisijunk prie mūsų Telegram kanalo ir gauk papildomą bilietą, tada spausk «Prisijungiau»."
        ),
        "join_tg": (
            "🎁 <b>Sveikas, tai {site} šventinis prizų traukimas!</b>\n\n"
            "Prisijunk prie mūsų Telegram kanalo ir gauk bilietą, tada spausk «Prisijungiau»."
        ),
        "no_channel": "🎁 <b>{site} šventinis prizų traukimas</b>",
        "ask_email": "Kur siųsti čekį, jei laimėsi? Įrašyk savo el. paštą.",
        "email_bad": "Tai nepanašu į el. pašto adresą. Patikrink ir atsiųsk dar kartą.",
        "email_taken": (
            "Šis el. paštas jau dalyvauja traukime su kita Telegram paskyra. "
            "Jei tai klaida, parašyk čia ir mes padėsime."
        ),
        "email_saved": "✅ El. paštas išsaugotas — tai bilietas.",
        "ask_newsletter": "Ar nori gauti naujienlaiškius ir pasiūlymus el. paštu?",
        "btn_yes": "Taip",
        "btn_no": "Ne",
        "newsletter_yes": "Ačiū! Užsiprenumeravai mūsų naujienlaiškį.",
        "newsletter_no": "Gerai, naujienlaiškių nesiųsime. Tavo bilietai nesikeičia.",
        "status": (
            "🎟 <b>{site} šventinis prizų traukimas</b>\n\n"
            "Tavo bilietai: <b>{total}</b>\n"
            "• El. paštas: {email_line}\n"
            "• Telegram kanalas: {tg_line}\n\n"
            "Traukimas — sausio 4 d. Laimėtojus skelbsime el. paštu ir mūsų Telegram kanale."
        ),
        "email_yes": "✅",
        "email_no": "❌ dar neįrašytas. Čekį siunčiame el. paštu, todėl be jo laimėti negalima.",
        "tg_yes": "✅",
        "tg_no": "❌ prisijunk ir gauk papildomą bilietą",
        "stay": "Lik kanale iki traukimo, kitaip papildomas bilietas nebus skaičiuojamas.",
        "btn_join": "📢 Prisijungti prie {title}",
        "btn_check": "✅ Prisijungiau",
        "btn_status": "🎟 Mano bilietai",
        "btn_add_email": "✉️ Įrašyti el. paštą",
        "not_subscribed": "❌ Kol kas nematome tavęs kanale. Prisijunk ir spausk mygtuką dar kartą.",
        "got_ticket": "🎉 Bilietas pridėtas!",
        "bad_link": "Ši nuoroda neveikia. Atidaryk prizų traukimą svetainėje dar kartą.",
        "link_taken": (
            "Ši nuoroda jau susieta su kita Telegram paskyra. "
            "Jei tai klaida, parašyk čia ir mes padėsime."
        ),
        "already_in": (
            "Tu jau dalyvauji šiame traukime su kitu el. paštu. "
            "Viena Telegram paskyra dalyvauja traukime vieną kartą."
        ),
        "closed": (
            "Dalyvių registracija baigėsi gruodžio 31 d., naujų bilietų gauti nebegalima. "
            "Traukimas — sausio 4 d. Ačiū, kad dalyvavai!"
        ),
        "reminder_email": (
            "⏰ {site} šventiniame prizų traukime liko vienas žingsnis: įrašyk el. paštą. "
            "Čekį siunčiame el. paštu, todėl be jo laimėti negalima.\n\n"
            "Kur siųsti čekį, jei laimėsi? Įrašyk savo el. paštą."
        ),
        "reminder_final": (
            "❄️ {site} šventinis prizų traukimas — sausio 4 d.\n\n"
            "Lik kanale iki traukimo, kitaip papildomas bilietas nebus skaičiuojamas."
        ),
    },
    "hr": {
        "intro": (
            "❄️ <b>Snow Ticket — blagdanska nagradna igra</b>\n\n"
            "Osvoji bon za poklone i zabavu! Za sudjelovanje otvori blagdansku nagradnu igru "
            "na jednoj od naših stranica i ostavi e-mail ili pritisni Telegram gumb.\n\n"
            "Prijave su otvorene do 31. prosinca, izvlačenje je 4. siječnja."
        ),
        "join_email": (
            "🎁 <b>{site} blagdanska nagradna igra</b>\n\n"
            "Tvoj e-mail je registriran, pa već imaš listić.\n\n"
            "Pridruži se našem Telegram kanalu za dodatni listić, zatim pritisni «Pridružio/la sam se»."
        ),
        "join_tg": (
            "🎁 <b>Dobrodošao/la u {site} blagdansku nagradnu igru!</b>\n\n"
            "Pridruži se našem Telegram kanalu za listić, zatim pritisni «Pridružio/la sam se»."
        ),
        "no_channel": "🎁 <b>{site} blagdanska nagradna igra</b>",
        "ask_email": "Kamo da pošaljemo bon ako pobijediš? Upiši svoj e-mail.",
        "email_bad": "To ne izgleda kao e-mail adresa. Provjeri je i pošalji ponovno.",
        "email_taken": (
            "Ovaj e-mail već sudjeluje u igri s drugim Telegram računom. "
            "Ako je to greška, napiši nam ovdje i pomoći ćemo."
        ),
        "email_saved": "✅ E-mail je spremljen, to je listić.",
        "ask_newsletter": "Želiš li primati newslettere i ponude e-poštom?",
        "btn_yes": "Da",
        "btn_no": "Ne",
        "newsletter_yes": "Hvala! Prijavljen/a si na naš newsletter.",
        "newsletter_no": "U redu, bez newslettera. Tvoji listići ostaju isti.",
        "status": (
            "🎟 <b>{site} blagdanska nagradna igra</b>\n\n"
            "Tvoji listići: <b>{total}</b>\n"
            "• E-mail: {email_line}\n"
            "• Telegram kanal: {tg_line}\n\n"
            "Izvlačenje je 4. siječnja. Dobitnike objavljujemo e-mailom i u našem Telegram kanalu."
        ),
        "email_yes": "✅",
        "email_no": "❌ još nije upisan. Bon šaljemo e-mailom, pa bez njega ne možeš pobijediti.",
        "tg_yes": "✅",
        "tg_no": "❌ pridruži se za dodatni listić",
        "stay": "Ostani na kanalu do izvlačenja, inače se dodatni listić neće računati.",
        "btn_join": "📢 Pridruži se: {title}",
        "btn_check": "✅ Pridružio/la sam se",
        "btn_status": "🎟 Moji listići",
        "btn_add_email": "✉️ Upiši e-mail",
        "not_subscribed": "❌ Još te ne vidimo u kanalu. Pridruži se i ponovno pritisni gumb.",
        "got_ticket": "🎉 Listić je dodan!",
        "bad_link": "Ova poveznica ne radi. Ponovno otvori nagradnu igru na stranici.",
        "link_taken": (
            "Ova poveznica je već povezana s drugim Telegram računom. "
            "Ako je to greška, napiši nam ovdje i pomoći ćemo."
        ),
        "already_in": (
            "Već sudjeluješ u ovoj igri s drugim e-mailom. "
            "Jedan Telegram račun sudjeluje u igri jednom."
        ),
        "closed": (
            "Prijave su zatvorene 31. prosinca, novi listići se više ne mogu dobiti. "
            "Izvlačenje je 4. siječnja. Hvala na sudjelovanju!"
        ),
        "reminder_email": (
            "⏰ U {site} blagdanskoj nagradnoj igri ostao ti je još jedan korak: upiši e-mail. "
            "Bon šaljemo e-mailom, pa bez njega ne možeš pobijediti.\n\n"
            "Kamo da pošaljemo bon ako pobijediš? Upiši svoj e-mail."
        ),
        "reminder_final": (
            "❄️ {site} blagdanska nagradna igra izvlači se 4. siječnja.\n\n"
            "Ostani na kanalu do izvlačenja, inače se dodatni listić neće računati."
        ),
    },
}


def gt(lang: str | None, key: str, **kw) -> str:
    block = T.get((lang or "en").lower(), T["en"])
    text = block.get(key) or T["en"][key]
    return text.format(**kw) if kw else text
