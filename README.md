# Foldwell

The complete online business of an event rental company: tents, tables, chairs, light and a dance floor. A visitor answers four questions and gets a
drawing of the event to scale. This one drawing sets the price, reserves the stock, becomes part of the contract, loads the truck and tells the crew where
every table stands. Nobody types a number twice.

Foldwell is an invented company. **Concept project by TabaTab.**

![The first screen: a striped paper tent, half folded and half still a line drawing, with its price](portfolio/01-cover.png)

Python 3.14, FastAPI, PostgreSQL 17, React 19, TypeScript and Three.js. Every picture of the tent, the tables and the people is folded in code. There is no
imported 3D model, no texture and no photo.

| Who | What they can do |
| --- | --- |
| Visitor | Draw an event for 10 to 300 guests, change it, see price and free days, book, sign, pay a deposit |
| Customer | See plan, contract, payments and the next step, ask for a change, answer a damage report, write to the office |
| Office | Turn a message into a quote, change orders, plan trucks, count what came back, send the final invoice |
| Crew | Load, deliver, build and pick up with a phone, also without a signal |
| Owner | Change prices, texts, pictures, stock and rules, see reports, manage the team |

## Start

Needed on Windows: Python 3.14, Node.js 26, the programs of PostgreSQL 17 (they only have to be installed, the project runs its own private server), and
Google Chrome for the browser tests.

```powershell
.\scripts\setup.ps1
```

```powershell
.\scripts\start.ps1
```

Then open <http://127.0.0.1:8055>. Stop the application with Ctrl+C, and the database with `.\scripts\db-stop.ps1`.

- If PowerShell refuses to run scripts, start them like this: `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1`
- If PostgreSQL is installed somewhere else, set `$env:FOLDWELL_PG_BIN` to its `bin` folder first.
- `setup.ps1` creates a database server in the folder `.postgres` on port 5452, or on the next free port, and writes random passwords into `.env`. It does not
  touch a PostgreSQL service that already runs on the computer.

