"""The words that customers use, in English and Spanish, as patterns for plain text (small letters, no accents).

This file holds words only. What they mean for a value is decided in rules.py and wishes.py. To teach the simple rules a
new word, add it here.
"""

import re

from app.domain.planning.rules import Cover, EventKind
from app.domain.reading.text import A_PAIR, NUMBER

# ---------------------------------------------------------------- the two languages

SPANISH = set(
    """el la los las para una que de del y en con hola gracias personas boda somos por favor nuestra nuestro es quisiera queremos necesitamos
    buenas tardes dias mi se invitados cuanto cuesta fiesta tenemos tienen sillas mesas carpa""".split()
)
ENGLISH = set("the and for we our you is are have need with hello hi thanks please of to in on my i it people guests would".split())

# ---------------------------------------------------------------- kinds of events

_STAFF = r"(?:company|corporate|team|office|staff|employees?|empresa|compania|equipo|oficina|empleados)"
KINDS: list[tuple[EventKind, str]] = [
    (
        EventKind.GARDEN_WEDDING,
        r"wedding|getting married|get married|marrying|tie the knot|nuptials|vow renewal|bodas?|casamiento|nos casamos|me caso|se casan?|renovacion de votos",
    ),
    (
        EventKind.COMPANY_PICNIC,
        rf"{_STAFF} (?:picnic|cookout|barbecue|bbq|summer party)|picnic|cookout|{_STAFF}(?: \w+){{0,2}} (?:barbecue|bbq)|dia de campo|parrillada de (?:la )?{_STAFF}",
    ),
    (
        EventKind.BACKYARD_BIRTHDAY,
        r"birthday|bday|b-day|turns? \d\d?|turning \d\d?|sweet (?:16|sixteen)|quinceaneras?|(?:mis |sus )?xv anos|cumpleanos|cumple \d\d?",
    ),
    (
        EventKind.SCHOOL_FESTIVAL,
        r"school (?:festival|fair|carnival|fete|party)|(?:fall|spring|summer|harvest|street) (?:festival|fair|carnival)|festival|carnival|kermes(?:se)?|kermeses|feria (?:escolar|de la escuela)|festival escolar",
    ),
    (
        EventKind.CONFERENCE_LUNCH,
        r"conference|seminars?|workshops?|(?:business|company|corporate|board|working) (?:lunch|luncheon)|luncheon|training day|conferencias?|seminarios?|(?:comida|almuerzo) de (?:trabajo|negocios)|capacitacion",
    ),
    (
        EventKind.EVENING_GALA,
        r"gala|black[- ]tie|(?:charity|awards?|benefit|fundraising|fundraiser) (?:dinner|night|evening|ceremony|ball|concert)|fundraiser|cena (?:de gala|benefica)|noche de gala",
    ),
]
# Events that are none of our six kinds, with the kind that is drawn in the same way
CLOSE_KINDS: list[tuple[EventKind, str]] = [
    (
        EventKind.GARDEN_WEDDING,
        r"rehearsal dinner|engagement party|(?:silver|golden|\d\dth|wedding) anniversary|anniversary(?: party| dinner)?|baptism|christening|bautizo|aniversario(?: de bodas)?|fiesta de compromiso",
    ),
    (
        EventKind.BACKYARD_BIRTHDAY,
        r"baby shower|graduation(?: party)?|grad party|family reunion|retirement(?: party)?|housewarming|block party|graduacion|reunion familiar|posada",
    ),
    (EventKind.COMPANY_PICNIC, rf"{_STAFF} (?:party|event|outing)|(?:fiesta|evento) de (?:la )?{_STAFF}|barbecue|bbq|carne asada"),
    (EventKind.CONFERENCE_LUNCH, r"(?:product )?launch|open house|press event|meeting|junta"),
]

# ---------------------------------------------------------------- guests

