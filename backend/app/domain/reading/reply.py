"""The prepared answer to a message, in the language of the customer.

It is put together from checked facts and fixed sentences. No outside model ever writes a word of it, so it cannot promise
a price, a discount or something that nobody can rent here. A person reads it before it is sent.
"""

from datetime import date

from app.domain.planning.rules import Cover, EventKind
from app.domain.reading.facts import NEEDED, Fact, Name, Reading, Shop, Why

EN = {
    "list": (", ", " and "),
    "thanks": "Thank you for your message. We have understood this: {facts}.",
    "thanks_only": "Thank you for your message.",
    "event": "an event",
    "guests": "{kind} for {guests} guests",
    "on": "on {day}",
    "at": "at {time}",
    "from_to": "from {start} to {end}",
    "in": "in {place}",
    "larger": "You name two numbers, so we plan with the larger one, {guests} guests.",
    "wishes": "We have noted your wishes: {wishes}.",
    "unknown": "Not in our catalog: {wishes}. We are sorry, you would have to rent that somewhere else.",
    "drawn": "Your event is drawn to scale, with every table on it. Tell us if we got something wrong.",
    "ready": "That is all we need. We will draw your event to scale and send you the plan with its price.",
    "one_question": "One question before we can draw it and tell you the price:",
    "questions": "{count} questions before we can draw it and tell you the price:",
    "outside": "Our trucks drive to {towns}. {place} is outside of this area. Please call us, and we will see what is possible.",
    "ask_kind": "What kind of event is it?",
    "ask_kind_two": "Is it {options}?",
    "ask_guests": "About how many guests do you expect?",
    "ask_guests_two": "You mention {options} guests. Which number is right?",
    "ask_date": "Which day is the event?",
    "ask_date_two": "Which day is right, {options}?",
    "ask_date_month": "Which day in {month} do you have in mind?",
    "ask_date_weekday": "{day} is a {weekday}. Which day do you mean?",
    "ask_date_relative": "Which date do you mean with “{words}”?",
    "ask_date_order": "Does “{words}” mean {options}?",
    "ask_date_over": "{day} is already over. Which day do you mean?",
    "ask_place": "What is the ZIP code of the place? The delivery price depends on it.",
    "ask_place_two": "You mention {options}. In which of these places is the event?",
    "ask_ground": "Will everything stand on grass, gravel, asphalt or concrete?",
    "ask_time": "When does it start, and when does it end?",
}
ES = {
    "list": (", ", " y "),
    "thanks": "Gracias por su mensaje. Hemos entendido esto: {facts}.",
    "thanks_only": "Gracias por su mensaje.",
    "event": "un evento",
    "guests": "{kind} para {guests} personas",
    "on": "el {day}",
    "at": "a las {time}",
    "from_to": "de {start} a {end}",
    "in": "en {place}",
    "larger": "Usted menciona dos números, por eso calculamos con el mayor: {guests} personas.",
    "wishes": "Hemos anotado sus deseos: {wishes}.",
    "unknown": "No está en nuestro catálogo: {wishes}. Lo sentimos, eso tendría que rentarlo en otro lugar.",
    "drawn": "Su evento está dibujado a escala, con cada mesa. Díganos si algo no está bien.",
    "ready": "Es todo lo que necesitamos. Vamos a dibujar su evento a escala y le enviaremos el plano con su precio.",
    "one_question": "Una pregunta antes de poder dibujarlo y decirle el precio:",
    "questions": "{count} preguntas antes de poder dibujarlo y decirle el precio:",
    "outside": "Nuestros camiones van a {towns}. {place} está fuera de esta zona. Llámenos, por favor, y veremos qué es posible.",
    "ask_kind": "¿Qué tipo de evento es?",
    "ask_kind_two": "¿Es {options}?",
    "ask_guests": "¿Cuántas personas esperan, más o menos?",
    "ask_guests_two": "Usted menciona {options} personas. ¿Cuál es el número correcto?",
    "ask_date": "¿Qué día es el evento?",
    "ask_date_two": "¿Qué día es el correcto, {options}?",
    "ask_date_month": "¿En qué día de {month} está pensando?",
    "ask_date_weekday": "El {day} es {weekday}. ¿Qué día quiere decir?",
    "ask_date_relative": "¿Qué fecha quiere decir con «{words}»?",
    "ask_date_order": "¿«{words}» quiere decir {options}?",
    "ask_date_over": "El {day} ya pasó. ¿Qué día quiere decir?",
    "ask_place": "¿Cuál es el código postal del lugar? De eso depende el precio de la entrega.",
    "ask_place_two": "Usted menciona {options}. ¿En cuál de estos lugares es el evento?",
    "ask_ground": "¿Todo va a estar sobre césped, grava, asfalto o concreto?",
    "ask_time": "¿A qué hora empieza y a qué hora termina?",
}
TEXTS = {"en": EN, "es": ES}
OR = {"en": " or ", "es": " o "}

