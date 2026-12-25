"""The guide: 25 short answers. They are pages of the website, and the only source of the assistant when it answers a question.

The owner can change them. Words in braces are filled in from the settings, so a number is never written down twice.
A text may use blank lines, lists with "- ", links in the form [words](/address) and **strong** words.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ArticleFact:
    slug: str
    topic: str
    title: str
    body: str
    # What people also say when they mean this
    words: str = ""


TOPICS = ["Planning", "Weather and ground", "Booking and money", "Delivery and setup", "The party and the morning after"]

ARTICLES = [
    ArticleFact("which-tent-size", "Planning", "Which tent size do I need?", """
At round tables with comfortable distances, a tent of 30 by 60 ft seats 80 guests, 40 by 60 ft seats 120 and 40 by 80 ft seats 144. If the tables stand closer, about half as many again fit.

In rows of chairs, one guest needs about 8 square feet. Bar, buffet and dance floor stand outside of the tent in most of our plans. If you want them under the roof, take the next size.

[Draw your event](/plan) and the plan picks the smallest tent that fits.""", "big large capacity seats fit people under one roof"),
    ArticleFact("distance-between-tables", "Planning", "How much space is between the tables?", """
We plan 12 ft from the middle of one round table to the middle of the next. Then somebody can walk between two rows of chairs while everybody is sitting.

10 ft is the least. It works, but nobody gets out without asking a neighbor to move. Long tables stand 10 ft apart.""", "gap spacing apart aisle walk between"),
    ArticleFact("space-around-the-tent", "Planning", "How much free ground does a tent need?", """
5 ft on every side, for ropes, stakes and people who carry poles. So a tent of 20 by 30 ft needs a place of 30 by 40 ft.

Also look up. Branches and cables should be at least 3 ft above the roof. Our tents are 14 to 21 ft high in the middle.""", "yard backyard garden big enough height tree branches"),
    ArticleFact("wheelchair-places", "Planning", "Do you plan places for wheelchairs?", """
Yes, in every plan. At least 5% of the places have one chair less and a free way behind them. You find the sign on the drawing.

For a stage there is an [access ramp](/rentals/floors-and-stages/access-ramp-12-ft). Tell us about steps at the entrance, then we bring boards.""", "disabled accessible accessibility ramp walker space room"),
    ArticleFact("how-many-chairs", "Planning", "How many chairs should I order?", """
One for each guest and about five more. Somebody always brings a cousin.

If the ceremony and the dinner are in different places, decide who carries the chairs in between. Our crew can do it, but they need a time on the plan.""", "seats extra spare ceremony move"),
    ArticleFact("dance-floor-size", "Planning", "How large should the dance floor be?", """
Rarely more than half of the guests dance at the same time. We plan about 3 square feet for every guest, so 120 guests get 24 by 16 ft.

A full small floor is better than an empty large one.""", "dancing dancers big"),
    ArticleFact("bar-and-drinks", "Planning", "How many bars and drink tubs do I need?", """
One bar counter of 6 ft for 60 guests, and one drink tub for each counter. On a hot day take two tubs.

We bring counters, tubs and stools. Drinks, ice and somebody who pours are up to you or your caterer.""", "beer wine ice bartender alcohol cooler catering food"),
    ArticleFact("rain", "Weather and ground", "What happens when it rains?", """
Rain is fine. The roofs are waterproof, and side walls keep the wet side closed. You can add walls until the day before the delivery, if they are free.

Put the dance floor under the roof or accept that it gets slippery. Our chairs can get wet, sofas cannot.""", "wet weather storm waterproof pour leak tight"),
    ArticleFact("wind", "Weather and ground", "How much wind can a tent take?", """
If more than 35 miles per hour are forecast, we do not put up a tent. If the wind comes while the tent stands, everybody has to leave it.

We look at the forecast two days before and call you. Then we find another day together, or you get your money back.""", "windy storm gust weather forecast"),
    ArticleFact("grass-or-concrete", "Weather and ground", "Can a tent stand on concrete or asphalt?", """
Yes. On grass and soil we use stakes, on hard ground the tent stands on steel weights. Weights cost {weights} for each square foot of tent, because the truck is heavier and the work takes longer.

Choose the ground in the planner, and the price follows.""", "driveway parking lot street patio pavement sand surface"),
    ArticleFact("slope", "Weather and ground", "My garden has a slope. Does that work?", """
Up to 2 ft of difference in height is no problem. The legs of the tent can be set to different heights, and we level the dance floor.

More than that needs a look at the place. Send us a photo with somebody standing at the lowest point.""", "sloped hill uneven steep"),
    ArticleFact("heat-and-cold", "Weather and ground", "How do I keep my guests warm or cool?", """
In the evening, side walls help more than heaters. A patio heater warms a circle of about 15 ft. It has to stand outside and 10 ft away from every tent.

