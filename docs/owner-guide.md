# The owner's guide

Ten everyday tasks, each in a few steps. You need no technical knowledge. In the demo, click **Office** or **Owner** in the bar on top. In a real company you sign in with your
email address. The menu on the left is the same everywhere.

## 1. See what needs you today

![The start page of the office with a list of things that wait](owner-guide/1-today.webp)

1. Open **Today**. The list on the left shows only things that need a person: money without a booking, missing chairs, a broken leg of a stage, a delivery without a truck.
2. Every line has one button. It takes you to the right place.
3. The right side shows where the trucks are. It changes when the crew reports something.

An empty list means that nothing waits for you.

## 2. Turn a message into a quote

![A message with marked words beside the fields that were filled from it](owner-guide/2-inbox.webp)

1. Open **Inbox** and choose a message. If somebody called or wrote to another address, use **Paste an email**.
2. Compare the fields with the message. The marks show where every value comes from. Correct a field if it is wrong.
3. Look at **Not in our catalog**. The reply already says honestly that you do not have it.
4. Press **Make the quote**. You see three versions of the plan with their prices, and a letter that is already written.
5. Read the letter, change what you like, and press **Send the quote**.

If the date, the number of guests or the place is missing, the letter asks for it. Nothing is ever sent without you.

## 3. Change an order

![The old and the new plan with the difference in price](owner-guide/3-change.webp)

1. Open the order and press **Change the plan**.
2. Change the guests or move the pieces. The list shows what is added and what it costs.
3. Write down why, and press **Save as version 2**.
4. The customer gets a letter and signs the new version. Until then the order says that it is not signed.

If the customer asked for the change, the order shows **Look and decide** instead. Prices in an order stay as they were agreed, even if you changed your price list since then.

## 4. Plan the trucks

![A week with three trucks and their stops](owner-guide/4-trucks.webp)

1. Open **Trucks**. Stops without a truck stand in the first row.
2. Drag a stop onto a truck, or click it and choose **Put it here**. The board says when a truck is too small, too heavy or too late.
3. Click the names on a truck to choose who drives.
4. The crew sees the stop on their phones at once, with load list and setup plan.

Driving times are estimates. If you know better, trust yourself: a warning does not stop you.

**What your crew should know:** the phone keeps every report when there is no signal. It sends them when the page is open and the signal is back. So open the page once in the evening,
and look for the line "The office has everything". A closed phone sends nothing.

## 5. Take pieces back, and charge a damage

![A finished count with two missing chairs](owner-guide/5-returns.webp)

1. After the pickup, open the order and choose **Returns**.
2. Count, or press **As the crew has counted**. Broken pieces go to repair and are not rented out until you say so.
3. For every damage, write what happened, check the price and add a photo.
4. Press **Show it to the customer**. The customer sees all of it and can agree or explain. If it was not their fault, press **We pay for it**.
5. Decide, then press **Close the order, and send the final invoice**.

Nobody is charged for a damage without having seen it first.

## 6. Send money back

![The window for a refund](owner-guide/6-refund.webp)

1. Open the order, then **Money and papers**.
2. Press **Send money back**, type the amount and the reason. You cannot send more than was paid.
3. The line appears in the ledger when the payment company has confirmed it.

To cancel a whole order, use **Cancel the order**. It suggests the amount that your terms promise. The ledger never forgets a line. A mistake is repaired with a second line, and both stay visible.

## 7. Change or add something in the catalog

![The page of one item with its texts, price and picture](owner-guide/7-item.webp)

1. Open **Catalog** and choose an item, or press **Add an item**.
2. Change texts, price or picture, and press **Save**. The website shows it at once.
3. A new item needs its real size, weight and room in the truck. Choose what it **looks like**. If nothing fits, it is drawn as a box of its size.
4. To take pieces out for a repair, or to add pieces from a partner for one weekend, open **Stock** and click the day.

Orders that exist keep their old price. An item that was used once can be hidden, but not deleted, because old invoices need it.

## 8. Change a text or a picture on the website

![The texts of the home page with one change](owner-guide/8-website.webp)

1. Open **Website** and choose a page.
2. Write your text. The number below shows how long it may be.
3. **Save as draft** keeps it for you alone. **Preview** shows the page as it would look.
4. **Publish** puts it online at once. **Earlier versions** brings an old text back.

Words in braces, for example `{deposit}`, are filled in from your settings. So a text can never promise another number than your price list.
Answers for customers are in **Guide**. There you also see which questions nobody could answer yet.

## 9. Change prices, rules, towns and trucks

![The page for prices with an example beside it](owner-guide/9-settings.webp)

1. Open **Settings**. The parts are Prices, Booking, Drawing, Towns, Trucks and Company.
2. Change a number. The example on the right shows what it does to a real plan, before you save.
3. Press **Save**. New quotes use it from now on. Orders keep what was agreed.

The booking terms in this project are examples. **Let a lawyer read your own terms before you use them.**

To let somebody work here, open **Team** and press **Invite somebody**. They choose their own password. When somebody leaves, press **Change** and take them out of the team. Their work stays in the history.

## 10. Read the numbers

![Booked and paid money for six months](owner-guide/10-reports.webp)

1. Open **Reports**. The four numbers on top are this month and what customers still owe.
2. **How busy everything is** shows which items are always out, and which only take room.
3. **Wishes we had to refuse** shows what customers wanted and did not get. It is the best hint for what to buy next.
4. At the end you can download three lists for a table program or your bookkeeper.

They hold names and addresses, so every download is written into the **Activity**.

---

## The assistant, and what it costs

The assistant reads messages and answers questions in the guide. It never books, never gives a discount, never sends a letter and never changes a price. It only fills in fields that you check.

There are two kinds, and your technician chooses one:

- **Simple rules** are built in and free. They understand clear messages and leave a field empty when they are not sure.
- **Claude**, an outside service of the company Anthropic, understands more. It costs money for every message. In this demo it is prepared, but it was never switched on, so nobody has measured how well it works here.

**To connect Claude**, your technician needs an account at Anthropic with a small amount of money on it, and makes a key. The steps are in [DEPLOYMENT.md](../DEPLOYMENT.md).

- Set the limit for each month: `AI_MONTHLY_LIMIT_USD`. Before every call, the application checks that the most it can cost still fits. When the limit is reached, the simple rules take over until the next month. Set a limit in your account at Anthropic too.
- The page **Assistant** shows what was used, how much it cost, and which values your team had to correct.
- With the public demo, all visitors share this limit. **The attack "Fool the assistant" on the proof page also asks Claude, so every run costs a little.** To save money, keep the simple rules in a public demo.
- Email addresses, phone numbers and street names are replaced before a message leaves your company. Names inside of a sentence can stay, because no program finds them all.
- With the normal model, Claude Opus 5.6, Anthropic can keep requests for up to 30 days. Write this into your privacy page.
- To switch it off, your technician sets `AI_PROVIDER=rules` and starts the application again.

## If something is wrong

Open **System**. It says in plain words whether email, payments, background work and backups are fine. A red line has a button to try again.
Your technician finds everything else in the [runbook](runbook.md), also how to get lost data back.
