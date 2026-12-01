# Holiday prize draw — API for the site popup

The popup form on each site sends the visitor's email to our bot's backend.
The backend answers with a personal Telegram bot link, and the site redirects the visitor there.
In the bot the visitor joins the site's Telegram channel and gets an extra ticket.

Base URL: `https://snow-ticket.up.railway.app`.

## 1. Create an entry

`POST /api/giveaway/entry`

Request body, JSON (`Content-Type: application/json`):

| Field | Required | Description |
|---|---|---|
| `email` | yes | Visitor's email |
| `site` | yes | Site code, see below |
| `consent` | yes | `true` if the consent checkbox is ticked |
| `source` | no | Label for analytics, e.g. `popup`, `gift_icon` (letters, digits, `_ - .`, up to 64 chars) |
| `website` | no | Honeypot: hidden empty field. If a bot fills it in, we silently ignore the request |

Site codes (one code = one prize pool):

| Sites | `site` |
|---|---|
| CasinoGuru.lt | `casinoguru` |
| LazybuGuru.lt | `lazybuguru` |
| SmartBettingGuide.com | `sbg` |
| All Croatian sites: geek.hr (incl. geek.hr/jackpot), hrk.hr, hrsport.hr, svijetkladjenja.hr, rizik.hr, slotovi.hr, casina.hr, dalmacijaportal.hr | `hr` |

All Croatian sites share one prize pool, so they all send `site: "hr"`. We see which domain each entry came from automatically (from the browser's `Origin` header), so there's no need to send it. (`geek` is also accepted as an old alias for `hr`.)

Tickets, for the pop-up text: **1 ticket for the email, +1 ticket for joining our Telegram channel** (the second step happens in the bot).

Success, `200`:

```json
{
  "ok": true,
  "bot_url": "https://t.me/snowticket_bot?start=gw_Ab3dE5fG7hJ9",
  "already_registered": false,
  "tickets": 1,
  "email_tickets": 1
}
```

Redirect the visitor to `bot_url` (same tab or new tab).
If the same email is sent again for the same site, the answer is the same link with `"already_registered": true`. No duplicate is created.

Errors:

| HTTP | `error` | What to show |
|---|---|---|
| 400 | `invalid_email` | "Please enter a valid email" |
| 400 | `consent_required` | "Please tick the checkbox" |
| 400 | `unknown_site` | Wrong `site` code (integration error) |
| 400 | `bad_request` | Body is not valid JSON |
| 403 | `closed` | "The prize draw is closed" |
| 429 | `rate_limited` | "Too many attempts, try again later" |

Example:

```js
const res = await fetch("https://snow-ticket.up.railway.app/api/giveaway/entry", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email, site: "casinoguru", consent: true, source: "popup" }),
});
const data = await res.json();
if (data.ok) window.location.href = data.bot_url;
else showError(data.error);
```

### Telegram link in the pop-up

Please use the `bot_url` from the response as the Telegram link/button, not a direct link to the channel. The bot connects the email with the Telegram account, sends the person to the right channel and gives the extra ticket. With a direct channel link we can't tell who joined, so nobody would get the Telegram ticket.

## 2. Without JavaScript (plain HTML form)

The same endpoint accepts a regular form post. With `redirect=1` the server answers with a `303` redirect straight to the bot:

```html
<form method="post" action="https://snow-ticket.up.railway.app/api/giveaway/entry">
  <input type="email" name="email" required>
  <input type="hidden" name="site" value="casinoguru">
  <input type="hidden" name="redirect" value="1">
  <input type="text" name="website" style="display:none" tabindex="-1" autocomplete="off">
  <label><input type="checkbox" name="consent" value="1" required> I agree…</label>
  <button type="submit">Join the draw</button>
</form>
```

## 3. Health check

`GET /api/giveaway/health` → `{"ok": true, "closed": false}`

## CORS

Requests are allowed from all the sites above (with and without `www`, https only): casinoguru.lt, lazybuguru.lt, smartbettingguide.com, geek.hr, hrk.hr, hrsport.hr, svijetkladjenja.hr, rizik.hr, slotovi.hr, casina.hr, dalmacijaportal.hr.
If the popup runs on another domain (staging, a subdomain), tell us and we'll add it.
