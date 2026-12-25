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
