"""The sixty customers of the demo company. All of them are invented, and so are their addresses, phones and dogs."""

from dataclasses import dataclass, field

FAMILY, COMPANY, SCHOOL, PLANNER = "family", "company", "school", "planner"


@dataclass(frozen=True, slots=True)
class Person:
    name: str
    town: str
    address: str
    kind: str = FAMILY
    company: str = ""
    # What stands in the titles of their events, for example "Okafor" or "Northlight"
    short: str = ""
    place: dict[str, str] = field(default_factory=dict)
    note: str = ""
    language: str = "en"

    @property
    def email(self) -> str:
        plain = self.name.lower().translate(str.maketrans("áéíóúñçãõøöüäåłęąćńśźżç", "aeiouncaooouaaleacnszzc"))
        return ".".join("".join(letter for letter in word if letter.isalnum() or letter == "-") for word in plain.split()) + "@example.com"

    @property
    def title(self) -> str:
        return self.short or self.name.split()[-1]

    @property
    def phone(self) -> str:
        """Numbers with 555-01 are reserved for invented people. Those from 42 to 49 belong to our own team."""
        area = {"la-jolla": 858, "coronado": 619, "chula-vista": 619}.get(self.town, 760)
        return f"({area}) 555-01{50 + PEOPLE.index(self) % 50 if PEOPLE.index(self) >= 30 else 11 + PEOPLE.index(self)}"


# The visitor of the demo sees the portal through her eyes.
ANA = Person(
    "Ana Solís", "encinitas", "418 Larkspur Court, Encinitas", place={
        "gate": "Side gate, 38 inches wide", "slope": "The lawn is flat", "power": "Two sockets at the garage", "parking": "The truck can stand in the driveway",
        "note": "The dog is called Biscuit. He is friendly and very interested in ropes.",
    },
)  # fmt: skip

LONG_NAME = Person(
    "Maximiliana Alexandrowicz-Featherstonehaugh", "escondido", "20914 Old Avocado Packing House Road, Building C, Escondido", SCHOOL,
    "Assumption Parish Hall Restoration and Community Garden Committee of Eastern Escondido", "Parish hall",
    {"gate": "Double gate, 12 ft wide", "power": "In the hall", "parking": "Behind the packing house", "note": "Please ask for Father Dominic if nobody answers."},
)  # fmt: skip

# Fills in the forms for visitors who do not want to type. Nobody in the demo company has this name.
EXAMPLE = {"name": "Paloma Quintero", "email": "paloma.quintero@example.com", "phone": "(619) 555-0117", "street": "1840 Kite Tail Lane"}
EXAMPLE_PLACE = {"gate": "Side gate, 4 ft wide", "slope": "Flat lawn", "power": "Two sockets beside the kitchen door", "parking": "Driveway"}

