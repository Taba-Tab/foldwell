# Architecture

How one drawing becomes a price, a booking, a truck and an invoice, and what keeps customers apart.
The [README](../README.md) gives the overview.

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

Paths without `frontend/` are below `backend/app/`. [One browser test](../frontend/e2e/path.spec.ts) walks this whole path.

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
[table of every route and every role](../backend/tests/test_permissions.py) is compared with the real routes, so a new route fails the test until somebody has decided who may use it.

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
