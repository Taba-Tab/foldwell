# Runbook

What to do when the application has to be started, updated, saved, brought back, or when something is wrong.
All commands are for PowerShell on Windows and start in the project folder. On a Linux server the same jobs are the Python modules named in brackets, called from `backend/`.

## Start and stop

| Job | Command |
|---|---|
| Start the database and the application | `.\scripts\start.ps1` (`python -m uvicorn app.main:app --host 127.0.0.1 --port 8055 --no-access-log`) |
| Stop the application | `Ctrl+C` in its window. A request or a job that is running is finished first. |
| Stop the database | `.\scripts\db-stop.ps1` |
| Is it alive? | Open <http://127.0.0.1:8055/api/health>. `{"ok":true,"worker":true}` means that the application, its database and the worker for jobs run. |

The owner sees more under **System** in the office: jobs that wait or have failed, errors with their request number, the last backup, unsent emails and the age of the demo company.

## Update to a newer version

1. Make a backup: `.\scripts\backup.ps1`
2. Stop the application, then get the new version of the code.
3. Run `.\scripts\setup.ps1`. It installs the packages, builds the website and brings the tables up to date (`python -m alembic upgrade head`). It keeps all data of a real company. The demo company is built again.
4. Start the application and look at `/api/health` and at the page **System**.

If the new version is wrong: stop it, go back to the old code, and restore the backup of step 1 as described below.

## Make a backup

```powershell
.\scripts\backup.ps1
```

(`python -m scripts.backup`) writes one folder to `.backups\`, named after the date and the time in UTC. It holds the database, all stored files and the numbers that prove later that nothing is missing. The application may go on running. The fourteen newest backups are kept. With `-Folder D:\backups` they go to another place.

- **Every night:** let the task scheduler of Windows start `powershell -NoProfile -ExecutionPolicy Bypass -File <project>\scripts\backup.ps1`, or on Linux let cron start `python -m scripts.backup /path`.
- **Somewhere else:** a backup on the same disk does not help when the disk breaks. Copy the folder to another place, and protect it, because it holds names, addresses and contracts.
- **Not in it:** the file `.env` with the passwords and keys. Keep a copy in a password manager.

## Bring a backup back

Nothing that exists is overwritten. The backup goes into a **new** database and a **new** folder, and the application moves over when everything is checked.

1. Choose the backup. This lists them, the newest one last:

   ```powershell
   Get-ChildItem .backups
   ```

2. Restore it. Put in the name of the folder from step 1, and choose a name for the database and for the folder that you have not used before:

   ```powershell
   .\scripts\restore.ps1 .backups\2026-12-25_120000 foldwell_restored .files-restored
   ```

   The script compares the number of rows of every table, the sum of all payments and every file with the numbers in the backup. Go on only if it says "Everything is the same as in the backup".

3. Stop the application.
4. The script has printed two lines, `DATABASE_NAME=…` and `FILES_FOLDER=…`. Write them at the end of the file `.env`. If the file already has lines with these names, replace them.
5. Start the application: `.\scripts\start.ps1`
6. Sign in to the office and compare one order that you know, its payments and one of its photos.
7. Keep the old database for some days. When you are sure, it can be deleted.

On a **new server** the roles of the database have to be there first: write the four addresses into `.env`, run `python -m scripts.create_roles` once, then do steps 2 to 6.

Payments that arrived after the backup are not in it. Open the page of the payment provider, and compare all payments since the time of the backup. Stripe sends messages that were not accepted again for up to three days. Older ones can be sent again from its page.

## Change keys and passwords

| What | How | What happens |
|---|---|---|
| Password of a database role | Change it in its address in `.env`, run `python -m scripts.create_roles` (for the three roles that serve requests), start again | Nobody notices anything |
| `SECRET_KEY` | Write a new long random value, start again | Only the hourly limits begin again. Sessions and sign-in links do not depend on it, because the database holds nothing but their digests. To sign one person out everywhere, take them out of the team on the page **Team**. Their open browsers end at once. |
| Stripe | Create a new key and a new secret for messages at Stripe, change `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`, start again, then switch the old ones off | Stripe repeats the messages that were refused in between |
| Claude | Create a new key, change `ANTHROPIC_API_KEY`, start again, then delete the old one | Without a key the simple rules read messages |
| Email | Change `SMTP_PASSWORD`, start again | Letters that could not be sent wait and are tried again |

If a key was seen by somebody else, switch the old one off first, and accept the short break.

## When something is wrong

**The website says "Back in a moment."** The application runs, but it does not reach its database. Start the database with `.\scripts\db-start.ps1`. The application goes on by itself. Its own messages are in `.postgres\server.log`.

**Somebody reports an error with a number such as "Request 4edc1160".** Look for the number on the page **System** or in the output of the application. Both name the place in the code and the kind of the error. They never hold names or addresses.

**A customer has paid, and the order does not show it.**

1. Open the order, part **Money**. Every message of the payment provider that was understood has an entry there.
2. Page **System**: is a job waiting or failed? The button there starts it again. This is safe, because one payment can never be counted twice.
3. Stripe: open the payment at Stripe, look for its event, and send it again. A second message does no harm either.
4. Never type in a payment by hand while its message may still come. If it must be done, write the reference of Stripe into the note.

**"Paid, but nothing is booked" on the page Today.** The money came after the hold had ended, and something was taken by then. The order offers the ways out: another day, a similar item, or a full refund.

**A refund failed.** Page **Today** shows it. The money is still with the company. Try it again from the order, or send it by another way and add a correction with the reason.

**The stock looks wrong.** The page **System** compares every day of every item with all orders, and every balance with the ledger. `python -m scripts.check` does the same from a console. Both change nothing.

**The phone of a crew has no signal.** Nothing has to be done. The reports wait on the phone and arrive later, each exactly once. Nobody may delete the data of the browser before the line on top says "The office has everything".

**Too many visitors use the demo at once.** After 100 private copies the demo says so in a friendly way, and old copies go after 24 hours. `DEMO_COPIES_TOTAL` and `DEMO_COPY_HOURS` in `.env` change both numbers.

## Open a real company

The demo and a real company do not share a database.

1. Create a new, empty database, and write its addresses into `.env`, together with `DEMO_MODE=false`.
2. `python -m scripts.create_roles` and `python -m alembic upgrade head`
3. `python -m scripts.new_company "Name of the owner" owner@example.com` opens the company. It holds the 46 items, 8 towns, prices and texts of Foldwell as start values, and no customers or orders.
4. The owner opens the invitation, chooses a password and changes the start values.

Before real customers use it, a lawyer has to read the contract and the terms. The application refuses live keys of Stripe on purpose. That check is in `backend/app/core/settings.py`.

## When it was tried

| Day | What | Result |
| --- | --- | --- |
| December 25, 2026 | Backup, and restoring it into a new database with the steps above | Backup 9 seconds, restoring 21 seconds. 59 tables, 1,261,861 rows and 4,747 files were equal, and the ledger had the same sum. The application started on the restored database and showed the same order. |
| December 25, 2026 | The database was stopped while the application was running | Every page answered with "Back in a moment." after about 2.6 seconds. The planner kept its plan. 50 ms after the database had started, the application answered again without a restart. |
