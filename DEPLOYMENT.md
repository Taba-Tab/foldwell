# Publishing the demo

**Nothing has been published.** No account was created and nothing was paid. This file prepares the step. The files `render.yaml` and
`.github/workflows/tests.yml` were written from the documentation and have never run there. Prices were read on 25 December 2026 and can change.

## What the server needs

- One Python process for website, API and background jobs, and one PostgreSQL database, version 17. Other versions were not tried.
- Memory: the running application used 122 to 142 MB on this computer. **512 MB are enough.** All 3D runs in the browser of the visitor, so no graphics card is needed.
- Disk: see "How much room the demo needs" below.
- HTTPS. All three options below include it or make it easy.
- One process only. Rate limits and jobs are in the database and would work with more, but the size of this demo does not need it.

## Three options

| | Render | Railway | Hetzner Cloud |
| --- | --- | --- | --- |
| Web server | 512 MB for $7 a month | about $10 per GB of memory and $20 per CPU core a month, by use | CX23 with 4 GB, €5.99 a month without tax |
| PostgreSQL | 256 MB for $6 a month, storage $0.30 per GB | billed like any other service | on the same server |
| Disk for photos and contracts | $0.25 per GB a month | about $0.15 per GB a month | 40 GB included |
| Fixed fee | none | $5 a month, which includes $5 of use | none |
| Together | **about $14 a month** | roughly $5 to $12 a month, depends on visitors | about €6 a month, with backups about €7 |
| Traffic | 5 GB included, then $0.15 per GB | $0.05 per GB | 20 TB included |
| Backups | Database: any moment of the last 3 days | your job | whole server for an extra fee |
| Work for you | little: connect the repository and click | little | much: updates, HTTPS, backups and safety are your job |
| Several database roles | Not described in the documentation. An answer of their staff in the forum says that the standard user has many rights without being a superuser, and recommends own roles with fewer rights. **Check it as described in step 4.** | Not described in the documentation | certainly, because the server is yours |
| Good to know | A service with a disk stops for some seconds during an update. The free plans sleep, so the first visitor would wait. | The monthly cost is not fixed. | On 25 December 2026 this size was marked as "currently unavailable". The next one, CPX22, costs €16.99. |

A first visit to the home page loads about 0.36 MB, so 5 GB are roughly 14,000 first visits.

**Recommendation: Render with the paid plans.** The price is fixed and small, the server is always awake, and clients open your link without waiting. If
its database user may not create roles, take the Hetzner server.