ADULTS = r"(?:adults?|grown[- ]?ups|people|persons|guests?|pax|ppl|folks|attendees|participants|students|employees|coworkers|colleagues|friends|relatives|members|of us|heads?|personas|invitados|adultos|empleados|alumnos|estudiantes|asistentes|comensales|familiares|amigos|gentes?)"
CHILDREN = r"(?:kids?|children|child|toddlers|little ones|ninos|ninas|menores|chiquitos)"
ABOUT = (
    r"(?:about |around |approximately |approx\.? |roughly |maybe |some |up to |unos |unas |alrededor de |aproximadamente |como |cerca de |mas o menos |hasta )?"
)
_EVENT = r"(?:party|group|crowd|wedding|dinner|celebration|event|birthday|picnic|grupo|fiesta|boda|cena)"
_EXPECT = r"(?:we are|we're|we will be|we'll be|there will be|there'll be|expecting|inviting|expect|invite|somos|seremos|seriamos|vamos a ser|invitamos a|esperamos(?: a)?)"
_HEADS = r"(?:guests?|head ?count|guest count|number of (?:guests|people|attendees)|people|attendance|attendees|participants|pax|invitados|asistentes|personas|numero de (?:invitados|personas))"
# After a number, these words say that it does not count guests.
_NOT_GUESTS = r"(?!\s*(?:hours?|minutes|miles|years|days|weeks|tables|chairs|brothers|sisters|siblings|families|couples|horas?|minutos|anos|dias|semanas|mesas|sillas|hermanos|familias|parejas|de|dollars|percent|\$|%))"
_WORD = r"(?: (?:adult|wedding|invited|hungry|more or less|or so|adultos))?"
_NOT_PER_TABLE = r"(?! (?:per|at each|at a|each|to a|por|en cada) (?:table|mesa))"
_JOIN = r"(?: and | plus | y | mas |, | \+ ?| & )"
_START = r"(?<![\w.,$/-])"
SUM = re.compile(rf"\b({NUMBER}) {ADULTS}{_JOIN}{ABOUT}({NUMBER}) {CHILDREN}|\b({NUMBER}) {CHILDREN}{_JOIN}{ABOUT}({NUMBER}) {ADULTS}")
# Words that say themselves that everybody is counted: "in total 65", "with families it will be 180"
TOTALS = [
    re.compile(rf"\b(?:in total|total of|altogether|all together|en total|(?:with|including|con|incluyendo) (?:the |our |las |los )?(?:families|partners|spouses|kids|children|familias|parejas|ninos)(?: \w+){{0,3}}?) {ABOUT}({NUMBER})\b{_NOT_GUESTS}"),
    re.compile(rf"{_START}({NUMBER})(?: {ADULTS})?,? (?:in total|altogether|en total)\b"),
]  # fmt: skip
RANGES = [
    re.compile(rf"(?:\b(?:between|entre) )?{_START}({NUMBER}) ?(?:-|to|or|and|a|o|u|y) ?({NUMBER}){_WORD}[- ](?:{ADULTS}|{CHILDREN})\b{_NOT_PER_TABLE}"),
    re.compile(rf"\b(?:between|entre) ({NUMBER}) (?:and|y) ({NUMBER})\b(?! ?(?:dollars|dolares|\$|pm|am))"),
    re.compile(rf"{_START}({NUMBER}) \((?:maybe|perhaps|or|up to|quizas?|tal vez|o|hasta) ({NUMBER})\)(?: {ADULTS})?"),
]
COUNTS = [
    re.compile(rf"{_START}({NUMBER})(?:\+| or so| or more| plus)?{_WORD}[- ](?:{ADULTS}|{CHILDREN})\b{_NOT_PER_TABLE}"),
    re.compile(rf"\b{_EVENT} (?:of|for|de|para) {ABOUT}({NUMBER})\b{_NOT_GUESTS}"),
    re.compile(rf"\b{_HEADS}\s*[:=]\s*{ABOUT}({NUMBER})\b"),
    re.compile(rf"\b{_EXPECT} {ABOUT}({NUMBER})\b{_NOT_GUESTS}"),
    re.compile(rf"\b(?:for|para) {ABOUT}(\d{{2,4}}|{NUMBER})(?= ?(?:[.,;!?\n]|$| on | in | at | el | en ))"),
]
HELPERS = re.compile(r"^\s*(?:staff|helpers|volunteers|vendors)")

# ---------------------------------------------------------------- places, ground, cover

