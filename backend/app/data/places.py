"""The eight towns Foldwell drives to. Every town has its own page, so every town has its own facts and its own plan.

Prices, windows and driving times are invented for this company. The remarks about ground and weather are general.
"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class PlaceFact:
    slug: str
    name: str
    zips: list[str]
    price: str
    minutes: int
    content: dict[str, Any]


PLACES = [
    PlaceFact("la-jolla", "La Jolla", ["92037"], "120", 20, {
        "summary": "Short way for our trucks, long way from the street to the garden.",
        "intro": "Many gardens in La Jolla lie below or above the street. The truck is with you in 20 minutes, and then the stairs begin. Tell us how many steps there are, and we send a third person along.",
        "ground": "Terraces, pavers and small lawns on a slope. A tent of 20 by 30 ft often fits where a large one does not. On pavers it stands on steel weights instead of stakes.",
        "wind": "The breeze comes from the sea in the early afternoon and stops after sunset. We put the closed side of the tent to the west.",
        "window": "On streets near the beach we deliver before 10 am, because later nobody finds a place to stop.",
        "watch": ["Count the steps between street and garden", "Measure the narrowest gate, a tent bag needs 3 ft", "Ask your neighbors for one parking space"],
        "plan": {"kind": "backyard-birthday", "guests": 48, "yard": {"width": 60, "depth": 80}, "ground": "concrete"},
        "plan_text": "A birthday for 48 on a terrace of 60 by 80 ft: long tables under one tent, on weights, and the dance floor beside it.",
    }),
    PlaceFact("encinitas", "Encinitas", ["92024", "92007"], "140", 30, {
        "summary": "Gardens with room for a long table, and a sea breeze you should plan for.",
        "intro": "Encinitas has real gardens: flat behind the house, with a gate wide enough for a cart. That is why so many of our weddings happen here.",
        "ground": "Lawn on sandy soil. Stakes go in easily, so we use the longer ones. Please do not water the grass on the day before the delivery.",
        "wind": "From noon until about six there is a steady breeze from the west. Candles need glass, and paper napkins need a stone.",
        "window": "Morning windows start at 8 am. Between 3 and 6 pm the coast road is slow, so we avoid pickups at that time.",
        "watch": ["Switch off the sprinklers two days before", "Show us where the water pipes run", "Music outside ends at 10 pm in most neighborhoods"],
        "plan": {"kind": "garden-wedding", "guests": 120, "yard": {"width": 120, "depth": 100}, "ground": "grass"},
        "plan_text": "The plan from our first page: 120 guests at 15 round tables in a tent of 40 by 60 ft, with the dance floor beside it.",
    }),
    PlaceFact("carlsbad", "Carlsbad", ["92008", "92009", "92010", "92011"], "160", 36, {
        "summary": "Company yards, parking lots and level ground.",
        "intro": "In Carlsbad we often build on the parking lot of a company, between Friday afternoon and Monday morning. It is level, the power is near, and the truck stands right beside the tent.",
        "ground": "Asphalt and concrete. No stake holds in there, so the tent stands on weights. That costs a little more, and the price on the plan already includes it.",
        "wind": "The valleys pull the sea wind inland in the afternoon. A tent with one closed side is quieter, and you understand the speaker.",
        "window": "For companies we deliver from 7 am, or in the evening after the last car has left.",
        "watch": ["Close the parking spaces the evening before", "Ask the building manager for a socket with 20 amps", "Keep the fire lane free"],
        "plan": {"kind": "conference-lunch", "guests": 80, "ground": "asphalt"},
        "plan_text": "A lunch for 80 with a small stage for the speaker, on asphalt and therefore on weights.",
    }),
    PlaceFact("escondido", "Escondido", ["92025", "92026", "92027", "92029"], "150", 35, {
        "summary": "Warm days, large grounds and hard soil.",
        "intro": "Escondido lies behind the first hills, so the sea breeze arrives late. In summer the shade is as important as the food.",
        "ground": "Dry, hard soil, often with roots of old avocado trees. We bring a drill for the stakes and need about 20 minutes more for a large tent.",
        "wind": "Little wind in the morning, warm gusts from the valley in the afternoon. Umbrellas need the heavy foot.",
        "window": "Between June and September we build before 11 am. After that it is too hot to carry a tent, for us and for you.",
        "watch": ["Plan one drink tub for every 60 guests", "Put the buffet on the north side of the tent", "Show us trees that are watered from below"],
        "plan": {"kind": "company-picnic", "guests": 160, "ground": "grass"},
        "plan_text": "A picnic for 160 at long tables under one tent, with umbrellas over the high tables.",
    }),
    PlaceFact("ramona", "Ramona", ["92065"], "190", 48, {
        "summary": "Room for the whole school, and wind that wants respect.",
        "intro": "On a ranch in Ramona nobody asks whether the tent fits. The questions are others: where is the power, where do 100 cars go, and what does the wind do?",
        "ground": "Gravel, dirt and dry meadow. The access road decides which truck we send, so please tell us about gates and low branches.",
        "wind": "In autumn dry, strong wind can come from the desert. If more than 35 miles per hour are forecast, we do not put up a tent. Then we look for a hall or another day together.",
        "window": "We plan half a day for Ramona. The drive takes about 48 minutes in each direction.",
        "watch": ["Mark pipes and cables in the ground", "Keep dry grass short around the tent", "Plan a generator, 20 ft away from the tent"],
        "plan": {"kind": "school-festival", "guests": 240, "ground": "gravel"},
        "plan_text": "A festival for 240: rows of chairs in front of the stage, and shade for everybody who stays outside.",
    }),
    PlaceFact("julian", "Julian", ["92036"], "260", 75, {
        "summary": "Apple trees, cold evenings and the longest drive.",
        "intro": "Julian lies in the mountains, more than 4,000 ft high. The days are mild and the evenings are cold, also in June. A tent with walls and two heaters outside turns a short party into a long one.",
        "ground": "Orchards and meadows with a slope. Up to 2 ft of difference in height we can level the floor, above that we look for another place.",
        "wind": "Quiet in the morning, then gusts from the desert side. In winter we ask for the snow forecast before we load.",
        "window": "One truck needs a whole day for Julian. We deliver on the day before the event, never on the same day.",
        "watch": ["Order side walls for the evening", "Tell your guests to bring a jacket", "Check the phone signal. Our crew can work without one"],
        "plan": {"kind": "garden-wedding", "guests": 80, "ground": "grass"},
        "plan_text": "A wedding for 80 in one tent, with room for side walls and heaters when the sun is gone.",
    }),
    PlaceFact("coronado", "Coronado", ["92118"], "140", 25, {
        "summary": "Flat lawns, sandy ground and one bridge.",
        "intro": "Everything in Coronado is flat and close together, which makes it easy for our crew. The only difficult part is the bridge on a Saturday at noon.",
        "ground": "Lawn on sand. Short stakes pull out of it, so we use stakes of 42 inches and add weights at the corners.",
        "wind": "Wind from the ocean side almost every afternoon. We turn the long side of the tent away from it.",
        "window": "We cross the bridge before 9 am. For late pickups we come back after 10 pm, when the streets are empty.",
        "watch": ["For a park or a beach you need a permit of the city", "Ask for quiet hours in your street", "Salt air is hard on speakers, cover them at night"],
        "plan": {"kind": "evening-gala", "guests": 140, "ground": "grass"},
        "plan_text": "An evening for 140 with a band, lanterns in the tent and lights over the dance floor.",
    }),
    PlaceFact("chula-vista", "Chula Vista", ["91910", "91911", "91913", "91914", "91915"], "140", 28, {
        "summary": "Large families, level backyards and good neighbors.",
        "intro": "In Chula Vista the guest list grows until the last day. Order for the number you expect, and change it until one week before. The plan shows at once whether everybody still fits.",
        "ground": "Concrete yards in the east, lawn in the west. On concrete the tent stands on weights, and the dance floor lies perfectly level.",
        "wind": "Near the bay it blows in the afternoon, further east it is warm and still. There a fan in the tent helps more than another wall.",
        "window": "We deliver on Fridays between 8 am and noon, and pick up on Sundays, so nobody has to hurry.",
        "watch": ["Measure the yard without the parked cars", "Leave 5 ft between the tent and the fence", "Tell us about dogs, our crew likes them"],
        "plan": {"kind": "backyard-birthday", "guests": 60, "yard": {"width": 70, "depth": 90}, "ground": "concrete"},
        "plan_text": "A birthday for 60 in a yard of 70 by 90 ft, with one long evening on the dance floor.",
    }),
]  # fmt: skip

# Minutes between the towns. Between other pairs the way leads past the warehouse.
SHORT_WAYS = {
    ("la-jolla", "encinitas"): 24, ("la-jolla", "carlsbad"): 32, ("encinitas", "carlsbad"): 14, ("encinitas", "escondido"): 28, ("carlsbad", "escondido"): 28,
    ("escondido", "ramona"): 32, ("ramona", "julian"): 36, ("escondido", "julian"): 62, ("coronado", "chula-vista"): 18, ("la-jolla", "coronado"): 28,
    ("la-jolla", "escondido"): 38, ("encinitas", "ramona"): 52, ("la-jolla", "chula-vista"): 32,
}  # fmt: skip


def between(first: int, second: int) -> int:
    """An estimate for two towns, from their ways to the warehouse. It is a little less than both ways together."""
    return round((first + second) * 0.92)


def general_plan() -> dict[str, Any]:
    """The example on the page of a town that the owner has added."""
    return {"kind": "garden-wedding", "guests": 120, "ground": "grass"}


def general_place(code: str, name: str) -> PlaceFact:
    """The page of an added town. Everything in it is true for every town, and the owner can write better words."""
    return PlaceFact(
        code,
        name,
        [],
        "0",
        0,
        {
            "summary": f"Our trucks come to {name} too.",
            "intro": f"Draw your event with your ZIP code, and the way to {name} and back is part of the price from the first minute. There is no other fee for the distance.",
            "ground": "Grass and gravel take stakes. On asphalt and concrete the tent stands on steel weights, so nobody drills into your ground.",
            "wind": "Tell us from where the wind usually comes, and we put a closed side of the tent there. If more than 35 miles per hour are forecast, we look for another day together.",
            "window": "Morning or afternoon, as you like it. An exact hour costs {exact_window}.",
            "watch": [
                "Measure the narrowest gate, a tent bag needs 3 ft",
                "Tell us about steps, slopes and low branches",
                "Mark water pipes and cables in the ground",
            ],
            "plan_text": "A garden wedding for 120 with a buffet, a bar and a dance floor under the open sky.",
        },
    )


def driving_minutes(start: str, goal: str) -> int:
    """Estimated minutes. Without a short way in the table, it is a little less than both ways over the warehouse."""
    if start == goal:
        return 12
    known = SHORT_WAYS.get((start, goal)) or SHORT_WAYS.get((goal, start))
    if known:
        return known
    from_warehouse = {place.slug: place.minutes for place in PLACES} | {"warehouse": 0}
    return between(from_warehouse[start], from_warehouse[goal]) if "warehouse" not in (start, goal) else from_warehouse[start] + from_warehouse[goal]