Sources: [Render prices](https://render.com/pricing), [Render backups](https://render.com/docs/postgresql-backups), [Render disks](https://render.com/docs/disks),
[Render forum about database rights](https://community.render.com/t/permissions-setting-in-postgresql-database/6892), [Railway prices](https://railway.com/pricing),
[Hetzner prices](https://www.hetzner.com/cloud/).

## Steps on Render

1. Put the project folder into a private GitHub repository. `.env`, `.postgres` and the planning files are ignored by Git and stay on your computer.
2. In `render.yaml`, replace `https://foldwell.onrender.com` with your address, in two places. Commit and push.
3. On Render choose **New**, **Blueprint**, and select the repository. Render reads `render.yaml` and shows the cost before you confirm.
4. Watch the log of the first start. It must say "Role foldwell_app is ready" three times, then "The demo company … is ready". If it says "permission denied to create role", the database user of the host has too few rights. Then ask their support, or use the Hetzner server. Do not weaken the design by using one role for everything.
5. Open `/api/health`. `{"ok":true,"worker":true}` means that application, database and background jobs run.
6. Walk through the tour once, then press "Run all eight" on the proof page.
7. Send the link to yourself in a private chat to see the preview picture.

This start was tried on this computer with an empty database, only `DATABASE_OWNER_URL` and an owner who is no superuser. It was not tried on Render.

At every start, `python -m scripts.release` creates missing roles, updates the tables and builds the demo company if there is none. The first start takes about
one minute longer because of this.

## Steps on your own server (Hetzner)

Install PostgreSQL 17, Python 3.14, Node.js 26 and a web server for HTTPS such as Caddy, which sends requests on to port 8055. Then create the owner role and
the database, once, as the user `postgres`:

```sql
CREATE ROLE foldwell_owner LOGIN CREATEROLE PASSWORD 'a long random password';
CREATE DATABASE foldwell OWNER foldwell_owner;
```

Write `.env` as described below, build the website with `npm ci` and `npm run build` in `frontend/`, and let a system service run
`python -m scripts.release && python -m uvicorn app.main:app --host 127.0.0.1 --port 8055 --no-access-log` in `backend/`. The [runbook](docs/runbook.md) has the commands for backups.

## Settings for a public server

| Setting | Value |
| --- | --- |
| `DATABASE_OWNER_URL` | Address of the database, as the host shows it. The addresses of the three narrower roles are made from it, with passwords made from `SECRET_KEY`. They can also be written one by one. |
| `SECRET_KEY` | A long random value. After a change, run `python -m scripts.release` again. A restart on Render does this. |
| `SITE_URL` | `https://your-address`, for links in emails, the sitemap and the preview picture |
| `ALLOWED_ORIGINS` | `["https://your-address"]`, otherwise every saving is refused |
| `COOKIE_SECURE` | `true` |
| `TRUST_PROXY` | `true` behind the proxy of a host, so that limits count per visitor. The application believes the last address in `X-Forwarded-For`. Check once with two devices that they do not share one limit. |
| `FILES_FOLDER` | A folder on a disk that stays, `/var/data/files` in `render.yaml` |
| `POOL_SIZE` | `10` with the smallest database of Render |
| `LIST_IN_SEARCH` | `false` keeps the invented company out of search engines. Leave it so, unless you want to be found with it. |
| `DEMO_MODE` | `true` for the portfolio, `false` for a real company |

`.env.example` names all settings.

## The demo and its visitors

- **Copies.** Nobody shares anything: the first saving action copies the whole company inside of the database, in about half a second. A copy lives 24 hours. A job looks every minute for old copies and deletes them together with their files, with a database role that can delete nothing else.
- **At most 100 copies** at the same time, and 3 for each visitor. After that the demo says in a friendly way that it is full. `DEMO_COPIES_TOTAL`, `DEMO_COPIES_PER_VISITOR` and `DEMO_COPY_HOURS` change this.
- **A new company every night.** Its story always ends today, so the trucks always drive tomorrow. Visitors keep the old one until the new one is complete.
- **Limits per visitor and hour:** 240 drawings, 60 saved plans, 30 bookings, 20 messages, 60 photos, 30 questions, 20 sign-ins, 8 sign-in links, 24 proof runs. All proof runs together: 240. At most two attacks run at the same time.
- **No email leaves the demo.** Every letter is shown inside of it.
- **Photos** of visitors are limited in size, decoded, written again without their place of origin, and deleted with the copy.
- **No live keys.** The application refuses to start with a live key of Stripe.
- **Copies of the page in other languages, native apps, real money, text messages, maps and accounting** are not part of this project.

## How much room the demo needs

Measured on 25 December 2026 on this computer with the demo company and 88 private copies, more than a public demo is likely to have at once:
the database had 522 MB, the files 156 MB. One copy is therefore about 6 MB. With all 100 copies in use, plan 1 GB for the database and 1 GB for files.
`render.yaml` asks for a disk of 1 GB. It can be made larger later, but never smaller.

## Add Stripe test payments later

The demo is complete without this. No real money can move with test keys.

1. Create an account at <https://dashboard.stripe.com> and stay in the test mode.
2. **Developers, API keys:** copy the secret key that starts with `sk_test_`.
3. **Developers, Webhooks:** add the address `https://your-address/api/payments/messages/stripe` with these events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`, `refund.created`, `refund.updated`, `refund.failed`. Copy its secret that starts with `whsec_`.
4. Set `PAYMENT_PROVIDER=stripe`, `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`, and start again.
5. Book an event and pay with the card number 4242 4242 4242 4242, any later date and any three digits. The order must say "Booked" within some seconds. This is the first time that the adapter talks to Stripe, so look at the page **System** too.

## Add Claude for the inbox and the guide later

1. Create an account at <https://platform.claude.com> and buy the smallest amount, 5 dollars. There is no free use. **Set a monthly limit there too**, below the amount that you are willing to lose.
2. Create a key only for this demo.
3. Set `AI_PROVIDER=claude`, `ANTHROPIC_API_KEY` and `AI_MONTHLY_LIMIT_USD`, for example `5`, and start again. The application counts the cost of every call and takes the worst case out of the limit before it calls.
4. The default model `claude-opus-5-6` costs 4 dollars for a million tokens in and 20 dollars for a million tokens out. `AI_MODEL=claude-haiku-5-5` is much cheaper. Neither was measured with the messages of this project, because there was no key.
5. The owner sees use and cost on the page **Assistant**. To switch it off, set `AI_PROVIDER=rules` and start again.
6. Claude Opus 5.6 is only available when Anthropic may keep requests for 30 days. Say so in the privacy page of a real company, or choose another model.

## Add real emails later, for a real company

Set `EMAIL_PROVIDER=smtp`, `EMAIL_FROM` and the four `SMTP_` settings of your mail company. A public demo never sends, whatever these settings say.

## Prepared for search and sharing

Titles and descriptions of all pages, structured data, preview picture (1200 × 630), icons, web manifest, `sitemap.xml` and `robots.txt`. Portal, office, crew view and API are
excluded from search engines.
