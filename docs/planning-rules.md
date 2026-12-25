# Planning rules

The planner turns four answers into a drawing with fixed rules. No artificial intelligence takes part, so the same answers always give
the same plan. The code is in `backend/app/domain/planning/`, all numbers are in `rules.py`, and the owner can change them within
tested limits on the page **Settings, Drawing**.

These are rules of thumb for a first plan. They are no safety advice. The company checks every plan before it is built, and the
fire department of the town has the last word.

## Seats and tables

| Rule | Value | Where it comes from |
| --- | --- | --- |
| Guests at a 60-inch round table | 8 | Common in the calculators of tent companies, for example Bright Event Rentals. 10 fit, and nobody is comfortable. |
| Middle to middle of two round tables | 12 ft, at least 10 ft | 60 inches of table, two chairs and a way between them. Search results for planners name 10 ft as the least. |
| Middle of a round table to the tent wall | 5 ft | Half a table and a chair that can be pushed back |
| Rows of long tables, middle to middle | 10 ft, at least 8 ft | 30 inches of table, chairs on both sides, a way for one person |
| Long tables in one line | 4, then a way of 4 ft | Nobody has to walk around more than 32 ft of table |
| Chairs in rows | 3 ft from row to row, 2 ft per chair, 7 chairs beside a 5 ft aisle | Between the 4 ft (Bright) and the 5 to 8 ft (American Tent, InTents) of the sources |
| Standing guests | 8 sq ft each | Sources say 6 to 10 |
| Dance floor | 2, 3 or 4 sq ft for every guest in the three versions, from panels of 4 by 4 ft | InTents: 3 sq ft for every guest. American Tent: 4 to 5 sq ft for every dancer when 30 to 50% dance |
| Wheelchair places | 5% of all seats, at least one | [ADA Standards 226.1](https://www.access-board.gov/ada/#ada-226_1) |
| Room of a wheelchair place | 30 by 48 inches, up to 19 inches of it below the table | ADA Standards 305. Two do not fit beside each other at a round table with 8 seats, so the planner takes chairs away or uses another table. |

## Tents

Nine sizes: 20 by 20, 20 by 30, 20 by 40, 30 by 30, 30 by 45, 30 by 60, 40 by 40, 40 by 60 and 40 by 80 ft. The planner draws the tables
into each size and takes the smallest one in which everybody has a place with these distances. It never works with "square feet per
guest" alone, because a tent with enough area can still have the wrong shape. Larger events get two or three tents.

| Rule | Value | Where it comes from |
| --- | --- | --- |
| Free ring around a tent for ropes and stakes | 5 ft | Ropes stand about as far out as the wall is high |
| Between two tents | 12 ft | The fire break of 12 ft in the rules of San Diego |
| Heater to the tent wall or to anything that burns | 10 ft | San Diego: nothing with a flame within 10 ft of an exit or of anything that burns |
| Generator to a tent | 20 ft | San Diego |
| On asphalt and concrete | Weights instead of stakes, 0.18 for every square foot of tent | Water barrels are only allowed there with a permission, so the company brings steel and concrete |

## The hint about the permit

The planner says for every tent over 400 sq ft that the town may ask for a permit. It is based on the sheet
[Tents and membrane structures](https://www.sandiego.gov/fire/services/permits) of the fire department of San Diego (read on 24 December 2026):
tents over 400 sq ft need a permit, open tents on all sides may have up to 700 sq ft without one, the application is due two weeks before,
and one fire extinguisher is needed from 500 sq ft on. Other towns have other rules. That is why it is a hint and never a promise.

## Prices

The prices of the items are invented, but not out of thin air. They lie in the range of public price lists for the same things, for example
a tent of 20 by 20 ft for 325 dollars, a folding chair for 1.45 to 2.30, a chiavari chair for 5.75, a round table for 10.75, a panel of a
dance floor for 28, and a patio heater for 40 dollars (Meredith Party Rental for the University of Toledo). No name, text or picture was
taken over.

## Sources

Read on 24 December 2026:

- InTents Magazine (2015), space for guests, buffet, bar, band and dance floor
- American Tent, seating capacity by tent size
- Bright Event Rentals, tent calculator
- Meredith Party Rental, price list for the University of Toledo
- City of San Diego, Fire-Rescue Department, permits for tents
- U.S. Access Board, ADA Standards 226, 305, 403 and 902

Four pages that looked useful could not be opened, so nothing here is based on them: Peak Event Services (refused), Villanova University
(gone), Emory University (refused) and the University of California San Diego (no answer).

## How it is tested

`backend/tests/test_planning.py` draws plans for every number of guests from 10 to 300 and every kind of event. Everybody has a place,
nothing overlaps, the ways stay wide enough, and the same answers give the same plan.