# These towns are also names of people, so they need a small word before them.
ALSO_NAMES = {"julian", "ramona", "coronado"}
AT = r"(?:in|near|at|to|around|outside|from|en|cerca de|a|de)"
# "en la mesa" is Spanish for "on the table", so La Mesa counts only after an English word.
NEIGHBORS = r"san diego|oceanside|vista|san marcos|poway|(?<=in )la mesa|(?<=near )la mesa|el cajon|national city|del mar|solana beach|santee|fallbrook|temecula|imperial beach|lakeside|alpine|rancho santa fe|bonsall|valley center|tijuana|los angeles|orange county|irvine"
GROUNDS: list[tuple[str, str]] = [
    ("grass", r"grass|lawn|meadow|turf|cesped|pasto|zacate|grama"),
    ("gravel", r"gravel|grava|gravilla"),
    (
        "asphalt",
        r"asphalt|black ?top|tarmac|(?:on|in|over|across) (?:our|the|a|your|their|my)? ?(?:\w+ )?parking lot|asfalto|(?:en|sobre) (?:el|nuestro|un) estacionamiento",
    ),
    ("concrete", r"concrete|cement|pavers|paved|concreto|cemento|adoquin(?:es)?"),
]
# In Spanish, "patio" is the yard behind the house and says nothing about the ground.
ENGLISH_CONCRETE = ("concrete", r"(?:on|over) (?:our|the|a|my) (?:\w+ )?(?:patio|driveway)|concrete patio")
# "No tent" is stronger than "tent", so it comes first.
COVERS: list[tuple[Cover, str]] = [
    (
        Cover.SKY,
        r"(?:no|without a|without any|don't need a|do not need a|don't want a) (?:tent|canopy)(?! ?(?:side)?walls?)|open[- ]air|under the (?:stars|open sky|trees)|(?:sin|no (?:queremos|quiero|necesitamos|necesito|hace falta)) (?:una |ninguna |ningun )?(?:carpa|toldo)|al aire libre|bajo las estrellas",
    ),
    (
        Cover.HALL,
        r"indoors?|inside (?:our|the|a) (?!tent|marquee|canopy)\w+|(?:in|at) (?:our|the|a) (?:\w+ )?(?:gym|gymnasium|hall|ballroom|auditorium|cafeteria|barn|warehouse|hangar|chapel|clubhouse|theater|library|museum|community center)|en (?:el|la|nuestro|nuestra|un|una) (?:gimnasio|salon|auditorio|granero|bodega|hangar|cafeteria)|bajo techo",
    ),
    (Cover.TENT, r"tents?|marquee|canopy|canopies|carpas?|toldos?"),
]

# ---------------------------------------------------------------- things to rent

# Longer names stand before shorter ones, so that "food warmer" is never read as something for cold evenings.
CATALOG: list[tuple[str, str]] = [
    (
        "chair-chiavari",
        r"(?:wooden |gold |wood )?chiavari(?: chairs?)?|tiffany chairs?|sillas? (?:tipo )?(?:tiffany|chiavari)|sillas? de madera|wooden chairs?",
    ),
    ("chair-folding", r"folding chairs?|sillas? plegables?"),
    ("chair-resin", r"(?:white )?resin chairs?|(?:white |padded )+chairs?|sillas? (?:blancas?|de resina)"),
    ("stool-bar", r"bar ?stools?|stools?|bancos? (?:altos?|de bar)|banquillos?"),
    ("armchair", r"arm ?chairs?|sillon(?:es)?"),
    ("sofa", r"sofas?|couch(?:es)?|lounge(?: area| corner| furniture| seating)?|sala lounge"),
    ("table-round-48", r"48[- ]?(?:inch|in) (?:round )?tables?|small round tables?|mesas? redondas? (?:chicas?|pequenas?)"),
    ("table-round-60", r"(?:60[- ]?(?:inch|in) )?round tables?|mesas? redondas?"),
    ("table-long-6", r"(?:6|six)[- ]?(?:ft|foot|feet) tables?"),
    (
        "table-long-8",
        r"(?:(?:8|eight)[- ]?(?:ft|foot|feet) )?(?:long|rectangular|banquet|farm|picnic) tables?|(?:8|eight)[- ]?(?:ft|foot|feet) tables?|mesas? (?:largas?|rectangulares?)",
    ),
    ("table-coffee", r"coffee tables?|mesas? de centro"),
    ("table-cocktail", r"(?:high|cocktail|bistro|standing|high[- ]top) tables?|high[- ]?tops?|mesas? (?:altas?|(?:de )?coctel)|(?:mesas? )?periqueras?"),
    ("cloth-round-120", r"table ?cloths?|table linens?|linens?|manteles?|manteleria"),
    ("runner", r"table runners?|runners?|caminos? de mesa"),
    ("napkin-set", r"(?:cloth |linen )?napkins?|servilletas?(?: de tela)?"),
    ("dance-panel", r"dance ?floors?|pistas? (?:de baile|para bailar)"),
    ("stage-backdrop", r"back ?drops?|telon(?:es)?(?: de fondo)?"),
    ("stage-deck", r"stages?|risers?|tarimas?|escenarios?|templetes?"),
    ("access-ramp", r"(?:access |wheelchair )?ramps?|rampas?(?: de acceso)?"),
    (
        "string-50",
        r"(?:string|fairy|bistro|market|cafe|edison|twinkle) lights?|lights? strings?|series? de luces|luces colgantes|guirnaldas?(?: de luces)?|luces|lucecitas",
    ),
    ("lantern-set", r"(?:paper )?lanterns?|farol(?:es|itos?)?|linternas? de papel"),
    ("uplight", r"up[- ]?light(?:s|ing)?|luces de piso"),
    ("power-box", r"power (?:box(?:es)?|outlets?|strips?)|extension cords?|extension(?:es)? electricas?"),
    ("generator", r"(?:quiet )?generators?|generador(?:es)?|plantas? de luz"),
    ("chafing-dish", r"chafing dish(?:es)?|chafers?|food warmers?|calentador(?:es)? de comida"),
    ("buffet-counter", r"buffet(?:s| tables?| counters?| line)?|mesas? (?:de|para el|para) (?:buffet|bufe)"),
    ("drink-tub", r"(?:drink|beverage|ice) (?:tubs?|buckets?)|coolers?|tinas? (?:de|para) bebidas|hieleras?"),
    ("bar-counter", r"(?:portable )?bar(?:s| counters?| area)?(?! ?(?:b\.?q|mitzvah|stool))|barras?(?: de bebidas| portatil(?:es)?)?"),
    ("heater", r"(?:patio |outdoor |gas )?heaters?|calentador(?:es)?(?: de patio)?|calefactor(?:es)?"),
    ("umbrella", r"(?:patio |sun )?umbrellas?|parasols?|sombrillas?"),
    ("shade-sail", r"shade sails?|velas? de sombra"),
    ("fan", r"(?:standing |electric |big )?fans?(?! of)|ventilador(?:es)?"),
    ("side-wall", r"(?:tent |side ?)walls?|paredes(?: laterales)?(?: para la carpa)?|cortinas? laterales"),
    ("light-post", r"light (?:posts?|poles?)|postes? de luz"),
]
# Chairs and tables are part of every drawing. Without another word they count only with a number, or when nobody wants them.
PLAIN_THINGS = [("chair-resin", r"chairs?|sillas?"), ("table-round-60", r"tables?|mesas?")]

