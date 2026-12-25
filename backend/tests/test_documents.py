"""Every PDF opens, contains the right numbers and fits its pages. With PAPERS_FOLDER set, each page is also saved as a picture to look at."""

import os
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pypdfium2
import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.core.clock import local_day, utc_now
from app.documents.paper import Column, Paper, printable, wrap
from app.documents.papers import TOTAL_LINE, total_line
from app.domain.prices import dollars
from app.models import EntryKind, LedgerEntry, MemberRole, OrderState, StopKind, StoredFile, Trip
from app.services.booking import Details, book_plan, save_details
from app.services.context import SYSTEM, CompanyFacts, work_in
from app.services.contracts import contract_of, sign
from app.services.crew import take_reports
from app.services.documents import invoice_pdf, plan_pdf, quote_pdf, receipt_pdf
from app.services.files import content, fingerprint
from app.services.ledger import money_of
from app.services.load_lists import load_list_pdf
from app.services.orders import document_of, lock_order, order_by_code, version_of
from app.services.returns import count_everything_back
from tests.helpers import document, get_order, pay, saturday, save_plan
from tests.test_road import member, on_truck, stop_of, whole_delivery

TODAY = local_day(utc_now())
SIGNATURE = [[[0.05, 0.7], [0.12, 0.2], [0.2, 0.8], [0.28, 0.3], [0.36, 0.75], [0.5, 0.45], [0.62, 0.62], [0.95, 0.4]], [[0.3, 0.9], [0.8, 0.82]]]
LONG_NAME = "Maximiliana Konstantinopoulou-Featherstonehaugh von und zu Wolfeschlegelstein"


def book_with(company: CompanyFacts, name: str, guests: int, **options: bool) -> str:
    with work_in(company) as ctx:
        plan = save_plan(ctx, document(saturday(TODAY, 24), guests=guests, options=options))
    code = book_plan(company, SYSTEM, plan)
    place = {"gate": "The gate is 4 ft wide", "slope": "Flat, but soft after rain", "note": "The dog is loud and friendly."}
    with work_in(company) as ctx:
        order = order_by_code(ctx, code, lock=True)
        ground = document_of(version_of(ctx, order)).answers.ground
        save_details(ctx, order, Details(name, "paper@example.com", "(619) 555-0111", "48 Paper Lane, Encinitas, CA 92024", ground, place=place))
        sign(ctx, order, name, SIGNATURE)
    pay(company, code)
    return code


def check(name: str, pdf: bytes, *words: str) -> str:
    """Opens the file with two different readers, looks for the words and checks that no text leaves its page."""
    reader = PdfReader(BytesIO(pdf))
    text = "\n".join(page.extract_text() for page in reader.pages)
    for word in words:
        assert word in text, f"{word} is missing in {name}"
    assert "Concept project by TabaTab" in text
    with pypdfium2.PdfDocument(pdf) as opened:
        assert len(opened) == len(reader.pages)
        for number in range(len(opened)):
            page = opened[number]
            width, height = page.get_size()
            texts = page.get_textpage()
            for i in range(texts.count_rects()):
                left, bottom, right, top = texts.get_rect(i)
                assert left >= 20 and right <= width - 20 and bottom >= 15 and top <= height - 15, f"{name}, page {number + 1}: text at the edge"
            folder = os.environ.get("PAPERS_FOLDER")
            if folder:
                page.render(scale=1.5).to_pil().save(Path(folder) / f"{name}-{number + 1}.png")
    return text


@pytest.fixture
def code(company: CompanyFacts) -> str:
    return book_with(company, "Maya Lindqvist", 120)


def test_the_contract_holds_plan_list_price_and_signature(company: CompanyFacts, code: str) -> None:
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        contract, total = contract_of(ctx, order), version_of(ctx, order).total
        assert contract is not None
        file = ctx.db.get_one(StoredFile, (ctx.workspace_id, contract.file_id))
        pdf = content(file)
        text = check("contract", pdf, dollars(total), "Maya Lindqvist", "Terms in plain words", f"F-{order.number}", "1 in = 16 ft", "permit")
    assert fingerprint(pdf) == contract.fingerprint == file.sha256
    assert file.audience == "customer"
    assert "35 miles per hour" in text


