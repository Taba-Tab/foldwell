<h1 align="center">Foldwell</h1>

<p align="center"><strong>One drawing runs the whole company.</strong><br>
A complete online business for an event rental company: 3D planner, booking, payments, customer portal, office and an offline crew app.</p>

<p align="center">
<a href="https://github.com/Taba-Tab/foldwell/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/Taba-Tab/foldwell/actions/workflows/tests.yml/badge.svg"></a>
<img alt="Python 3.14" src="https://img.shields.io/badge/Python-3.14-1a35b8">
<img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-server-1a35b8">
<img alt="PostgreSQL 17" src="https://img.shields.io/badge/PostgreSQL-17-1a35b8">
<img alt="React 19" src="https://img.shields.io/badge/React-19-1a35b8">
<img alt="TypeScript, strict" src="https://img.shields.io/badge/TypeScript-strict-1a35b8">
<img alt="Three.js" src="https://img.shields.io/badge/Three.js-paper_model-1a35b8">
</p>

![An event is drawn on a blue sheet, unfolds into a paper model, grows from 80 to 120 guests with a new price, and turns to evening](docs/foldwell.webp)

A customer answers four questions, and the event is drawn to scale. Change 80 guests to 120, and the tent, the tables, the price and the free days follow.
The same drawing then reserves the stock, becomes part of the contract, loads the truck and tells the crew where every table stands.
**Nobody types a number twice.**