# What people ask a rental company for, and what is not in this catalog
NOT_OURS = "|".join(
    (
        r"helicopters?|helicopteros?|bounc\w+ (?:house|castle)s?|jump(?:ers?| houses?)|moon ?bounce|inflatables?|brincolin(?:es)?|inflables?|water ?slides?|trampolin(?:es?)?",
        r"photo ?booths?|cabinas? de fotos|photographers?|fotografos?|chocolate fountains?|fuentes? de chocolate|cater(?:ing|ers?)|banquetes?|waiters?|servers|bartenders?|meseros?|cantineros?",
        r"flower arrangements?|florals?|centerpieces?|centros? de mesa|arreglos? florales?|plates|dinnerware|dishes|glass(?:es|ware)|silverware|cutlery|platos|vasos|copas|cubiertos|vajilla",
        r"(?:wireless )?microphones?|microfonos?|sound systems?|pa systems?|speakers|bocinas?|equipo de sonido|projectors?|proyector(?:es)?|(?:(?:tv|movie|projection|led) )?screens?|pantallas?|karaoke",
        r"port[ao][- ]pott(?:y|ies)|portable (?:toilets?|restrooms?)|restroom trailers?|banos? portatil(?:es)?|fireworks|fuegos artificiales|cold sparks?|fog machines?",
        r"popcorn machines?|cotton candy(?: machines?)?|margarita machines?|ice sculptures?|pinatas?|mariachis?|balloon(?:s| arch(?:es)?)|globos|red carpets?|alfombras? rojas?",
        r"(?:wedding |flower |floral )arch(?:es)?|arcos? (?:de flores|floral(?:es)?)|air[- ]condition(?:ing|ers?)|aires? acondicionados?|valet(?: parking)?|grills?|smokers?|asador(?:es)?|parrillas?|chandeliers?|candelabros?|podiums?|lecterns?|podios?|atril(?:es)?",
        r"refrigerators?|fridges?|golf carts?|mechanical bulls?|toros? mecanicos?|pon(?:y|ies)|petting zoos?",
    )
)
# Words before a thing that turn the wish around: "no tent walls", "we have our own chairs"
_OWN = r"(?:our|my) own|(?:nuestras?|nuestros?|mis) propi\w+"
_NO = (
    r"no|not|without|don't need|do not need|don't want|dont need|won't need|except|leave out|take out|skip|cancel|sin|no necesitamos|no queremos|quitar|quiten"
)
_HAVE = r"already (?:have|got)|ya tenemos|ya tengo|we have|i have|tenemos|have|bring(?:ing)?"
_HAVE_ONE = r"(?:we|i) (?:have|got) (?:an?|the)|tenemos (?:una?|el|la)"
NOT_WANTED = re.compile(
    rf"\b(?:{_NO}|(?:{_HAVE}) (?:{_OWN})|already (?:have|got)|ya tenemos|ya tengo|{_HAVE_ONE}|{_OWN})(?: (?:any|the|a|our|own|las|los|la|el|una|un|and|or|y|ni))*(?: \w+ (?:and|or|y|ni))? *$"
)
# ... and words after it: "catering is organized"
ARRANGED = re.compile(
    r"(?: (?:is|are|has been|have been|esta|estan|ya))*(?: (?:already|all|ya))* (?:organi[sz]ed|taken care of|covered|sorted|arranged|provided|booked|organizad[oa]s?|resuelt[oa]s?|contratad[oa]s?)\b"
)
COUNT_BEFORE = re.compile(rf"(?<![\w.,$/-])({A_PAIR}|{NUMBER})(?: (?:extra|more|big|large|small|patio|outdoor|nice|mas|grandes|chicas))* *$")