PEOPLE = [
    ANA,
    LONG_NAME,
    Person("Noor Haddad", "encinitas", "77 Tern Lane, Encinitas", place={"gate": "Garden gate, 4 ft wide", "power": "Kitchen wall"}),
    Person("Grace Okafor", "chula-vista", "1206 Paloma Verde Street, Chula Vista", place={"steps": "Three steps to the yard", "parking": "In front of the house"}),
    Person("Daniel Kim-Reyes", "la-jolla", "9 Upper Terrace Way, La Jolla", place={"steps": "22 steps down to the garden", "gate": "36 inches", "parking": "Street only, before 10 am"}),
    Person("Priscilla Vance", "coronado", "640 Heron Row, Coronado", place={"power": "Behind the pool house", "note": "Please do not step on the roses."}),
    Person("Tobias Lindqvist", "carlsbad", "31 Pebble Garden Drive, Carlsbad", place={"gate": "5 ft", "slope": "Falls about 1 ft to the west"}),
    Person("Mei-Ling Zhao", "carlsbad", "2280 Windmill Crescent, Carlsbad", place={"parking": "Guest parking 4 and 5"}),
    Person("Rafael Quintero", "chula-vista", "519 Mariposa Bend, Chula Vista", place={"gate": "Side gate, 3 ft"}, language="es"),
    Person("Aaliyah Brooks", "escondido", "8040 Lemon Hill Road, Escondido", place={"slope": "The upper lawn is level, the lower one is not", "power": "Barn"}),
    Person("Hannah Goldfarb", "la-jolla", "415 Cormorant Street, La Jolla", place={"steps": "Six steps", "parking": "Driveway"}),
    Person("Samir Chaudhry", "chula-vista", "2003 Otay Orchard Avenue, Chula Vista", place={"parking": "Two trucks fit in the driveway"}),
    Person("Linh Tran", "encinitas", "1108 Fog Signal Road, Encinitas", place={"gate": "Wide gate from the alley"}),
    Person("Connor McAllister", "ramona", "27700 Dry Creek Ranch Road, Ramona", place={"parking": "In front of the barn", "power": "Barn, 50 ft away", "note": "Close the horse gate, always."}),
    Person("Yuki Tanabe", "carlsbad", "864 Sea Thrift Lane, Carlsbad", place={"gate": "40 inches"}),
    Person("Esperanza Villalobos", "chula-vista", "77 Calle Limonero, Chula Vista", place={"note": "My son speaks English, he is home after 3 pm."}, language="es"),
    Person("Oluwaseun Adeyemi", "escondido", "3315 Granite Orchard Lane, Escondido", place={"power": "Garage", "slope": "Flat"}),
    Person("Katarzyna Wójcik", "encinitas", "259 Juniper Steps, Encinitas", place={"steps": "Nine steps up"}),
    Person("Malia Kahale", "coronado", "1822 Second Tide Street, Coronado", place={"parking": "Alley behind the house"}),
    Person("Dmitri Sokolov", "ramona", "1450 Hawk Rest Lane, Ramona", place={"note": "The last half mile is gravel."}),
    Person("Fatima Rahimi", "la-jolla", "2716 Glass Bottle Lane, La Jolla", place={"gate": "Garage side, 4 ft"}),
    Person("Jerome Baptiste", "chula-vista", "904 Bay Laurel Court, Chula Vista"),
    Person("Ingunn Halvorsen", "julian", "5120 Cider Press Road, Julian", place={"power": "None. We need the generator.", "slope": "Falls 2 ft over 60 ft", "note": "No phone signal behind the hill."}),
    Person("Leilani Santos", "chula-vista", "338 Paseo de la Brisa, Chula Vista", place={"steps": "None"}),
    Person("Arjun Mehta", "carlsbad", "71 Driftwood Quay, Carlsbad", place={"gate": "42 inches"}),
    Person("Beatriz Carvalho", "escondido", "615 Vineyard Row, Escondido", place={"parking": "Second driveway"}),
    Person("Theodore Whitcomb", "la-jolla", "1200 Lookout Stair, La Jolla", place={"steps": "31 steps, sorry", "parking": "Ring the bell, I open the garage"}),
    Person("Selam Tesfaye", "encinitas", "940 Poppy Field Way, Encinitas", place={"gate": "Double gate"}),
    Person("Nizhoni Begay", "julian", "48 Whispering Oak Trail, Julian", place={"power": "Cabin", "note": "Bring the long stakes, the soil is soft after rain."}),
    Person("Carmen Ibarra", "chula-vista", "1631 Avenida del Faro, Chula Vista", language="es"),
    Person("Ibrahim Sesay", "coronado", "2208 Lantern Buoy Avenue, Coronado", place={"gate": "Garden door, 34 inches", "parking": "Two spaces, I block them with chairs"}),
    Person("Marcus Ellery", "carlsbad", "6100 Turbine Court, Carlsbad", COMPANY, "Northlight Robotics", "Northlight", {"parking": "Loading zone B", "power": "20 amps at the back door"}),
    Person("Rosalind Achterberg", "la-jolla", "7755 Coast Range Drive, La Jolla", COMPANY, "Tern and Tide Dental", "Tern and Tide", {"parking": "Lower deck"}),
    Person("Julian Farrow", "encinitas", "300 Second Wave Street, Encinitas", COMPANY, "Cedar and Salt Architects", "Cedar and Salt", {"note": "We like straight lines. You will see."}),
    Person("Denise Kowalczyk", "chula-vista", "1500 Bayfront Terrace, Chula Vista", COMPANY, "Harborline Insurance Partners", "Harborline", {"parking": "Lot 2"}),
    Person("Winston Achebe", "escondido", "410 Grand Orchard Avenue, Escondido", COMPANY, "Old Orchard Credit Union", "Old Orchard", {"power": "Reception"}),
    Person("Paige Romero", "ramona", "980 Vet Clinic Road, Ramona", COMPANY, "Quail Run Veterinary Clinic", "Quail Run", {"note": "There may be a goat."}),
    Person("Vikram Desai", "carlsbad", "2475 Sunpanel Way, Carlsbad", COMPANY, "Bluejay Solar", "Bluejay", {"parking": "Gate code comes the day before", "power": "Plenty"}),
    Person("Odette Fontaine", "coronado", "118 Ferry Bell Lane, Coronado", COMPANY, "Paper Lantern Books", "Paper Lantern", {"gate": "Through the shop, 3 ft"}),
    Person("Gus Petrakis", "encinitas", "56 Roaster Alley, Encinitas", COMPANY, "Kettle and Crane Coffee", "Kettle and Crane", {"parking": "Alley, before 9 am"}),
    Person("Marguerite Dubois", "julian", "2900 Apple Barn Road, Julian", COMPANY, "Three Oaks Cider", "Three Oaks", {"slope": "The meadow falls to the south", "power": "Press house"}),
    Person("Colin Baxter", "la-jolla", "830 Shoreline Medical Row, La Jolla", COMPANY, "Sandpiper Physical Therapy", "Sandpiper", {"steps": "Ramp at the side"}),
    Person("Tamsin Okonkwo", "carlsbad", "17 Cursor Court, Carlsbad", COMPANY, "Fieldnote Software", "Fieldnote", {"parking": "Visitor lot"}),
    Person("Hector Zamora", "ramona", "11400 Nursery Trail, Ramona", COMPANY, "Lindero Landscape Supply", "Lindero", {"parking": "Anywhere, it is gravel", "power": "Office trailer"}),
    Person("Bridget Nolan", "coronado", "9 Alder Street, Coronado", COMPANY, "Alder Street Bakery", "Alder Street", {"note": "Come hungry."}),
    Person("Renata Fuentes", "escondido", "2100 Quail Hollow Lane, Escondido", SCHOOL, "Quail Hollow Elementary School", "Quail Hollow", {"gate": "Bus gate, 14 ft", "parking": "On the playground, with a teacher in front"}),
    Person("Howard Lindgren", "chula-vista", "655 Manzanita Hill Road, Chula Vista", SCHOOL, "Manzanita Hill Middle School", "Manzanita Hill", {"power": "Gym"}),
    Person("Clara Benítez", "la-jolla", "44 Rehearsal Lane, La Jolla", SCHOOL, "Harbor Lights Youth Orchestra", "Harbor Lights", {"steps": "Four steps to the stage door"}),
    Person("Amos Tilden", "julian", "77 Orchard Loop, Julian", SCHOOL, "Julian Apple Growers Club", "Apple Growers", {"slope": "Meadow, falls 1 ft", "power": "None"}),
    Person("Victoria Seabrook", "coronado", "1 Boathouse Row, Coronado", SCHOOL, "Coronado Rowing Parents", "Rowing Parents", {"parking": "Boat trailer lot"}),
    Person("Ezekiel Moss", "chula-vista", "310 Seed Library Street, Chula Vista", SCHOOL, "South Bay Garden Society", "Garden Society", {"note": "Please keep the truck off the beds."}),
    Person("Ruth Ann Kessler", "ramona", "500 Fairground Road, Ramona", SCHOOL, "Ramona Valley Community Fair", "Community Fair", {"gate": "Fair gate, 20 ft", "power": "Four boxes along the fence"}),
    Person("Delphine Marchetti", "la-jolla", "1010 Marigold Walk, La Jolla", PLANNER, "Marigold and Pine Events", "", {"note": "Call me, not the couple."}),
    Person("Owen Castellanos", "encinitas", "25 Ninth Table Lane, Encinitas", PLANNER, "Table Nine Planning", "", {"parking": "I will wave"}),
    Person("Harriet Lowe", "coronado", "402 Saltwater Mews, Coronado", PLANNER, "Saltwater Weddings", ""),
    Person("Imani Fletcher", "escondido", "188 Good Weather Drive, Escondido", PLANNER, "Good Weather Events", "", {"note": "If it rains, I have plan B in writing."}),
    Person("Sofia Andrade", "carlsbad", "73 Thread Street, Carlsbad", PLANNER, "Plum and Thread", ""),
    Person("Lucas Brandt", "encinitas", "600 First Dance Avenue, Encinitas", PLANNER, "First Dance Planning", ""),
    Person("Wren Nakagawa", "ramona", "14 Long Table Road, Ramona", PLANNER, "Long Table Company", "", {"power": "I bring my own boxes"}),
    Person("Abigail Stone", "chula-vista", "290 Sunday Best Lane, Chula Vista", PLANNER, "Sunday Best Events", ""),
]  # fmt: skip

COUPLES = [
    "Rosa and Elliot", "Mina and Jay", "Tessa and Marcus", "June and Farid", "Imogen and Paul", "Sasha and Wells", "Nadia and Theo", "Camila and Ben", "Ayo and Claire",
    "Lucía and Mateo", "Ines and Hugo", "Freya and Sam", "Dalia and Omar", "Willa and Reid", "Keiko and Alan", "Zora and Miles", "Petra and Luis", "Anika and Dev",
    "Marta and Cole", "Bea and Rory", "Soraya and Finn", "Hazel and Tom", "Lotte and Ravi", "Ivy and George",
]  # fmt: skip
FIRST_NAMES = ["Rosa", "Theo", "Grandma Ines", "Uncle Bao", "Nadia", "Walter", "Pilar", "Kofi", "Greta", "Abuela Marta", "Sam", "Mirela", "Otis", "Hana"]
