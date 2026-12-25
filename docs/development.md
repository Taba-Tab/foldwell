# Developer guide

Starting, testing and extending Foldwell. All commands are for PowerShell and start in the project folder.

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
| `scripts\backup.ps1`, `restore.ps1` | Save everything, and bring it back into a new database. See the [runbook](runbook.md). |
| `scripts\test.ps1` | All checks and tests, one after the other |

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
value counts only when its words stand in the message. [How well this works](ai-evaluation.md) was measured for the simple rules only.