KINDS = {
    "en": dict(zip(EventKind, ("a wedding", "a company picnic", "a birthday", "a school festival", "a business lunch", "a gala"), strict=True)),
    "es": dict(zip(EventKind, ("una boda", "un picnic de empresa", "un cumpleaños", "un festival escolar", "una comida de trabajo", "una gala"), strict=True)),
}
GROUNDS = {
    "en": {"grass": "on grass", "gravel": "on gravel", "asphalt": "on asphalt", "concrete": "on concrete"},
    "es": {"grass": "sobre césped", "gravel": "sobre grava", "asphalt": "sobre asfalto", "concrete": "sobre concreto"},
}
COVERS = {"en": {"sky": "under the open sky", "hall": "indoors"}, "es": {"sky": "al aire libre", "hall": "bajo techo"}}
MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    "es": ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"),
}
WEEKDAYS = {
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "es": ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
}
COUNTS = {"en": ("", "One", "Two", "Three", "Four", "Five", "Six"), "es": ("", "Una", "Dos", "Tres", "Cuatro", "Cinco", "Seis")}


def day_words(value: str, language: str, weekday: bool = True) -> str:
    """Saturday, June 12, 2027 or sábado 12 de junio de 2027."""
    day = date.fromisoformat(value)
    month, name = MONTHS[language][day.month - 1], WEEKDAYS[language][day.weekday()]
    if language == "es":
        return f"{name + ' ' if weekday else ''}{day.day} de {month} de {day.year}"
    return f"{name + ', ' if weekday else ''}{month} {day.day}, {day.year}"


def time_words(value: str, language: str) -> str:
    def clock(part: str) -> str:
        hour, minute = (int(number) for number in part.split(":"))
        return f"{hour % 12 or 12}{f':{minute:02}' if minute else ''} {'am' if hour % 24 < 12 else 'pm'}"

    texts, parts = TEXTS[language], [clock(part) for part in value.split("-")]
    if len(parts) == 1:
        return str(texts["at"]).format(time=parts[0])
    start, end = (f"las {part}" for part in parts) if language == "es" else parts
    return str(texts["from_to"]).format(start=start, end=end)


def join(parts: list[str], language: str, last: str = "") -> str:
    comma, both = TEXTS[language]["list"]
    return comma.join(parts[:-1]) + (last or both) + parts[-1] if len(parts) > 1 else "".join(parts)


