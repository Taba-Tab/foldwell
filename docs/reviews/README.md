# Three visual reviews

Automated tests cannot judge beauty. So the real pages were photographed three times and looked at one by one. Every review names
the three weakest points and what changed afterwards. All pictures were drawn on the NVIDIA GeForce RTX 3060 Laptop GPU
(Chrome, ANGLE, Direct3D 11), after loading, unfolding and two more frames.

The look checks of the first screen, the planner and the office came earlier. They are in [../look-check](../look-check/README.md).

## Review 1: twenty-four plans on one sheet, 25 December 2026

Every kind of event, 10 to 300 guests, all three versions, by day and in the evening. Made with `node tools/contact-sheet.ts`.

![The plans as models](plans-model.webp)
![The same plans from above](plans-above.webp)

What was looked for: overlapping pieces, wrong scale, empty areas, flat light, weak colors. Nothing overlaps, and people, chairs and
the truck keep their size from 10 to 300 guests. The three weakest points before the changes:

| Weak point | What changed |
| --- | --- |
| In the drawing of tall plans (200 guests and more), the line with the help covered the buffet at the lower edge. The plan was "whole", but not to be seen. | The drawing keeps a strip free for the help and the zoom buttons. The blue ground still fills everything. On phones, the zoom buttons no longer cover a corner of the plan. |
| At small events the truck hid the buffet and half of the number for the length of the tent. | At a small event the truck stops further to the left. A number that nobody can read is left out of the model. The drawing from above always shows it. |
| In the evening, everything outside of the tents sank into the dark: high tables, sofas, umbrellas. | A little more light from the sky, a stronger lamp over the high tables, and up to 14 lamps instead of 10, so that the third tent of a large wedding is lit too. |

Also changed: the stage stood empty, and now a person speaks there.

## Review 2: every page at five widths, 25 December 2026

All 56 kinds of pages at 375, 768, 1024, 1440 and 1920 px: website, planner, booking, portal, office, crew view, proof page. Made
with `node tools/pages.ts`. No page was wider than its window. The pictures show the state after the changes.

![Website, portal and planner at five widths](widths-public.webp)
![Customer, trucks and order in the office at five widths](widths-office.webp)

| Weak point | What changed |
| --- | --- |
| 1024 px was the forgotten width. On the page of a customer, the list of events ran below the form. On the home page, the travelling drawing covered a line of text. The truck board broke names in the middle of a word. | Forms and lists stand below each other until there is room for both. The travelling drawing keeps to its column. Up to 1120 px, the truck board shows one day instead of seven narrow ones. |
| The small drawings beside an order cut through the umbrellas at the right edge. | The frame of a drawing counts the umbrellas too, not only their tables. |
| The story of an order with a changed plan ran backwards: "Contract signed November 24" stood before "Date booked October 25". | The line shows the day of the first signature. The newer contract is in the list of documents. |

Also changed: short lists no longer float in the middle of a tall window, the five roles fit into one line on a phone, headlines of the inner pages
break after a full thought, the save button of a form shares its line on a phone, and "F-1069" never breaks after its hyphen.

## Review 3: papers, evening and the first screen, 25 December 2026

Every page of 22 PDFs as a picture (47 pages, from a receipt to a contract of four pages with the longest name in the demo), all 56 pages again in
the evening, and the first screen beside the two sketches that the project started with.

![Papers after the changes](papers.webp)
![Three pages in the evening](widths-evening.webp)
![The first screen by day, in the evening and at 300 px](first-screen.webp)

| Weak point | What changed |
| --- | --- |
| In a long contract the signature stood alone on a page, below nothing. In another one, the headline of the terms stood alone at the end of a page. | The last term always moves together with the signature, and the headline takes its first term along. |
| A long price list left only the sales tax for the next page. | At least three lines stay together with the sum. |
| The year of the pickup fell into a line of its own, and the load list of a truck without a stop was an empty page. | Delivery and pickup have a line each. The empty list says that there is nothing to load. |

The first screen keeps what the sketch promised: headline, half folded roof, truck and title block, by day and in the evening. At 300 px, the
size of a small preview, the headline, the tent and the price can still be read. Nothing was changed there.