def test_the_invoice_adds_up_like_the_ledger(company: CompanyFacts, code: str) -> None:
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        money = money_of(ctx, order.id)
        check("invoice", invoice_pdf(ctx, order), dollars(money.charged), dollars(-money.paid), dollars(money.balance), "Open, due on")
        entry = ctx.db.scalars(select(LedgerEntry).where(LedgerEntry.order_id == order.id, LedgerEntry.kind == EntryKind.PAYMENT)).one()
        check("receipt", receipt_pdf(ctx, order, entry), dollars(money.paid), dollars(money.balance), str(entry.provider_ref))


def test_the_final_invoice_is_ready_after_the_return(company: CompanyFacts, code: str) -> None:
    crew = member(company, MemberRole.CREW)
    on_truck(company, code, [crew])
    for kind in StopKind:
        take_reports(company, crew, whole_delivery(company, stop_of(company, code, kind)))
    with work_in(company) as ctx:
        order = lock_order(ctx, get_order(company, code).id)
        count_everything_back(ctx, order)
        order.state, order.closed_at = OrderState.CLOSED, ctx.now
        ctx.db.flush()
        check("final-invoice", invoice_pdf(ctx, order), "Final invoice")


def test_the_load_list_has_no_prices(company: CompanyFacts, code: str) -> None:
    crew = member(company, MemberRole.CREW)
    on_truck(company, code, [crew, member(company, MemberRole.CREW, 1)])
    with work_in(company) as ctx:
        trip = ctx.db.scalars(select(Trip).order_by(Trip.day)).first()
        assert trip is not None
        pdf, name = load_list_pdf(ctx, trip.id)
    text = check("load-list", pdf, "12 stacks of 10", "The gate is 4 ft wide", "(619) 555-0111", crew.name)
    assert "$" not in text and name.endswith(".pdf")


def test_plan_and_quote_can_be_printed(company: CompanyFacts, code: str) -> None:
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        total = dollars(version_of(ctx, order).total)
        order.quote_ends_on = ctx.today + timedelta(days=14)
        check("quote", quote_pdf(ctx, order), total, "Nothing is held until you book", f"/quote/{code}")
        for kind in ("garden-wedding", "company-picnic", "conference-lunch", "evening-gala"):
            plan = document(saturday(ctx, 20), kind=kind, guests=300, yard={"width": 200, "depth": 160})
            check(f"plan-{kind}", plan_pdf(ctx, plan, True), "Not booked yet", "Free that day", "0", "ft")


def test_a_very_long_name_and_a_large_order_still_fit(company: CompanyFacts) -> None:
    code = book_with(company, LONG_NAME, 300, set_up_furniture=True, waiver=True, exact_window=True, late_pickup=True)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        check("long-name", invoice_pdf(ctx, order), "Maximiliana")


def test_a_sum_never_stands_alone_on_the_next_page() -> None:
    """Whatever the number of lines: the page with the total also has the last line above it."""
    for count in range(1, 70):
        paper = Paper("Sums", "Foldwell", "Concept project by TabaTab")
        paper.table([Column("What", 0.8), Column("Amount", 0.2, True)], [(f"Line {number}", "$1.00") for number in range(1, count + 1)], keep=TOTAL_LINE)
        total_line(paper, "Total", Decimal(count))
        page = PdfReader(BytesIO(paper.finish())).pages[-1].extract_text()
        assert "Total" in page and f"Line {count} $1.00" in page, count


def test_letters_that_we_cannot_print_become_question_marks() -> None:
    assert printable("Tomás Beltrán, Łukasz Żółć, Nguyễn") == "Tomás Beltrán, Łukasz Żółć, Nguyễn"
    assert printable("مریم ok") == "???? ok"


def test_long_words_are_cut_instead_of_leaving_the_page() -> None:
    lines = wrap("a" * 400, "FoldwellText", 10, 200)
    assert len(lines) > 5 and "".join(lines) == "a" * 400