class Writer:
    """Puts one reply together."""

    def __init__(self, reading: Reading, shop: Shop) -> None:
        self.reading, self.shop = reading, shop
        self.language = reading.language if reading.language in TEXTS else "en"

    def say(self, name: str, **values: object) -> str:
        return str(TEXTS[self.language][name]).format(**values)

    def value(self, name: Name) -> str | int | None:
        return self.reading.value(name)

    # ------------------------------------------------ what is known

    def understood(self) -> str:
        facts, language = self.reading.facts, self.language
        kind = facts.get(Name.KIND)
        what = KINDS[language][EventKind(str(kind.value))] if kind and kind.value and kind.why != Why.CLOSEST else self.say("event")
        if guests := self.value(Name.GUESTS):
            what = self.say("guests", kind=what, guests=guests)
        parts = [what]
        if day := self.value(Name.DATE):
            parts.append(self.say("on", day=day_words(str(day), language)))
        if time := self.value(Name.TIME):
            parts.append(time_words(str(time), language))
        if place := self.place():
            parts.append(self.say("in", place=place))
        parts += [words for words in (GROUNDS[language].get(str(self.value(Name.GROUND))), COVERS[language].get(str(self.value(Name.COVER)))) if words]
        return " ".join(parts) if parts != [self.say("event")] else ""

    def place(self) -> str:
        """The town, with the ZIP code when the customer has named one. Empty when our trucks do not go there."""
        value = str(self.value(Name.PLACE) or "")
        if value in self.shop.towns:
            return f"{self.shop.towns[value]} ({value})"
        return value if value in self.shop.towns.values() else ""

    # ------------------------------------------------ what is missing

    def questions(self) -> list[str]:
        """One question for each missing fact. The ground and the time are only asked together with something else."""
        needed = [self.ask(name, self.reading.facts.get(name)) for name in NEEDED if self.value(name) is None or (name == Name.PLACE and not self.place())]
        found = [question for question in needed if question]
        if found and self.value(Name.GROUND) is None and self.value(Name.COVER) != Cover.HALL:
            found.append(self.say("ask_ground"))
        if found and self.value(Name.TIME) is None:
            found.append(self.say("ask_time"))
        return found

    def ask(self, name: Name, fact: Fact | None) -> str:
        why = fact.why if fact else Why.CLEAR
        if fact is None or why in (Why.CLEAR, Why.CLOSEST, Why.OUTSIDE):
            return "" if name == Name.PLACE and self.is_far_away() else self.say(f"ask_{name}")
        if why == Why.MONTH:
            return self.say("ask_date_month", month=MONTHS[self.language][int(fact.options[0]) - 1])
        options = join([self.option(name, option) for option in fact.options], self.language, OR[self.language])
        both = join([self.option(name, option) for option in fact.options], self.language)
        if why == Why.TWO:
            return self.say(f"ask_{name}_two", options=both if name in (Name.GUESTS, Name.PLACE) else options)
        if why in (Why.WEEKDAY, Why.OVER):
            weekday = WEEKDAYS[self.language][date.fromisoformat(fact.options[0]).weekday()]
            return self.say(f"ask_date_{why}", day=day_words(fact.options[0], self.language, weekday=False), weekday=weekday)
        return self.say(f"ask_date_{why}", words=fact.words, options=options)

    def option(self, name: Name, value: str) -> str:
        if name == Name.KIND:
            return KINDS[self.language][EventKind(value)]
        if name == Name.DATE:
            return day_words(value, self.language)
        return f"{self.shop.towns[value]} ({value})" if value in self.shop.towns else value

    def is_far_away(self) -> bool:
        """A ZIP code that none of our areas covers. A town alone does not say enough, so we ask for its ZIP code."""
        value = str(self.value(Name.PLACE) or "")
        return value.isdigit() and value not in self.shop.towns

    # ------------------------------------------------ the whole text

    def first(self) -> list[str]:
        facts = self.understood()
        found = [self.say("thanks", facts=facts) if facts else self.say("thanks_only")]
        guests = self.reading.facts.get(Name.GUESTS)
        if guests and guests.why == Why.RANGE:
            found.append(self.say("larger", guests=guests.value))
        return found

    def noted(self) -> list[str]:
        words = [wish.words for wish in self.reading.wishes if wish.code and wish.wanted]
        return [self.say("wishes", wishes=join(words, self.language))] if words else []

    def not_ours(self) -> list[str]:
        words = [wish.words for wish in self.reading.wishes if not wish.code and wish.wanted]
        return [self.say("unknown", wishes=join(words, self.language))] if words else []

    def far_away(self) -> list[str]:
        towns = join(list(dict.fromkeys(self.shop.towns.values())), self.language)
        return [self.say("outside", towns=towns, place=self.value(Name.PLACE))] if self.is_far_away() else []

    def asked(self) -> list[str]:
        questions = self.questions()
        if not questions:
            return []
        first = self.say("one_question") if len(questions) == 1 else self.say("questions", count=COUNTS[self.language][len(questions)])
        return [first, *(f"{number}. {question}" for number, question in enumerate(questions, 1))]


def prepared_reply(reading: Reading, shop: Shop) -> str:
    """For answering without a quote: what was understood, what we do not have, and one question for each missing fact."""
    writer = Writer(reading, shop)
    rest = [*writer.far_away(), *writer.asked()]
    return "\n\n".join([*writer.first(), *writer.noted(), *writer.not_ours(), *(rest or [writer.say("ready")])])


def quote_words(reading: Reading, shop: Shop) -> str:
    """For the email that brings the quote. The questions are left out, because by then a person has filled the gaps."""
    writer = Writer(reading, shop)
    return "\n\n".join([writer.say("thanks_only"), *writer.first()[1:], writer.say("drawn"), *writer.not_ours()])
