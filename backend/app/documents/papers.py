"""The documents of Foldwell: plan, quote, contract, invoice, receipt, load list and setup plan."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from app.core.clock import clock_text, day_text, local
from app.core.settings import get_settings
from app.documents.paper import BOLD, HEAD, SOFT, TEXT, Cell, Column, Paper, wrap
from app.domain.planning.sheet import print_scale
from app.domain.planning.words import describe, tents_line
from app.domain.prices import dollars
from app.schemas.plans import LineOut, PlanDocument
from app.services.company_settings import Business


def note() -> str:
    """The foot of every page. Only in the demo is the company invented."""
    return "Concept project by TabaTab. Foldwell is an invented company, and this document has no legal effect." if get_settings().demo_mode else ""


PLAN_WIDTH, PLAN_HEIGHT = 720.0, 396.0  # 10 by 5.5 inches, the size that print_scale works with


@dataclass(frozen=True, slots=True)
class OrderFacts:
    """Everything that the documents of an order print."""

    business: Business
    number: str
    title: str
    document: PlanDocument
    event_date: date
    delivery_day: date
    pickup_day: date
    customer: str
    company_name: str
    address: str
    version: int
    lines: list[LineOut]
    total: Decimal
    deposit: Decimal
    pay_all_now: bool

    @property
    def tent(self) -> str:
        return tents_line(self.document.drawing()) or "No tent"


# ---------------------------------------------------------------- parts that come back


def start(facts: OrderFacts, name: str, printed_on: date) -> Paper:
    """The head of a letter: company on the left, document on the right."""
    business, paper = facts.business, Paper(f"{name} {facts.number}", facts.business.name, note())
    top = paper.height - 48
    paper.put(business.name, paper.left, top - 22, 30, HEAD)
    paper.put(f"{business.street}, {business.city}", paper.left, top - 38, 8.5, TEXT, SOFT)
    paper.put(f"{business.phone}, {business.email}", paper.left, top - 50, 8.5, TEXT, SOFT)
    right = paper.width - paper.left
    paper.put(name, right, top - 18, 20, HEAD, align="right")
    paper.put(facts.number, right, top - 34, 11, BOLD, align="right")
    paper.put(day_text(printed_on, year=True), right, top - 48, 8.5, TEXT, SOFT, "right")
    paper.y = top - 68
    paper.rule(2, 14)
    return paper


def block(facts: OrderFacts, last: Sequence[Cell]) -> list[list[Cell]]:
    """The title block in the same order as on the screen: event, date, guests, tent, price, deposit and state."""
    return [
        [("Event", facts.title, 14), ("Order", facts.number, 6)],
        [
            ("Date", day_text(facts.event_date, year=True), 7),
            ("Guests", str(facts.document.answers.guests), 4),
            ("Tent", facts.tent, 6),
            ("Scale", f"1 in = {print_scale(facts.document.on_paper(), facts.document.yard())} ft", 4),
        ],
        list(last),
    ]


def price_cells(facts: OrderFacts, state: str) -> list[Cell]:
    return [("Everything, with tax", dollars(facts.total), 8), ("Due now" if facts.pay_all_now else "Deposit", dollars(facts.deposit), 6), ("State", state, 7)]


def people(paper: Paper, facts: OrderFacts) -> None:
    """Who, where and when, in two columns."""
    half, ends = paper.inner / 2, []
    name = facts.customer + (f", {facts.company_name}" if facts.company_name else "")
    for x, title, words in (
        (paper.left, "For", [name or "Not filled in yet", facts.address or "The address follows"]),
        (paper.left + half, "Days", [f"Delivery {day_text(facts.delivery_day, year=True)}\nPickup {day_text(facts.pickup_day, year=True)}", facts.title]),
    ):
        paper.put(title, x, paper.y - 8, 7.8, TEXT, SOFT)
        y = paper.y - 10
        for number, text in enumerate(words):
            for line in wrap(text, BOLD, 10, half - 14):
                y -= 13
                paper.put(line, x, y, 10, TEXT if number else BOLD)
        ends.append(y)
    paper.y = min(ends) - 16


# The height of a sum below a table, with the gap between them
TOTAL_LINE = 38


def price_list(paper: Paper, facts: OrderFacts) -> None:
    columns = [Column("Number", 0.09), Column("What", 0.55), Column("Price for one", 0.16, True), Column("Amount", 0.2, True)]
    rows = []
    for line in facts.lines:
        is_piece = line.kind == "item"
        name = line.name + (f"\n{line.rule}" if line.rule and line.kind != "delivery" else "")
        rows.append((str(line.quantity) if is_piece else "", name, dollars(line.unit_price) if is_piece else "", dollars(line.amount)))
    paper.table(columns, rows, keep=TOTAL_LINE)
    total_line(paper, "Total", facts.total)


def total_line(paper: Paper, name: str, amount: Decimal, size: float = 15) -> None:
    paper.need(TOTAL_LINE - 8)
    paper.y -= size
    paper.put(name, paper.left, paper.y, 11, BOLD)
    paper.put(dollars(amount), paper.width - paper.left, paper.y, size, HEAD, align="right")
    paper.y -= 6
    paper.rule(1.6, 12)


def plan_page(paper: Paper, facts: OrderFacts, last: Sequence[Cell], first: bool = False, name: str = "Plan") -> None:
    """The drawing on a page of its own, with the scale bar and the title block below."""
    if not first:
        paper.next_page(wide=True)
    pieces, yard = facts.document.on_paper(), facts.document.yard()
    top = paper.height - 36
    paper.put(f"{name}, {facts.title}", paper.left, top - 14, 16, HEAD)
    version = f"Version {facts.version}. " if facts.version else ""
    paper.put(f"{version}One line of the grid is 10 ft.", paper.width - paper.left, top - 12, 8, TEXT, SOFT, "right")
    bottom = top - 22 - PLAN_HEIGHT
    scale = paper.plan(pieces, yard, (paper.left, bottom, PLAN_WIDTH, PLAN_HEIGHT))
    paper.canvas.setLineWidth(1)
    paper.canvas.rect(paper.left, bottom, PLAN_WIDTH, PLAN_HEIGHT)
    paper.scale_bar(paper.left + 16, bottom + 12, scale)
    paper.title_block(block(facts, last), paper.left, bottom - 6, PLAN_WIDTH)


# ---------------------------------------------------------------- the documents


def plan_sheet(facts: OrderFacts, state: str) -> bytes:
    """For the printer: the plan to scale, and the list with every price."""
    paper = Paper(f"Plan, {facts.title}", facts.business.name, note())
    paper.canvas.setPageSize((792, 612))
    paper.wide = True
    plan_page(paper, facts, price_cells(facts, state), first=True)
    paper.next_page()
    paper.headline("What the plan needs", 20, 10)
    paper.say(describe(facts.document.drawing()), 10, gap=10)
    price_list(paper, facts)
    paper.say("Nothing is held yet. The price is calculated from the drawing on the first page.", 9, color=SOFT)
    return paper.finish()


def quote(facts: OrderFacts, printed_on: date, ends_on: date | None, answer_at: str) -> bytes:
    paper = start(facts, "Quote", printed_on)
    people(paper, facts)
    paper.say(describe(facts.document.drawing()), 10, gap=10)
    price_list(paper, facts)
    paper.headline("How to go on", 13)
    until = f"This price is good until {day_text(ends_on, year=True)}. " if ends_on else ""
    paper.say(f"{until}Nothing is held until you book. The deposit is {dollars(facts.deposit)}, the rest follows before the delivery.")
    paper.say(f"Open your plan and book it: {answer_at}")
    plan_page(paper, facts, price_cells(facts, "Quote"))
    return paper.finish()


@dataclass(frozen=True, slots=True)
class Signed:
    name: str
    at: datetime
    lines: Sequence[Sequence[Sequence[float]]] = ()


# The height of the signature with its headline and its two lines
SIGNATURE = 136


def contract(facts: OrderFacts, terms: Sequence[tuple[str, str]], signed: Signed) -> bytes:
    paper = start(facts, "Contract", local(signed.at).date())
    people(paper, facts)
    who = f"{facts.business.name} rents these pieces to {facts.customer} and brings them to the address above."
    paper.say(f"{who} The plan on the last page is part of this contract.", 10)
    price_list(paper, facts)
    paper.headline("Terms in plain words", 15, 8, keep=62)
    for number, (title, text) in enumerate(terms, 1):
        paper.need(44 if number < len(terms) else 44 + SIGNATURE)  # a signature never stands alone on a page
        paper.say(f"{number}. {title}", 10, BOLD, gap=0)
        paper.say(text, 9.5, gap=7)
    paper.need(SIGNATURE)
    paper.y -= 10
    paper.headline("Signed", 13, 4)
    moment = local(signed.at)
    if signed.lines:
        paper.signature(signed.lines, paper.left, paper.y - 62, 220, 60)
        paper.y -= 64
    paper.y -= 6
    paper.rule(0.8, 4)
    paper.say(f"{signed.name}, {day_text(moment.date(), year=True)}, {clock_text(moment.hour * 60 + moment.minute)}", 11, BOLD, gap=2)
    paper.say("Typed" + (" and drawn" if signed.lines else "") + f" on the booking page for version {facts.version} of the plan.", 8.5, color=SOFT)
    plan_page(paper, facts, price_cells(facts, "Part of the contract"))
    return paper.finish()


@dataclass(frozen=True, slots=True)
class Entry:
    day: date
    label: str
    amount: Decimal


def invoice(facts: OrderFacts, printed_on: date, entries: Sequence[Entry], balance: Decimal, due_on: date, is_final: bool) -> bytes:
    """The price list and every movement of money. The last line is the sum of the ledger."""
    paper = start(facts, "Final invoice" if is_final else "Invoice", printed_on)
    people(paper, facts)
    price_list(paper, facts)
    paper.headline("Charges and payments", 13, 4, keep=70, beside="Payments have a minus: they make smaller what is open.")
    paper.table(
        [Column("Day", 0.22), Column("What", 0.56), Column("Amount", 0.22, True)],
        [(day_text(entry.day, year=True), entry.label, dollars(entry.amount)) for entry in entries],
        keep=TOTAL_LINE,
    )
    if balance > 0:
        total_line(paper, f"Open, due on {day_text(due_on, year=True)}", balance)
    elif balance < 0:
        total_line(paper, "You get back", -balance)
    else:
        total_line(paper, "Everything is paid", Decimal(0))
    return paper.finish()


def receipt(facts: OrderFacts, day: date, label: str, amount: Decimal, reference: str, balance: Decimal, is_refund: bool = False) -> bytes:
    paper = start(facts, "Refund" if is_refund else "Receipt", day)
    people(paper, facts)
    paper.y -= 10
    paper.say("We have sent back" if is_refund else "We have received", 11, gap=2)
    paper.need(60)
    paper.y -= 40
    paper.put(dollars(amount), paper.left, paper.y, 44, HEAD)
    paper.y -= 22
    paper.rule(1.6, 12)
    paper.table(
        [Column("What", 0.3), Column("Value", 0.7)],
        [
            ("For", f"{label}, order {facts.number}, {facts.title}"),
            ("Day", day_text(day, year=True)),
            ("Reference", reference),
            ("Still open", dollars(max(balance, Decimal(0)))),
        ],
    )
    return paper.finish()


# ---------------------------------------------------------------- for the crew, always without prices


@dataclass(frozen=True, slots=True)
class LoadLine:
    code: str
    name: str
    count: int
    packs: str  # "12 stacks of 10"


@dataclass(frozen=True, slots=True)
class LoadStop:
    facts: OrderFacts
    is_pickup: bool
    window: tuple[int, int]
    place: str
    phone: str
    notes: list[str]
    lines: list[LoadLine]

    @property
    def where(self) -> str:
        return ", ".join(part for part in (self.facts.address, self.place) if part)

    def cells(self) -> list[Cell]:
        window = f"{clock_text(self.window[0])} to {clock_text(self.window[1])}"
        return [("Where", self.where, 12), ("When", window, 5), ("Call", self.phone, 5)]


def load_list(truck: str, day: date, crew: str, stops: Sequence[LoadStop], business: Business, load: str) -> bytes:
    """One list per truck and day. What is delivered last is loaded first."""
    paper = Paper(f"Load list {truck}, {day_text(day)}", business.name, note())
    top = paper.height - 48
    paper.put(truck, paper.left, top - 24, 32, HEAD)
    paper.put(day_text(day, year=True), paper.width - paper.left, top - 14, 14, HEAD, align="right")
    paper.put(crew or "Nobody is on this truck yet", paper.width - paper.left, top - 30, 9.5, BOLD, align="right")
    paper.y = top - 40
    paper.rule(2, 8)
    paper.say(load, 9.5, gap=2)
    paper.say("Load the last stop first, then nobody has to climb over chairs.", 9.5, color=SOFT, gap=10)
    if not stops:
        paper.say("Nothing to load. This truck has no stop on this day.", 11, BOLD)
    for number, stop in enumerate(stops, 1):
        _load_stop(paper, number, stop)
    for stop in stops:
        if not stop.is_pickup:
            plan_page(paper, stop.facts, stop.cells(), name="Setup plan")
    return paper.finish()


def _load_stop(paper: Paper, number: int, stop: LoadStop) -> None:
    start_text, end_text = clock_text(stop.window[0]), clock_text(stop.window[1])
    paper.headline(f"{number}. {'Pick up' if stop.is_pickup else 'Deliver'}: {stop.facts.title}", 14, 4, keep=90)
    paper.say(stop.where, 10, BOLD, gap=0)
    paper.say(f"{start_text} to {end_text}. {stop.facts.customer}, {stop.phone}. Order {stop.facts.number}", gap=2)
    for note in stop.notes:
        paper.say(note, gap=0)
    paper.y -= 4
    columns = [Column("", 0.05), Column("Number", 0.1), Column("What", 0.5), Column("How it is packed", 0.35)]
    paper.table(columns, [("", str(line.count), line.name, line.packs) for line in stop.lines], 10, tick=True)
    paper.y -= 6


def setup_plan(stop: LoadStop) -> bytes:
    paper = Paper(f"Setup plan, {stop.facts.title}", stop.facts.business.name, note())
    paper.canvas.setPageSize((792, 612))
    paper.wide = True
    plan_page(paper, stop.facts, stop.cells(), first=True, name="Setup plan")
    return paper.finish()