**[Watch the film, 52 seconds](https://github.com/Taba-Tab/foldwell/releases/latest/download/foldwell.mp4)** ·
[Try to break it](#try-to-break-it) · [Run it](#run-it) · [How it is built](docs/architecture.md)

> Foldwell is an invented company. This is a concept project by **TabaTab**, not client work. Payments are simulated, and no real money can move.

## Five people, one drawing

| | What they do |
| --- | --- |
| **Visitor** | Draws an event for 10 to 300 guests, moves the pieces, sees price and free days, signs and pays a deposit |
| **Customer** | Sees plan, contract, payments and one clear next step, asks for changes, answers a damage report |
| **Office** | Turns an email into a quote, changes orders, plans trucks, counts what came back, sends the final invoice |
| **Crew** | Loads, delivers, builds and picks up with a phone, **also without a signal** |
| **Owner** | Changes prices, texts, pictures and rules without a developer, sees reports, manages the team |

<table>
<tr>
<td width="50%"><img src="portfolio/02-planner.png" alt="The planner: a measured plan with two tents, twenty tables and a dance floor, beside its pieces and its price"><br><b>Planner.</b> A measured drawing. Every piece can be moved by mouse, touch or keyboard.</td>
<td width="50%"><img src="portfolio/03-evening.png" alt="The same planner in the evening: two glowing paper tents, light strings and a dance floor"><br><b>Paper model.</b> The same plan, folded from flat panels in code. No imported 3D model, no texture, no photo.</td>
</tr>
<tr>
<td><img src="portfolio/05-trucks.png" alt="The truck board of the office with one week, three trucks and a warning about a late pickup"><br><b>Trucks.</b> Volume, weight and hours come from the drawing. The board warns before a truck is late.</td>
<td><img src="portfolio/06-crew.png" alt="Three phone screens: load list, setup plan and a photo that waits on the phone"><br><b>Crew.</b> Reports wait on the phone and reach the office exactly once.</td>
</tr>
<tr>
<td><img src="portfolio/07-inbox.png" alt="The inbox: an email with marked words and a prepared quote"><br><b>Inbox.</b> Every value of the draft is proven by words in the email. A person decides.</td>
<td><img src="portfolio/08-proof.png" alt="The proof page: 20 customers book the last tent, one gets it and 19 see other options"><br><b>Proof.</b> Twenty people book the last tent at the same moment. One gets it.</td>
</tr>
</table>

## Try to break it

"Secure" and "reliable" are easy to write. So the application has a page, `/proof`, with eight buttons that attack the real code in a private copy of the company.

| The attack | What happens |
| --- | --- |
| 20 customers book the last tent at the same moment | One booking, 19 friendly refusals with other options |
| The same payment message arrives three times | Counted once |
| "Expired" and "paid" arrive in the wrong order | The same end as in the right order |
| The money comes too late, and the tent is gone | The money is recorded, a person is told, the customer hears the truth |
| A customer opens somebody else's order | Not found, and the database gives no row |
| The browser sends a price of $1 | The price of the server counts |
| A phone sends a whole delivery twice | One delivery, one signature |
| An email orders the assistant to give 90% off and a helicopter | No discount, no helicopter, nothing sent |

A test is only worth something when it fails at the right moment. So [five protections were taken out on purpose](docs/proof/broken-on-purpose.md), one after the other.
The tests noticed every one.

## Measured, not promised

| | |
| --- | --- |
| **1,000+ automated tests** | 915 for rules, database and server, 135 for browser code, 140 in Chrome, and the main paths again in Firefox and WebKit |
| **97 to 99 for speed** in Lighthouse, phone settings | 100 for accessibility, good practice and search |
| **54 ms** | to draw a complete event for 300 guests |
| **132 ms** | for price and free days, 95 of 100 answers, with 20 visitors working at once |
| **About half a second** | for a private copy of the whole company for every visitor |
| **142 MB** | of memory at most, for website, API and background jobs together |

All of it was measured on one laptop. The conditions, and what is slower, are in [speed and sizes](docs/performance.md).

## How it works

```mermaid
flowchart LR
  A([Four answers]) --> D[One drawing to scale]
  D --> P[Price]
  D --> S[Stock per day]
  D --> C[Signed contract]
  D --> T[Truck load]
  D --> W[Setup plan for the crew]
  P & S & C --> B[Deposit and booking]
  B --> T --> W --> R[Return count] --> I([Final invoice])
```

One FastAPI service holds website, API and background jobs. Public pages are finished HTML from the server. React loads only for planner, portal, office and
crew. PostgreSQL is the database and the job queue, so there is no Redis and no message broker to run.

| Decision | Reason | What it costs |
| --- | --- | --- |
| **The drawing is the order** | Two lists always drift apart | A new item needs its ground size and lines before it can be drawn |
| **One row per item and day**, locked before booking, with a check constraint behind the lock | The database itself refuses to sell too much | All code must lock in the same order |
| **A ledger that is only added to** | Money can be explained like a bank statement, and a second message has no effect | A mistake needs a correction with a reason |
| **Row level security** with separate database roles | A forgotten filter still shows nothing foreign | Every new table needs a decision, and a test asks for it |
| **A paper model made of code** | It fits the drawing exactly and weighs 130 KB | Every piece had to be cut by hand |

The [architecture](docs/architecture.md) follows one booking through all files, from the first answer to the final invoice.

## Read the code

1. [`planning/layout.py`](backend/app/domain/planning/layout.py) draws a complete event from four answers. Nothing can overlap, because of how it is built and not because of a check afterwards.
2. [`services/stock.py`](backend/app/services/stock.py) makes sure that two people never get the last tent.
3. [`services/payments.py`](backend/app/services/payments.py) turns payment messages into money that counts once, even when they come twice, late or in the wrong order.
4. [`crew/line.ts`](frontend/src/crew/line.ts) keeps the work of a crew without a signal, as pure functions.
5. [`paper/shaders.ts`](frontend/src/paper/shaders.ts) folds, lights and shades the paper.
6. [`test_permissions.py`](backend/tests/test_permissions.py) compares every route and every role with the real routes. A new route fails until somebody decides who may use it.

## Run it

Needed on Windows: Python 3.14, Node.js 26, the programs of PostgreSQL 17 (the project runs its own private server and touches no other), and Google Chrome for the browser tests.

```powershell
git clone https://github.com/Taba-Tab/foldwell.git
cd foldwell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Open <http://127.0.0.1:8055>. **No password and no key is needed.** The bar on top switches between the five roles, `/tour` follows one booking through all of them
in two minutes, and `/proof` holds the eight attacks. The first thing you change makes your own copy of the company, which is deleted after 24 hours.

Stop the application with Ctrl+C and the database with `.\scripts\db-stop.ps1`. `.\scripts\test.ps1` runs all checks. Everything else is in the
[developer guide](docs/development.md).

## What is real, and what is simulated

| Part | In this demo | For a real company |
| --- | --- | --- |
| Payments | A page of our own plays the payment company, with the same message signature as Stripe. The Stripe adapter is tested against the official package, but has never talked to Stripe. | Stripe test keys. Live keys are refused on purpose. |
| Reading messages | Simple rules. In twelve messages they had never seen, they invented one value, so a person reads every draft. The Claude adapter is tested with recorded answers only. | An Anthropic key and a monthly limit |
| Email | Every letter is shown inside the application | An SMTP account |
| Driving times | A small table, marked as an estimate | A map service |
| Contract | Plain words for the demo, no legal advice | A lawyer has to read it |

## Documents

[Architecture](docs/architecture.md) · [Developer guide](docs/development.md) · [Owner's guide](docs/owner-guide.md) · [Runbook](docs/runbook.md) · [Publishing](DEPLOYMENT.md) ·
[Speed and sizes](docs/performance.md) · [Planning rules and sources](docs/planning-rules.md) · [How the assistant was measured](docs/ai-evaluation.md) ·
[Visual reviews](docs/reviews/README.md) · [Look checks](docs/look-check/README.md) · [Credits](CREDITS.md)

## License

You are welcome to read this code and to run it on your own computer to evaluate it. All other rights are reserved, see [LICENSE](LICENSE).
Do you want something like this for your company? I am **TabaTab**, a web developer for Python, React and PostgreSQL.
