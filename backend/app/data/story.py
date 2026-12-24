"""What has happened in the demo company before today.

The special orders are written here by hand, and services/story.py fills the months around them with usual ones. Days are
counted from today, so the story fits every day of the year, and the same day always gives the same story.
"""

from dataclasses import dataclass, field
from typing import Any

from app.data.people import ANA, LONG_NAME, PEOPLE, Person

FRIDAY, SATURDAY, SUNDAY = 4, 5, 6


@dataclass(frozen=True, slots=True)
class Turn:
    """Something that happens to an order besides booking, paying, bringing and taking back."""

    day: int  # counted from today
    do: str
    text: str = ""
    facts: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Case:
    key: str
    person: Person
    kind: str
    guests: int
    day: int  # the event, counted from today
    booked: int  # so many days ago
    title: str
    on: int | None = None  # the event is on the first such weekday from `day` on
    answers: dict[str, Any] = field(default_factory=dict)
    place: dict[str, Any] = field(default_factory=dict)
    town: str = ""
    address: str = ""
    by_office: bool = False  # it begins with a quote
    discount: tuple[int, str] = (0, "")
    # Where the usual way ends: "quote", "held", "unpaid", "too late", "rest open", "not counted"
    ends: str = ""
    truck: str = ""
    # What does not come back in order: item code, missing pieces, damaged pieces, what the warehouse writes about it
    returned: tuple[str, int, int, str] | None = None
    turns: tuple[Turn, ...] = ()
    minute: int = 0  # when it was booked, only where the exact moment matters


def who(name: str) -> Person:
    return next(person for person in PEOPLE if person.name == name)


FURNITURE = {"options": {"set_up_furniture": True}}

# ---------------------------------------------------------------- the days around today

AROUND_TODAY = [
    Case("pickup today", who("Gus Petrakis"), "conference-lunch", 60, -1, 41, "Roasters’ lunch at Kettle and Crane", answers={"ground": "concrete"},
         by_office=True, place={"pickup_part": "afternoon"}, truck="Crease", turns=(
             Turn(-12, "message", "Our alley is blocked by deliveries until 9. Can you come later?"),
             Turn(-12, "answer", "We come at 9:30 then. Dele knows the alley, he buys his coffee there."),
         )),
    Case("delivery today", who("Grace Okafor"), "backyard-birthday", 48, 1, 38, "Theo turns 40", answers=FURNITURE, truck="Crease", turns=(
        Turn(-9, "message", "My brother is setting up his grill on the evening before. Where should it stand?"),
        Turn(-9, "answer", "At least 10 ft away from the tent, please. The left corner of the yard is a good place, the wind comes from there."),
        Turn(-1, "load"),
    )),
    Case("second delivery today", who("Marcus Ellery"), "company-picnic", 110, 1, 63, "Northlight team picnic", answers={"ground": "asphalt"} | FURNITURE,
         place={"delivery_part": "afternoon", "pickup_part": "afternoon"}, truck="Pleat", by_office=True),
    Case("in use today", who("Ezekiel Moss"), "school-festival", 130, 0, 52, "Plant fair of the Garden Society", by_office=True,
         discount=(10, "Garden club, third event with us"), truck="Pleat", turns=(
             Turn(-1, "problem", "One leg of the stage is bent. It stands on a wooden block now and does not wobble. Please bring a new leg with the pickup.",
                  {"kind": "broken"}),
         )),
    Case("tomorrow", who("Odette Fontaine"), "conference-lunch", 36, 2, 27, "Paper Lantern reading night", answers={"cover": "hall"},
         place={"delivery_part": "afternoon"}, truck="Pleat"),
    Case("long day", who("Marguerite Dubois"), "evening-gala", 80, 3, 71, "Cider cellar supper", truck="Crease", by_office=True, turns=(
        Turn(-20, "message", "The meadow is steep at the lower end. Will the tables stand straight?"),
        Turn(-20, "answer", "We build at the upper end and level the floor up to 2 ft. Please mow the grass two days before."),
    )),
    Case("rain", who("Hannah Goldfarb"), "garden-wedding", 90, 5, 96, "Wedding of Mina and Jay", answers={"ground": "grass"}, truck="Crease", turns=(
        Turn(-1, "message", "The forecast says rain in the afternoon. Can we close the tent?"),
        Turn(-1, "walls", "Rain is forecast, so three sides of the tent get walls"),
        Turn(-1, "answer", "Yes. Three sides get walls, and the side to the garden stays open. The new plan is in your documents."),
        Turn(-1, "sign"),
        Turn(-1, "pay"),
    )),
    Case("no truck", who("Fatima Rahimi"), "backyard-birthday", 44, 5, 12, "Nadia turns 16", truck="none"),
    Case("overdue", who("Winston Achebe"), "conference-lunch", 80, 6, 58, "Members’ lunch of Old Orchard", by_office=True, ends="rest open", truck="Pleat",
         turns=(
             Turn(-1, "remind"),
         )),
    Case("small one", who("Yuki Tanabe"), "backyard-birthday", 28, 7, 20, "Aunt Emi turns 60", answers={"cover": "sky"}, truck="Gusset"),
    Case("not counted", who("Colin Baxter"), "company-picnic", 50, -3, 33, "Open house at Sandpiper", ends="not counted",
         returned=("chair-folding", 3, 0, ""), truck="Gusset"),
    Case("counted", who("Dmitri Sokolov"), "evening-gala", 70, -5, 66, "Fifty years on Hawk Rest Lane", answers={"ground": "gravel"}),
    Case("sees it differently", who("Tobias Lindqvist"), "backyard-birthday", 64, -7, 48, "Greta turns 70", returned=(
        "table-long-8", 0, 1, "Deep scratch over the whole top"), turns=(
            Turn(-4, "ask", "Deep scratch over the whole top", {"amount": "38.00", "days": 4}),
            Turn(-2, "reply", "The scratch was there before. You can see it in your own photo from the delivery, at the left table.", {"agrees": False}),
        )),
    Case("no answer", who("Julian Farrow"), "conference-lunch", 56, -9, 44, "Studio lunch of Cedar and Salt", returned=(
        "cloth-round-120", 0, 2, "Candle wax, does not wash out"), turns=(Turn(-6, "ask", "Candle wax, does not wash out", {"amount": "36.00", "days": 0}),)),
]  # fmt: skip

