# Snow Ticket holiday prize draw — API for the site popup

The popup has two paths. Both call the same endpoint and get back a personal Telegram bot link:

- **Email form:** the visitor leaves an email → 1 ticket → redirect to the bot, where joining the site's channel gives an extra ticket.
- **Telegram button:** no email → redirect to the bot, where the visitor joins the channel (1 ticket) and the bot asks for the email (a ticket too, and needed to win).

Base URL: `https://snow-ticket.up.railway.app`
Bot: `@snowticket_bot`

## 1. Create an entry

`POST /api/giveaway/entry` with `Content-Type: application/json`

| Field | Email form | Telegram button | Notes |
|---|---|---|---|
| `email` | visitor's email | `null` | Required on the form path |
| `marketing` | `true` / `false` | `false` | Newsletter checkbox. On the Telegram path the bot asks separately |
| `age_confirmed` | `true` | `true` | 18+ checkbox. Required: the request is rejected without it |
| `channel` | `"form"` | `"telegram"` | Which path the entry started on |
| `site` | e.g. `"casinoguru.lt"` | same | The site's domain. `"geek.hr/jackpot"` is fine too. Fallback only: we take the domain from `Origin` / `Referer` / `page` first, so a wrong or missing `site` no longer breaks the popup or mislabels the entry |
| `lang` | `"lt"`, `"en"` or `"hr"` | same | Popup language |
| `page` | page URL | same | For reporting |
| `website` | — | — | Optional honeypot: a hidden empty field. If a bot fills it in, we silently ignore the request |

Success, `200`:

```json
{ "ok": true, "bot_url": "https://t.me/snowticket_bot?start=gw_Ab3dE5fG7hJ9", "already": false }
```

- Redirect the visitor to `bot_url`.
- `already: true` means this email is already in this site's draw. The popup can show "already in". `bot_url` is still returned, so the visitor can claim the extra ticket in the bot.
- On the Telegram path `already` is always `false`. If the same Telegram account comes twice, the bot merges it on its side.

Errors (any non-200 → show a generic error):

| HTTP | `error` | Meaning |
|---|---|---|
| 400 | `invalid_email` | Missing or invalid email on the form path |
| 400 | `age_confirmation_required` | `age_confirmed` is not `true` |
| 400 | `unknown_site` | None of `Origin`, `Referer`, `page`, `site` is one of the domains below |
| 400 | `bad_channel` | `channel` is not `form` or `telegram` |
| 400 | `bad_request` | Body is not valid JSON |
| 403 | `closed` | After the deadline (31 Dec 2026, 23:59 Vilnius time) |
| 429 | `rate_limited` | Too many requests from one IP |

Example:

```js
const res = await fetch("https://snow-ticket.up.railway.app/api/giveaway/entry", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    email,                       // null for the Telegram button
    marketing: newsletterChecked,
    age_confirmed: true,
    channel: "form",             // or "telegram"
    site: location.hostname.replace(/^www\./, ""),
    lang: "lt",
    page: location.href,
  }),
});
const data = await res.json().catch(() => ({}));
if (res.ok && data.ok) window.location.href = data.bot_url;
else showGenericError();
```

## 2. Sites and draws

One draw per prize pool. All Croatian sites share one draw and one channel.

| Domain | Draw | Bot language |
|---|---|---|
| smartbettingguide.com | SmartBettingGuide | EN |
| lazybuguru.lt, penalty.lt | LazybuGuru (one pool) | LT |
| casinoguru.lt | CasinoGuru | LT |
| ltbet.com | LTbet (its own prize, joins the LazybuGuru channel) | LT |
| geek.hr (incl. /jackpot), hrk.hr, hrsport.hr, svijetkladjenja.hr, rizik.hr, slotovi.hr, casina.hr, dalmacijaportal.hr | Croatia (one pool) | HR |

## 3. Without JavaScript (plain HTML form)

The same endpoint accepts a regular form post. With `redirect=1` the server answers with a `303` redirect straight to the bot:

```html
<form method="post" action="https://snow-ticket.up.railway.app/api/giveaway/entry">
  <input type="email" name="email" required>
  <input type="hidden" name="site" value="casinoguru.lt">
  <input type="hidden" name="channel" value="form">
  <input type="hidden" name="lang" value="lt">
  <input type="hidden" name="redirect" value="1">
  <input type="text" name="website" style="display:none" tabindex="-1" autocomplete="off">
  <label><input type="checkbox" name="age_confirmed" value="1" required> 18+</label>
  <label><input type="checkbox" name="marketing" value="1"> Newsletter</label>
  <button type="submit">Join the draw</button>
</form>
```

## 4. Health check

`GET /api/giveaway/health` → `{"ok": true, "closed": false}`

## CORS

Cross-origin POST requests are allowed from every domain in the table (https, with and without `www`)
and from their subdomains over https (`m.geek.hr`, `staging.hrsport.hr`).
If the popup runs on a domain that is not in the table at all, tell us and we'll add it.
