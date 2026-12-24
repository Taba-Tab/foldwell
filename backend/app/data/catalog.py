"""The eight groups and 46 items of Foldwell, with sizes, weights and prices.

Prices were compared with public price lists and then set by hand. See docs/planning-rules.md.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class GroupFact:
    code: str
    slug: str
    name: str
    summary: str


@dataclass(frozen=True, slots=True)
class ItemFact:
    code: str
    group: str
    name: str
    price: str
    owned: int
    size: str
    box: tuple[float, float, float]  # width, depth and height in feet when it stands
    weight: float
    volume: float  # cubic feet in the truck
    minutes: float  # work for one person
    summary: str
    included: str = ""
    cleaning: int = 1
    setup: str = "0"  # price for setting it up, for tables and chairs
    guests: float | None = None
    need: str = ""
    instead: list[str] = field(default_factory=list)

    @property
    def replace(self) -> int:
        """Price of a new one, in whole dollars. Small things pay for themselves after ten rentals, tents after four."""
        return round(float(self.price) * (4 if self.group == "tents" and self.code != "side-wall" else 6 if float(self.price) > 60 else 10))

    @property
    def slug(self) -> str:
        return self.name.lower().replace(" by ", "-by-").replace(",", "").replace(" ", "-").replace("--", "-")


GROUPS = [
    GroupFact("tents", "tents", "Tents", "Frame tents in nine sizes, without a pole in the middle. We put them up and take them down."),
    GroupFact("tables", "tables", "Tables", "Round, long and high tables. They come clean, and they fold flat."),
    GroupFact("chairs", "chairs-and-sofas", "Chairs and sofas", "From the plain folding chair to the sofa corner for people who have danced enough."),
    GroupFact("linens", "linens", "Linens", "Cloths, runners and napkins, washed and ironed. Send them back with crumbs, that is fine."),
    GroupFact("floors", "floors-and-stages", "Floors and stages", "A level floor on uneven grass, and a stage that does not wobble."),
    GroupFact("lights", "lights-and-power", "Lights and power", "Light strings, lanterns and enough power for the band."),
    GroupFact("bar", "bar-and-buffet", "Bar and buffet", "Counters, tubs and warmers. The food and the drinks are up to you."),
    GroupFact("climate", "heaters-and-shade", "Heaters and shade", "Shade at two in the afternoon, warmth at ten in the evening."),
]


def tent(width: int, length: int, price: str, owned: int, weight: float, volume: float, minutes: float, guests: int, instead: list[str]) -> ItemFact:
    tables = guests // 8
    return ItemFact(
        f"tent-{width}x{length}",
        "tents",
        f"Tent {width} by {length} ft",
        price,
        owned,
        f"{width} × {length} ft, {width * length:,} sq ft",
        (length, width, {20: 12.5, 30: 14.5, 40: 16.5}[width]),
        weight,
        volume,
        minutes,
        f"A striped frame tent for up to {guests} seated guests at {tables} round {'table' if tables == 1 else 'tables'}. No pole in the middle.",
        "Frame, roof, stakes and ropes, setting up and taking down",
        cleaning=2,
        guests=guests,
        need=f"With comfortable distances {guests} guests sit in it. If you sit closer, more fit.",
        instead=instead,
    )


ITEMS = [
    tent(20, 20, "460", 6, 340, 30, 70, 8, ["tent-20x30"]),
    tent(20, 30, "640", 4, 470, 40, 95, 16, ["tent-30x30", "tent-20x40"]),
    tent(20, 40, "790", 4, 600, 50, 120, 24, ["tent-30x30"]),
    tent(30, 30, "880", 4, 760, 65, 140, 32, ["tent-30x45", "tent-40x40"]),
    tent(30, 45, "1220", 3, 1080, 90, 190, 48, ["tent-40x40", "tent-30x60"]),
    tent(30, 60, "1520", 3, 1390, 115, 240, 80, ["tent-40x60"]),
    tent(40, 40, "1390", 3, 1420, 120, 220, 72, ["tent-30x60", "tent-40x60"]),
    tent(40, 60, "1900", 2, 2080, 170, 300, 120, ["tent-40x80"]),
    tent(40, 80, "2480", 2, 2700, 220, 380, 144, ["tent-40x60"]),
    ItemFact(
        "side-wall", "tents", "Side wall, 20 ft", "38", 48, "20 ft wide, 8 ft high", (20, 0.3, 8), 22, 1.2, 5,
        "White wall with a hem that keeps wind and rain outside. Take them for the side the weather comes from.",
        "Hooks and ground pegs", cleaning=2, need="A 40 by 60 ft tent needs 10 pieces to close all four sides.",
    ),
    ItemFact(
        "table-round-60", "tables", "Round table 60 inch", "13", 90, "60 in across, 30 in high", (5, 5, 2.5), 48, 5.5, 2,
        "The table for a long dinner. Eight people see each other and still hear each other.",
        setup="2.50", guests=8, need="One for 8 guests. Ten can sit at it if they like each other.", instead=["table-long-8", "table-round-48"],
    ),
    ItemFact(
        "table-round-48", "tables", "Round table 48 inch", "11", 24, "48 in across, 30 in high", (4, 4, 2.5), 36, 3.7, 2,
        "A smaller round table for the cake, the gifts or six children.", setup="2.50", guests=6, need="One for 6 guests, or one for the cake.",
        instead=["table-round-60"],
    ),
    ItemFact(
        "table-long-8", "tables", "Long table 8 ft", "11", 84, "96 × 30 in, 30 in high", (8, 2.5, 2.5), 46, 4.6, 2,
        "Put them end to end and get one long table for everybody. Also good for homework and pottery.",
        setup="2.50", guests=8, need="One for 8 guests, four on each side.", instead=["table-round-60", "table-long-6"],
    ),
    ItemFact(
        "table-long-6", "tables", "Long table 6 ft", "10", 24, "72 × 30 in, 30 in high", (6, 2.5, 2.5), 36, 3.5, 2,
        "The helper: for gifts, for the DJ, for name tags.", setup="2.50", guests=6, need="One for 6 guests, three on each side.", instead=["table-long-8"],
    ),
    ItemFact(
        "table-cocktail", "tables", "High table 30 inch", "12", 64, "30 in across, 42 in high", (2.5, 2.5, 3.5), 30, 3, 2,
        "A place for six glasses and one good conversation.", setup="2", guests=6, need="One for 6 standing guests, or one for 30 guests who also have a seat.",
    ),
    ItemFact(
        "chair-resin", "chairs", "White resin chair", "4", 600, "17 in wide, padded seat", (1.5, 1.6, 2.7), 10, 1.2, 0.4,
        "The white folding chair with the soft seat. It goes with everything and survives a rain shower.",
        setup="1", guests=1, need="One for each guest, and a few more. Somebody always brings a cousin.", instead=["chair-folding", "chair-chiavari"],
    ),
    ItemFact(
        "chair-chiavari", "chairs", "Wooden chiavari chair", "9", 400, "16 in wide, with cushion", (1.4, 1.5, 3), 10, 2.2, 0.4,
        "Slim, wooden and light. The chair for photos.", "Ivory cushion",
        setup="1", guests=1, need="One for each guest, and a few more.", instead=["chair-resin", "chair-folding"],
    ),
    ItemFact(
        "chair-folding", "chairs", "Folding chair", "2.50", 500, "18 in wide", (1.5, 1.6, 2.6), 8, 0.9, 0.3,
        "Plain, strong and quick. Good for rows in front of a stage.", setup="1", guests=1, need="One for each guest.", instead=["chair-resin"],
    ),
    ItemFact(
        "stool-bar", "chairs", "Bar stool", "7", 40, "30 in high", (1.3, 1.3, 2.5), 12, 3, 0.5,
        "For the guest who found the best place early.", setup="1", need="Three for each bar counter.",
    ),
    ItemFact(
        "sofa", "chairs", "Sofa for three", "145", 8, "72 × 36 in", (6, 3, 2.7), 110, 45, 6,
        "A real sofa, outside. People who sit down here stay until the last song.", cleaning=2, need="One sofa corner for 100 guests.",
    ),
    ItemFact(
        "armchair", "chairs", "Armchair", "75", 16, "36 × 36 in", (3, 3, 2.7), 55, 22, 3,
        "Two of them and a sofa make a corner.", cleaning=2, need="Two for each sofa.",
    ),
    ItemFact("table-coffee", "chairs", "Coffee table", "35", 8, "42 × 24 in", (3.5, 2, 1.4), 30, 7, 2, "Low, wooden, in front of the sofa.", need="One for each sofa."),
    ItemFact(
        "cloth-round-120", "linens", "Round cloth 120 inch", "19", 96, "120 in, reaches the ground", (5, 5, 2.5), 3, 0.15, 1,
        "Covers a 60 inch table down to the grass.", cleaning=3, need="One for each round table of 60 inches.",
    ),
    ItemFact(
        "cloth-long-8", "linens", "Long cloth 90 by 156 inch", "17", 90, "90 × 156 in, reaches the ground", (8, 2.5, 2.5), 3, 0.15, 1,
        "Covers an 8 ft table on all sides, with round corners.", cleaning=3, need="One for each long table of 8 ft.",
    ),
    ItemFact(
        "cloth-cocktail", "linens", "Stretch cover for a high table", "13", 64, "For 30 in tables", (2.5, 2.5, 3.5), 2, 0.1, 1,
        "Sits tight, does not flap in the wind.", cleaning=3, need="One for each high table.",
    ),
    ItemFact("runner", "linens", "Linen runner", "9", 40, "12 × 108 in", (8, 1, 2.5), 0.3, 0.02, 0.5, "A strip of linen for wooden tables that are too nice to cover.", cleaning=3, need="One for each long table."),
    ItemFact("napkin-set", "linens", "Napkins, set of 10", "9", 100, "20 × 20 in each", (1, 1, 0.2), 1, 0.05, 0.5, "Ten cotton napkins, folded.", cleaning=3, guests=8, need="One set for each table, so nobody asks for a second one."),
    ItemFact(
        "dance-panel", "floors", "Dance floor panel 4 by 4 ft", "30", 190, "4 × 4 ft", (4, 4, 0.2), 45, 2.7, 3,
        "Oak panels that lock into each other. They lie level, also on grass.", "Edge ramps, laying and taking up",
        guests=5, need="One for every 5 or 6 guests. Never more than half of them dance at the same time.",
    ),
    ItemFact(
        "stage-deck", "floors", "Stage deck 4 by 8 ft", "62", 36, "4 × 8 ft, 1 ft high", (8, 4, 1), 130, 14, 10,
        "Legs with screws, so the stage stands level where the ground does not.", "Legs, skirt and setting up", need="Six for a band of five, four for a speaker.",
    ),
    ItemFact("stage-steps", "floors", "Stage steps", "28", 5, "3 ft wide, two steps", (3, 2, 1), 45, 6, 4, "Two steps with a handrail.", "Setting up", need="One for each stage."),
    ItemFact("stage-backdrop", "floors", "Backdrop 8 ft", "46", 9, "8 × 9 ft", (8, 0.5, 9), 40, 4, 8, "A red wall behind the band. Also hides the parking lot.", "Setting up", need="Two for a stage of 24 ft."),
    ItemFact("access-ramp", "floors", "Access ramp 12 ft", "95", 3, "3 × 12 ft", (3, 12, 1), 150, 12, 10, "A gentle ramp for a stage of 1 ft. For wheelchairs, strollers and the piano.", "Setting up", need="One for a stage that everybody should reach."),
    ItemFact("string-50", "lights", "Light string 50 ft", "32", 48, "50 ft, 25 warm bulbs", (50, 0.2, 0.4), 8, 0.6, 9, "Warm bulbs on a black cable, safe in the rain.", need="Four for a dance floor of 24 by 16 ft."),
    ItemFact("light-post", "lights", "Light post 11 ft", "28", 28, "11 ft, with a heavy foot", (2, 2, 11), 48, 3, 6, "Holds a light string where no tree wants to.", need="Four for one dance floor."),
    ItemFact("lantern-set", "lights", "Tent lanterns, set of 3", "42", 24, "Three paper lanterns, 16 in", (2, 2, 2), 9, 4, 8, "Hang under the roof and make the whole tent glow.", need="One set for every 20 ft of tent."),
    ItemFact("uplight", "lights", "Uplight", "22", 40, "Battery, 10 hours", (0.7, 0.7, 0.8), 8, 0.5, 2, "Stands on the ground and lights the roof from below. No cable to trip over.", need="Two for every 20 ft of tent."),
    ItemFact("power-box", "lights", "Power box with cable", "35", 20, "Six sockets, 100 ft of cable", (1.5, 1, 1.5), 28, 1.5, 4, "Brings power from the house to the band, with a fuse of its own.", need="One for the music, one for the kitchen."),
    ItemFact("generator", "lights", "Quiet generator 6 kW", "165", 3, "5 × 3 ft", (5, 3, 3.2), 260, 24, 10, "For places without a socket. As loud as a conversation, 20 ft away from the tent.", "Fuel for 8 hours", need="One for music, lights and a coffee machine."),
    ItemFact("bar-counter", "bar", "Bar counter 6 ft", "95", 18, "6 × 2.5 ft, 42 in high", (6, 2.5, 3.5), 92, 20, 8, "Oak top, shelf below, folds flat.", need="One for 60 guests."),
    ItemFact("buffet-counter", "bar", "Buffet counter 8 ft", "24", 28, "8 × 2.5 ft, 36 in high", (8, 2.5, 3), 62, 7, 4, "A little higher than a table, so nobody bends down for the salad.", "White skirt", need="One for 40 guests."),
    ItemFact("chafing-dish", "bar", "Food warmer", "16", 84, "8 quarts, with lid", (2, 1.2, 1), 14, 1.8, 1, "Keeps the food warm for two hours. Two burners are inside the box.", "Two burners", cleaning=1, need="Three for each buffet counter."),
    ItemFact("drink-tub", "bar", "Drink tub", "14", 22, "18 gallons, steel", (2.2, 2.2, 1.6), 13, 3.5, 1, "Ice in, bottles in, done.", need="One for each bar counter."),
    ItemFact("heater", "climate", "Patio heater", "58", 16, "7.5 ft high, gas", (2, 2, 7.5), 46, 9, 5, "Warm for a circle of 15 ft. It stays outside and 10 ft away from every tent.", "Gas for 8 hours", need="Two for each group of high tables."),
    ItemFact("umbrella", "climate", "Umbrella 9 ft", "24", 26, "9 ft across, with a heavy foot", (9, 9, 8.5), 62, 4, 4, "Shade for one high table, with a foot that a gust does not move.", "Foot of 50 lb", need="One for each high table in the sun."),
    ItemFact("fan", "climate", "Standing fan", "36", 12, "30 in, quiet", (2.4, 2.4, 6), 42, 8, 2, "Moves the air under the roof on a day in Ramona.", need="Two for a tent of 40 by 60 ft."),
    ItemFact("shade-sail", "climate", "Shade sail 12 by 12 ft", "85", 8, "12 × 12 ft on four posts", (12, 12, 9), 74, 5, 25, "A light roof for the buffet or the sandbox.", "Four posts, setting up", cleaning=2, need="One for each buffet line in the sun."),
]  # fmt: skip

# Set up by our crew in any case, without an extra price
ALWAYS_SET_UP = {"tents", "floors", "lights", "climate", "bar"}