**No password is needed.** The bar on top switches between the five roles. The first thing you change makes a private copy of the company, which is deleted
after 24 hours. The [two-minute tour](http://127.0.0.1:8055/tour) follows one booking through all roles, and the
[proof page](http://127.0.0.1:8055/proof) attacks the running application with eight buttons.

| Script | What it does |
| --- | --- |
| `scripts\dev.ps1` | Development: the website with instant updates |
| `scripts\db-start.ps1`, `db-stop.ps1` | Start and stop the private database server |
| `scripts\db-reset.ps1` | Build all tables and the demo company again. Everything in the normal database is lost. |
| `scripts\backup.ps1`, `restore.ps1` | Save everything, and bring it back into a new database. See the [runbook](docs/runbook.md). |
| `scripts\test.ps1` | All checks and tests, one after the other |

## Where to look first

1. [backend/app/domain/planning/layout.py](backend/app/domain/planning/layout.py) draws a complete event from four answers. Nothing can overlap, because of how it is built and not because of a check afterwards.
2. [backend/app/services/stock.py](backend/app/services/stock.py) makes sure that two people never get the last tent, with a lock in front and a rule of the database behind it.
3. [backend/app/services/payments.py](backend/app/services/payments.py) turns payment messages into money that is counted once, even when they come twice, late or in the wrong order.
4. [frontend/src/crew/line.ts](frontend/src/crew/line.ts) keeps the work of a crew without a signal and sends every report exactly once.
5. [frontend/src/paper/shaders.ts](frontend/src/paper/shaders.ts) folds, lights and shades the paper. The pieces themselves are cut in `frontend/src/paper/pieces/`.

## The path of one booking

| Step | What happens | Files |
| --- | --- | --- |
| 1. Draw | Kind of event, guests, date and ZIP code become a list of pieces with exact places. Every piece is broken down into rental items. | `domain/planning/layout.py`, `pieces.py` |
| 2. Price | The server adds up items, days, delivery and tax. The browser never calculates money. | `domain/prices.py`, `services/pricing.py` |
| 3. Free? | The items are compared with the stock of every day, cleaning days included. If something is missing, other dates, tents or chairs are tried. | `domain/stock_days.py`, `services/plans.py` |
| 4. Hold | "Book this plan" locks the stock, checks again and holds everything for 35 minutes. | `services/booking.py`, `stock.py`, `holds.py` |
| 5. Sign | The contract keeps the plan, the prices and the terms of this moment, with a fingerprint of its content. | `services/contracts.py`, `documents/papers.py` |
| 6. Pay | The payment page sends a signed message. It is stored first and worked on in the background. | `adapters/payments/`, `services/payments.py`, `ledger.py` |
| 7. Truck | Volume, weight, hours and time windows come from the same pieces. | `domain/trucks.py`, `services/trucks.py` |
| 8. Crew | Load list and setup plan on the phone. Reports wait on the phone until there is a signal. | `frontend/src/crew/`, `services/crew.py` |
| 9. Back | Counted pieces are compared with the order. The customer sees a photo and a price before anything is charged. | `services/returns.py` |
| 10. Invoice | The final invoice is the sum of the ledger. | `services/ledger.py`, `documents/papers.py` |

Paths without `frontend/` are below `backend/app/`. [One browser test](frontend/e2e/path.spec.ts) walks this whole path.

## Five decisions, and what they cost

| Decision | Reason | Price |
| --- | --- | --- |
| **The drawing is the order.** Price, stock, contract, load list and setup plan are all calculated from the same pieces. | Two lists always drift apart. | Every new item needs its ground size and its lines before it can be drawn. |
| **One row for each item and day, locked before booking, and a check constraint behind the lock.** | The answer to "is it free" is one quick look, and the database itself refuses too much. The test that takes the lock out shows that the second protection holds alone. | More rows, and a job has to create days in advance. All code must lock in the same order. |
| **The ledger is only added to.** The application has no right to change or delete an entry, and a payment reference can exist once. | Money can be explained like a bank statement, and a second message has no effect. | A mistake needs a correction with a reason. Nobody can quickly fix a number. |
| **Row level security with several database roles.** | If a programmer forgets a filter, the database still shows nothing foreign. | Four roles to create on a server, and every new table needs a decision. A test asks for it. |
| **A paper model made of code**, with flat panels that can fold. | It fits the drawing exactly, weighs 130 KB instead of many megabytes, and looks like nobody else's. | Every piece had to be cut by hand in code. Without a graphics card, still pictures and the plan take its place. |

More reasons are in the comments at the top of the files.

## Two walls between customers

The first wall is in the application: every route has a list of roles, and every query asks for the company and the customer. A
[table of every route and every role](backend/tests/test_permissions.py) is compared with the real routes, so a new route fails the test until somebody has decided who may use it.

The second wall is in PostgreSQL. The application signs in with roles that own nothing:

| Role | May do |
| --- | --- |
| `foldwell_owner` | Create tables. Used by migrations and scripts only, never by a request. |
| `foldwell_app` | Read and write the rows of the one company that was named at the start of the transaction. Ledger, activity, contracts and crew reports can only be added to. |
| `foldwell_portal` | Read the rows of one customer, and add a message in the customer's name. Every page of the portal goes through it. |
| `foldwell_cleaner` | Delete copies whose time is over, and nothing else. |

These tables have no row level security, because they are needed before the company is known or belong to the whole installation:

| Table | Why |
| --- | --- |
| `login_session`, `sign_in_link` | They are what tells the application which company it is. Only fingerprints of the secrets are stored. |
| `payment_message`, `simulator_page` | A payment company knows our reference, not our companies. |
| `job` | The worker looks for work across all companies, and then works inside of one. |
| `rate_hit` | Counts calls of one visitor. The address is stored as a pseudonym. |
| `error_note`, `system_note`, `proof_run` | About the installation. They hold no names or addresses. |

`workspace`, the list of companies, has its own rules: the application may read it, and only the cleaner may delete ended copies.

## What is real, and what is simulated

| Part | In this demo | For a real company |
| --- | --- | --- |
| Payments | A page of our own plays the payment company. It sends messages with the same signature as Stripe, and the same code reads them. The Stripe adapter is written and tested against the official package, but it has never talked to Stripe. | Stripe test keys in `.env`. Live keys are refused on purpose. |
| Reading messages | Simple rules read guests, date, place and wishes. The Claude adapter is written and tested with recorded answers, but no real request was ever sent. | See below |
| Email | Every letter is shown inside the application. The mail adapter was tested with a mail server on this computer. | `EMAIL_PROVIDER=smtp` |
| Phone calls, text messages | Not there | |
| Driving times | A small table between the towns, marked as an estimate | A map service |
| Contract and terms | Plain words written for the demo. They are not legal advice. | **A lawyer has to read them.** |
| Languages | Quote and reply go out in Spanish when the message was Spanish. Everything else is English. | |

**Claude for the inbox and the guide.** Set `AI_PROVIDER=claude` and sign in one of two ways:

```powershell
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

The key may also stand in `.env` as `ANTHROPIC_API_KEY`. `AI_MONTHLY_LIMIT_USD` stops the calls before the limit can be passed. Whatever a model answers, a
value counts only when its words stand in the message. [How well this works](docs/ai-evaluation.md) was measured for the simple rules only.

## Add a rental item with its own paper model

The owner can add an item in the catalog without any code. It is then drawn like a known item or as a box of its real size. An item with its own drawing needs these steps. Example: a photo wall with the code `photo-wall`, 8 ft wide.

1. **Ground.** Add `"photo-wall": (8, 1)` to `SINGLES` in `backend/app/domain/planning/pieces.py`: width and depth in feet, or one number for a radius. From now on it can be placed, and nothing else may stand on this ground.
2. **From above.** Add its lines to `SYMBOLS` in `backend/app/domain/planning/symbols.py`.
3. **Tell the browser.** This writes the shared drawing data, and a test compares both sides:
   ```powershell
   cd backend; .\.venv\Scripts\python.exe -m scripts.export_symbols; cd ..
   ```
4. **Paper.** Write a function in `frontend/src/paper/pieces/party.ts` that gets a `Cut` and folds panels with `cut.box`, `cut.card` and `cut.quad`. `backdrop` in the same file is a good start. 1 unit is 1 ft, and y points up. Name it in `DRAWINGS` in `frontend/src/paper/kits.ts`.
5. **Catalog.** Add an `ItemFact` to `backend/app/data/catalog.py` with price, number, size, weight, volume and working time. Weight and volume are needed for the truck.
6. **Pictures.** Describe the scene in `frontend/tools/scenes.ts`, then:
   ```powershell
   cd frontend; node tools/pictures.ts items photo-wall; cd ..
   ```
7. **Try it.** Build the demo company again with `.\scripts\db-reset.ps1`, open the planner, and find the item under "Add". Then run the tests.

If the automatic drawing should use the item, also write a group for it in `backend/app/domain/planning/layout.py`.

## Tests

| Group | Command |
| --- | --- |
| Rules, database, bookings, payments, separation, crew, documents, website | `cd backend; .\.venv\Scripts\python.exe -m pytest tests -m "not story" -n 8 --dist worksteal` |
| The story of the demo company: 90 days with real services, built twice | `cd backend; .\.venv\Scripts\python.exe -m pytest tests -m story -n 8 --dist worksteal` |
| Style and types | `cd backend; .\.venv\Scripts\python.exe -m ruff check .; .\.venv\Scripts\python.exe -m mypy` |
| Browser code without a browser | `cd frontend; npm run types; npm run lint; npm test` |
| Browser tests in Chrome, with the real graphics card | `cd frontend; npm run build; npm run e2e` |
| The main paths in Firefox and WebKit | `cd frontend; $env:PLAYWRIGHT_BROWSERS_PATH='0'; npx playwright install firefox webkit; npx playwright test --project firefox --project webkit` |
| Five protections taken out on purpose | `cd backend; .\.venv\Scripts\python.exe -m scripts.break_on_purpose` |
| How well messages are read | `cd backend; .\.venv\Scripts\python.exe -m evaluation.run` |
| Stock and money of the running database | `cd backend; .\.venv\Scripts\python.exe -m scripts.check` |
| Frame times, sizes and answer times | `cd frontend; node tools/measure.ts frames` (or `load`, `answers`) while the application runs |

Every command starts in the project folder. The browser tests start their own server on port 8056 with their own database.

## Where things are

| Folder | Content |
| --- | --- |
| `backend/app/domain` | Rules without database or web: planning, prices, stock days, trucks, payment states, reading of messages |
| `backend/app/services` | What the company does: booking, ledger, trucks, returns, inbox, imports, demo copies |
| `backend/app/adapters` | Payments, assistant and files, each with a local and an outside version |
| `backend/app/api`, `website`, `documents` | Thin routes, public pages with templates, PDFs |
| `frontend/src/paper` | The paper model: pieces, folding, light, camera |
| `frontend/src/planner`, `portal`, `office`, `crew`, `proof`, `site` | One folder for each part of the screen |
| `frontend/tools` | Makes all pictures and the film, and measures speed. `npx playwright test -c tools/shots/config.ts film.shots`, then `node tools/film.ts` |

Papers: [planning rules and their sources](docs/planning-rules.md), [owner's guide](docs/owner-guide.md), [runbook](docs/runbook.md), [speed and sizes](docs/performance.md),
[how the assistant was measured](docs/ai-evaluation.md), [look checks](docs/look-check/README.md), [visual reviews](docs/reviews/README.md),
[broken on purpose](docs/proof/broken-on-purpose.md), [publishing](DEPLOYMENT.md), [credits](CREDITS.md).