For hot days there are umbrellas, shade sails and standing fans. Two fans are right for a tent of 40 by 60 ft.""", "hot heaters temperature winter summer sun shade fan air conditioning"),
    ArticleFact("deposit", "Booking and money", "How much do I pay to book?", """
{deposit} of the total. The rest is due {balance_days} days before the delivery. If your event is less than {full_payment_days} days away, you pay everything at once.

As soon as the deposit is paid, the pieces are yours for the day. We remind you before the rest is due.""", "payment card down payment first installment"),
    ArticleFact("what-is-included", "Booking and money", "What is included in the price?", """
Rental for up to {included_days} days from delivery to pickup. Setting up and taking down is included for tents, floors, stages, lights, bars and heaters.

Setting up tables and chairs is an option with a price for each piece. Delivery has one price for each town. Sales tax is always shown. There are no other fees.""", "fees hidden extra cost surprise on top tax keep longer week"),
    ArticleFact("change-my-order", "Booking and money", "Can I change my order later?", """
Yes, until the rest is due. Open your event in the [customer pages](/portal), change the drawing and send it to us. You see the new price before you send it.

We check whether everything is free and answer, usually on the same day. After that date please call us. Sometimes there is still a way.""", "add more fewer guests edit update number late invited"),
    ArticleFact("cancel", "Booking and money", "What does it cost to cancel?", """
Until {full_refund_days} days before the event you get everything back. Until {half_deposit_days} days before, we keep half of the deposit. After that, nothing comes back.

You can cancel on your event page. It shows the exact amount before you confirm.""", "cancellation refund money back lose call off postpone another date"),
    ArticleFact("hold-a-date", "Booking and money", "Can you hold a date for me?", """
While you book, we hold everything for {hold_minutes} minutes. If you need longer, call us. The office can hold your pieces for up to {office_hold_days} days.

A quote alone does not hold anything. It says so in the email.""", "reserve reservation save option"),
    ArticleFact("damage-waiver", "Booking and money", "What is the damage waiver?", """
For {waiver} of the event price, repairs are on us: a broken chair leg, a hole in a cloth, a scratched panel.

It does not cover pieces that do not come back.""", "insurance cover protection"),
    ArticleFact("delivery-times", "Delivery and setup", "When do you deliver?", """
Usually on the day before the event, between 8 am and noon or between noon and 5 pm. We tell you the day and the part of the day when you book.

If you need an exact hour, it costs {exact_window}. Pickup after 10 pm costs {late_pickup}.""", "arrive time hour early late truck pickup night"),
    ArticleFact("where-do-you-deliver", "Delivery and setup", "Where do you deliver?", """
To eight towns in San Diego County: La Jolla, Encinitas, Carlsbad, Escondido, Ramona, Julian, Coronado and Chula Vista. Every town has [one price](/areas) for delivery and pickup together.

If your town is not on the list, [write to us](/contact). If a truck can be there and back in one day, we find a price.""", "town city area region distance far outside"),
    ArticleFact("prepare-the-place", "Delivery and setup", "What do I have to prepare?", """
- A free way of 3 ft from the truck to the place
- Somebody who shows us where everything goes
- Marks for water pipes, gas pipes and cables. Our stakes go up to 42 inches deep, and we cannot see what is below
- A dry lawn, so please switch off the sprinklers two days before

If there are more than ten steps on the way, tell us before. Then we send a third person.""", "gate narrow stairs access utility lines before you come"),
    ArticleFact("permit", "Delivery and setup", "Do I need a permit for the tent?", """
In San Diego a tent above 400 square feet usually needs a permit of the fire department. Other towns have their own rules. Ask at least two weeks before.

We give you the drawing with all sizes for the application. This is a reminder and not legal advice. [Here is the page of the city](https://www.sandiego.gov/fire/permits-fees).""", "permission license fire department city law"),
    ArticleFact("fire-and-candles", "The party and the morning after", "Are candles and grills allowed?", """
Candles only in a glass, and never near the walls of the tent. Grills, fire bowls and heaters stand 10 ft away from every tent.

Keep the ways out free, and know where the fire extinguisher is. For large tents the city asks for one.""", "barbecue bbq smoke smoker smoking sparklers fireworks open flame"),
    ArticleFact("washing-up", "The party and the morning after", "Do I have to clean anything?", """
No. Shake out the cloths and take away the food, that is enough. We wash everything after every party.

Stack the chairs if you like. It saves our crew half an hour, and they will like you.""", "wash rinse dishes plates glasses dirty laundry"),
    ArticleFact("something-broke", "The party and the morning after", "Something broke. What now?", """
Tell us, it happens at every second party. We count what comes back, take a photo and send you a price before we charge anything. You have three days to answer.

A repair costs what it costs us. A piece that is gone costs what a new one costs.""", "broken break damaged damage lost missing stain hole burned torn"),
]  # fmt: skip