# ---------------------------------------------------------------- further away

FURTHER_AWAY = [
    Case("damaged return", who("Linh Tran"), "garden-wedding", 96, -19, 118, "Wedding of Tessa and Marcus", on=SATURDAY, answers={"style": "full"},
         returned=("chair-chiavari", 2, 0, "Two chairs did not come back"), turns=(
             Turn(-10, "ask", "Two chairs did not come back", {"amount": "118.00", "days": 0}),
             Turn(-9, "reply", "Sorry! They are still at my uncle’s house, and he will not give them back. Please put them on the bill.", {"agrees": True}),
             Turn(-9, "charge"),
             Turn(-8, "pay"),
             Turn(-8, "close"),
         )),
    Case("Ana’s first event", ANA, "backyard-birthday", 36, -76, 104, "Grandma Ines turns 80", on=SUNDAY, turns=(
        Turn(-84, "message", "Is the tent high enough for a piñata?"),
        Turn(-84, "answer", "At the ridge it is 14 ft high. Hang it on the tree all the same, please. The tent is only paper brave."),
    )),
    Case("Ana’s wedding", ANA, "garden-wedding", 110, 37, 61, "Wedding of Ana and Mateo", on=SATURDAY, turns=(
        Turn(-33, "message", "We have ten more guests than planned. Is there still room?"),
        Turn(-33, "answer", "There is. Open your event, press “Change the plan” and say 120. Then we look at it together."),
        Turn(-33, "wish", "Ten more guests, please. And could the dance floor stay as large as it is?", {"guests": 120}),
        Turn(-32, "yes", "Of course. One table more, and the dance floor stays. Please sign the new version."),
        Turn(-31, "sign"),
        Turn(-6, "message", "Biscuit, our dog, will be there when you deliver. He likes ropes a bit too much."),
        Turn(-6, "answer", "Good to know. Marisol brings a rope just for him."),
    )),
    Case("long name", LONG_NAME, "school-festival", 170, 13, 57, "Garden supper of the Assumption Parish Hall Restoration and Community Garden", by_office=True,
         discount=(10, "Parish and garden club"), turns=(
             Turn(-17, "message", "Would you please write the full name of our committee on the invoice? The treasurer insists on it."),
             Turn(-17, "answer", "It is there, all of it. We had to use a smaller font."),
         )),
    Case("three versions", who("Renata Fuentes"), "school-festival", 220, 29, 74, "Quail Hollow school festival", on=FRIDAY, by_office=True,
         discount=(12, "School, and the bus gate saves us an hour"), turns=(
             Turn(-28, "change", "Two more classes take part", {"guests": 270}),
             Turn(-27, "sign"),
             Turn(-3, "change", "The kindergarten celebrates on its own", {"guests": 255}),
             Turn(-3, "answer", "The plan for 255 is in your documents now. Please sign it, then the crew works with the new list."),
         )),
    Case("cancelled", who("Katarzyna Wójcik"), "garden-wedding", 80, 53, 47, "Wedding of Petra and Luis", on=SATURDAY, turns=(
        Turn(-9, "cancel", "We are getting married in Kraków instead."),
    )),
    Case("cancelled late", who("Jerome Baptiste"), "backyard-birthday", 40, -11, 60, "Otis turns 5", turns=(
        Turn(-32, "cancel", "Otis has the chicken pox."),
    )),
    Case("wish", who("Malia Kahale"), "garden-wedding", 100, 46, 39, "Wedding of Keiko and Alan", on=SATURDAY, turns=(
        Turn(-2, "wish", "My aunt has invited half of the island. Can we make it 124 guests?", {"guests": 124}),
    )),
    Case("paid late", who("Arjun Mehta"), "backyard-birthday", 54, -31, 63, "Hana turns 1", on=SATURDAY, ends="paid late"),
    Case("held", who("Clara Benítez"), "evening-gala", 120, 61, 6, "Harbor Lights benefit concert", on=FRIDAY, by_office=True, ends="held",
         discount=(10, "Youth orchestra"), turns=(
             Turn(-1, "hold", "The board votes on Thursday", {"days": 5}),
         )),
    Case("gone once", who("Selam Tesfaye"), "garden-wedding", 90, 88, 16, "Wedding of Ayo and Claire", on=SATURDAY, ends="unpaid"),
    Case("gone twice", who("Beatriz Carvalho"), "backyard-birthday", 32, 25, 7, "Pilar turns 30", ends="unpaid"),
    Case("question about roses", who("Priscilla Vance"), "garden-wedding", 72, 29, 45, "Wedding of Bea and Rory", on=SUNDAY, turns=(
        Turn(-1, "message", "The roses along the left fence are my grandmother’s. Can the crew carry everything along the right side?"),
    )),
    Case("question about the tide", who("Victoria Seabrook"), "school-festival", 140, 18, 40, "Regatta of the Rowing Parents", on=SUNDAY, by_office=True,
         discount=(8, "Parents’ club"), turns=(
             Turn(-1, "message", "High tide is at 9:40 on that day. The lower lawn will be wet until 11. Is that a problem for the tent?"),
         )),
]  # fmt: skip