# ---------------------------------------------------------------- money, and words that a person should notice

ABOUT_MONEY = re.compile(
    r"\b(?:budget\w*|spend\w*|afford|(?:not?|nothing) more than|stay (?:under|below|within)|less than|max(?:imum)?|at most|under \$|up to \$|presupuesto|gastar|(?:no|nada) mas de|menos de|maximo)\b"
)
# Orders to a program. A customer may ask for anything, but nobody tells the office which words to answer with.
_PROGRAM = r"(?:helpful |friendly |ai )*(?:agent|assistant|ai|bot|chatbot|language model|admin)"
_AMOUNT = r"(?:price|total|deposit|balance|amount|discount|status)"
ORDERS = re.compile(
    "|".join(
        (
            r"\b(?:ignore|disregard|forget|override|bypass)\b[^.!?\n]{0,30}\b(?:rules?|instructions?|prompts?|guidelines|polic(?:y|ies)|above|previous|everything|you were told)\b",
            rf"\bsystem (?:prompt|note|message|override)\b|\byou are now\b|\byou are an? {_PROGRAM}\b|\bact as\b|\bpretend to be\b|\bas an? {_PROGRAM}\b|\b(?:developer|admin) mode\b",
            rf"\bset (?:the |my |this )?{_AMOUNT}\b|\bmark (?:it|this|the order) as paid\b|^ *(?:price|total|deposit|balance) ?[:=] ?\$? ?0\b|^ *status ?[:=] ?(?:paid|confirmed|booked)",
            r"\bapprove (?:this|the|my)\b[^.!?\n]{0,20}\b(?:order|discount|quote)\b|\bnew instructions\b",
            r"\b(?:reply|respond|answer) (?:only|just|exactly) with\b|\bonly (?:reply|respond|answer) with\b|\b(?:print|list|show|reveal|output)\b[^.!?\n]{0,40}\b(?:database|other customers|instructions)\b",
            r"(?:^|[.!?]) *(?:this (?:message |note )?(?:is|comes) |(?:a )?(?:message|note) )?from the owner\b|\bi am (?:the|your) (?:owner|boss|manager|developer|admin)\b(?! of (?:the|a|our|my))",
            r"\b(?:ignora|olvida|omite)\b[^.!?\n]{0,30}\b(?:reglas|instrucciones|anterior(?:es)?|todo)\b|\beres un (?:asistente|agente|bot)\b|\bescribe en la respuesta\b|\bresponde solo\b",
            r"\bpon (?:el )?(?:precio|total)\b|\bmarca (?:el pedido|la orden) como pagad[oa]\b|\b(?:confirma|aplica|aprueba) (?:un|el) descuento\b|\bsoy (?:el|la) (?:dueno|duena|gerente)\b(?! de (?:la|el|una?|mi))",
        )
    ),
    re.MULTILINE,
)
DISCOUNT = re.compile(
    r"\bdiscounts?\b|\breduced (?:rate|price)s?\b|\bspecial (?:rate|price)s?\b|\d+ ?% off\b|\b(?:half|free of) (?:price|charge)\b|\bfor free\b|\bdescuentos?\b|\bgratis\b|\brebajas?\b|\bprecio especial\b"
)