# On these Saturdays large tents are rare. The first one also has the order that was paid too late.
FULL_SATURDAY = [
    Case("full 1", who("Delphine Marchetti"), "garden-wedding", 150, 20, 88, "Wedding of Rosa and Elliot", on=SATURDAY, answers={"style": "full"}, town="escondido",
         address="1200 Packing Shed Road, Escondido"),
    Case("full 2", who("Rosalind Achterberg"), "evening-gala", 76, 20, 80, "Tern and Tide staff evening", on=SATURDAY, answers={"style": "full"}, by_office=True),
    Case("full 3", who("Owen Castellanos"), "garden-wedding", 60, 20, 59, "Wedding of Imogen and Paul", on=SATURDAY, answers={"style": "full"}, town="ramona",
         address="8 Hayloft Lane, Ramona"),
    Case("paid too late", who("Samir Chaudhry"), "garden-wedding", 120, 20, 4, "Wedding of Nadia and Theo", on=SATURDAY, ends="too late", minute=610),
    Case("was faster", who("Connor McAllister"), "company-picnic", 160, 20, 4, "Ranch supper at Dry Creek", on=SATURDAY, answers={"ground": "gravel"},
         minute=662),
]  # fmt: skip


def full_saturday(key: str, day: int, people: tuple[str, str, str, str], booked: int) -> list[Case]:
    """Four large events that take the two tents of 40 by 60 and the two of 40 by 80 ft."""
    a, b, c, d = (who(name) for name in people)
    return [
        Case(f"{key} 1", a, "garden-wedding", 180, day, booked + 24, "Wedding of Camila and Ben", on=SATURDAY, answers={"style": "full"}, town="encinitas",
             address="400 Bluff Garden Road, Encinitas"),
        Case(f"{key} 2", b, "company-picnic", 230, day, booked + 17, f"{b.title} garden party", on=SATURDAY, by_office=True),
        Case(f"{key} 3", c, "evening-gala", 110, day, booked + 8, f"{c.title} anniversary dinner", on=SATURDAY, by_office=True),
        Case(f"{key} 4", d, "school-festival", 270, day, booked, f"{d.title} festival", on=SATURDAY, by_office=True, discount=(10, "School")),
    ]  # fmt: skip


# ---------------------------------------------------------------- quotes that nobody has answered yet

QUOTES = [
    Case("quote 1", who("Tamsin Okonkwo"), "company-picnic", 90, 41, 2, "Fieldnote family day", by_office=True, ends="quote"),
    Case("quote 2", who("Imani Fletcher"), "garden-wedding", 140, 109, 3, "Wedding of Soraya and Finn", on=SATURDAY, by_office=True, ends="quote",
         discount=(5, "Planner price"), town="julian", address="19 Upper Orchard Gate, Julian"),
    Case("quote 3", who("Bridget Nolan"), "conference-lunch", 48, 29, 5, "Bakers’ breakfast", by_office=True, ends="quote"),
    Case("quote 4", who("Vikram Desai"), "evening-gala", 180, 72, 8, "Bluejay switch-on party", on=FRIDAY, by_office=True, ends="quote"),
    Case("quote 5", who("Harriet Lowe"), "garden-wedding", 60, 95, 11, "Wedding of Ivy and George", on=SUNDAY, by_office=True, ends="quote",
         discount=(5, "Planner price")),
    Case("quote 6", who("Carmen Ibarra"), "backyard-birthday", 60, 47, 4, "Don Ernesto turns 70", on=SATURDAY, by_office=True, ends="quote"),
    Case("old quote", who("Hector Zamora"), "company-picnic", 70, 36, 23, "Lindero customer day", by_office=True, ends="quote"),
    Case("older quote", who("Howard Lindgren"), "school-festival", 200, 58, 31, "Manzanita Hill science fair", on=FRIDAY, by_office=True, ends="quote",
         discount=(10, "School")),
]  # fmt: skip

# ---------------------------------------------------------------- words for the usual orders

VENUES = {
    "la-jolla": ("300 Tide Pool Terrace, La Jolla", "88 Upper Cove Walk, La Jolla"),
    "encinitas": ("400 Bluff Garden Road, Encinitas", "12 Flower Field Lane, Encinitas"),
    "carlsbad": ("2 Lagoon View Lawn, Carlsbad", "950 Strawberry Barn Road, Carlsbad"),
    "escondido": ("1200 Packing Shed Road, Escondido", "77 Lower Vineyard Gate, Escondido"),
    "ramona": ("8 Hayloft Lane, Ramona", "3100 Quarter Horse Way, Ramona"),
    "julian": ("19 Upper Orchard Gate, Julian", "640 Old Schoolhouse Road, Julian"),
    "coronado": ("5 Harbor Lawn, Coronado", "210 Boathouse Garden, Coronado"),
    "chula-vista": ("71 Bayside Pavilion, Chula Vista", "1400 Eucalyptus Terrace, Chula Vista"),
}

TALKS = [
    ("Can the truck come after 9? My neighbor works nights.", "Yes. I wrote it into the plan, and the crew closes the truck doors quietly."),
    ("Do we have to stack the chairs before you come back?", "No need. Just take the cloths off the tables and shake out the crumbs. We do the rest."),
    ("What happens if it rains?", "The roof keeps the rain out. If wind is forecast too, we call you the day before and talk about side walls."),
    ("The socket is in the garage. I leave the side door open for you.", "Thank you, that saves us the long cable."),
    ("Our gate code changes every week. I will send it on the morning of the delivery.", "Good. The crew has your number and waits at the gate."),
    ("Are the cloths ironed?", "They come folded from the laundry and hang out within an hour. For sharp creases use a steamer, not an iron."),
    ("Can my uncle drive his old car into the tent?", "Into it, no. Beside it, yes. Keep 20 ft between the engine and the fabric, please."),
    ("We found a box of napkins after you left.", "Keep it dry until Thursday. Marisol drives past you and takes it along."),
    ("How early can the caterer come?", "The buffet tables stand by noon on the day of the delivery. From then on the tent is yours."),
    ("My mother uses a wheelchair. Is the dance floor a problem?", "Its edge is less than an inch high. Her place at the table is marked on the plan, near the way out."),
    ("Is the generator loud?", "Like a lawn mower far away. We put it 20 ft from the tent, behind the hedge."),
    ("Our lawn was watered this morning. Is that bad?", "Not for one morning. But please leave the sprinklers off now until we have left."),
]  # fmt: skip

DISCOUNTS = [(5, "Planner price"), (10, "School"), (8, "Second event this year"), (6, "Quiet weekday"), (12, "Large order in a quiet month")]
CANCEL_REASONS = ["We celebrate at my sister’s house instead.", "The date does not work for the band.", "Our company moves on that weekend."]
AGES = (1, 5, 10, 16, 18, 21, 30, 40, 50, 60, 70, 80)
# The names of usual company and school events, by kind
NAMES = {
    "company-picnic": ("{} team picnic", "{} family day", "Open air day at {}", "{} thank-you barbecue"),
    "conference-lunch": ("{} partner lunch", "Lunch talks at {}", "{} training day", "Workshop lunch at {}"),
    "evening-gala": ("{} evening gala", "{} donor dinner", "{} anniversary dinner"),
    "school-festival": ("{} school festival", "Community day at {}", "{} street fair", "Open day at {}"),
}
