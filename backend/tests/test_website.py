"""The public website: every page is complete HTML from the server, every link leads somewhere, and the owner's changes appear at once."""

import re
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from urllib.parse import unquote

import pytest
from PIL import Image
from sqlalchemy import create_engine, select

from app.core.clock import day_text, first_saturday
from app.core.errors import AppError
from app.core.settings import ROOT
from app.data.pictures import GOES_WITH, ITEM_PICTURES
from app.data.website import ALL_PAGES, IDEAS
from app.domain.planning.pieces import bill
from app.domain.prices import dollars
from app.models import Activity, EventIdea, GuideArticle, Inquiry, Item, ItemGroup, Member, MemberRole, StoredFile, Zone
from app.services import addresses, page_texts
from app.services.catalog import forget_catalog, load_catalog
from app.services.context import Actor, CompanyFacts, Context, work_in
from app.services.links import public_paths
from app.services.plans import draw_event, look_at
from app.services.shop import free_weeks, need, tent_table
from app.website import data
from app.website.answers import first_answers
from app.website.home import SCREENS
from app.website.markup import formatted
from tests.helpers import book, document, pieces_only, saturday
from tests.pages import Page
from tests.web import Someone

PUBLIC = ROOT / "frontend" / "public"


@pytest.fixture
def visitor(company: CompanyFacts) -> Someone:
    return Someone(company)


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def open_page(who: Someone, path: str, status: int = 200) -> Page:
    response = who.get(path, status)
    assert response.headers["content-type"].startswith("text/html")
    return Page(response.text)


# ---------------------------------------------------------------- all pages together


def test_every_public_page_is_complete_without_javascript(company: CompanyFacts, visitor: Someone) -> None:
    """Title, description, one large headline, pictures with words, and no text that was forgotten."""
    with work_in(company) as ctx:
        paths = public_paths(ctx)
    assert len(paths) == 10 + 8 + 46 + 6 + 8 + 25
    titles, descriptions, links = {}, {}, {}
    for path in paths:
        page = open_page(visitor, path)
        assert [level for level, _ in page.headings].count(1) == 1, path
        assert 10 <= len(page.title) <= 75 and 40 <= len(page.meta["description"]) <= 200, (path, page.title, page.meta["description"])
        assert page.meta["og:title"] == page.title and page.meta["og:url"].endswith(path) and page.meta["robots"] == "noindex"
        assert (page.title not in titles) and (page.meta["description"] not in descriptions), (path, titles.get(page.title))
        titles[page.title] = descriptions[page.meta["description"]] = path
        assert not re.search(r"\{\w*\}|\bNone\b(?! of| in)|undefined|Lorem|TODO", page.words()), path
        assert len(page.ids) == len(set(page.ids)), path
        for before, (level, words) in zip([0, *(level for level, _ in page.headings)], page.headings, strict=False):
            assert level <= before + 1, f"{path}: the heading “{words}” skips a level"
        for picture in page.pictures:
            assert len(picture["alt"]) > 20, f"{path}: {picture['src']} has no words"
        for source in [*page.sources, "/" + page.meta["og:image"].split("/", 3)[3]]:
            assert source.startswith("/api/files/") or (PUBLIC / source.lstrip("/")).is_file(), f"{path}: {source} does not exist"
        links |= {link: path for link in page.links}
        # Phone, hours and a way to write are on every page.
        assert "tel:+16195550142" in page.links and "/contact" in page.links and "Monday to Saturday, 8 am to 6 pm" in page.words(), path
    # No dead links, and the place behind # exists as well.
    seen: dict[str, Page] = {}
    for link, start in links.items():
        if link.startswith(("tel:", "mailto:", "https://", "http://")):
            continue
        assert link.startswith(("/", "#")), f"{start}: {link}"
        address, _, place = link.partition("#")
        address = address or start
        if address not in seen:
            seen[address] = open_page(visitor, address)
        assert not place or unquote(place) in seen[address].ids, f"{start}: {link} leads to nothing"
    assert len(seen) > 100


def test_a_page_that_does_not_exist_is_a_friendly_page(visitor: Someone) -> None:
    for path in ("/rentals/castles", "/rentals/tents/castle", "/rentals/chairs-and-sofas/tent-40-by-60-ft", "/event-ideas/x", "/areas/x", "/questions/x", "/x"):
        page = open_page(visitor, path, 404)
        assert "This page is not on the plan." in page.words(), path
        assert page.meta["robots"] == "noindex"


def test_a_stopped_database_gives_a_friendly_page_that_tries_the_same_address_again(visitor: Someone, monkeypatch: pytest.MonkeyPatch) -> None:
    nowhere = create_engine("postgresql+psycopg://nobody@127.0.0.1:1/nothing", connect_args={"connect_timeout": 1})
    monkeypatch.setattr("app.core.database.get_engine", lambda role: nowhere)
    page = open_page(visitor, "/areas", 503)
    assert "Back in a moment." in page.words()
    assert "Try again" in page.words()
    assert "Back to the first page" not in page.words()


def test_only_a_company_that_wants_it_is_listed(company: CompanyFacts, visitor: Someone, set_env: Callable[..., None]) -> None:
    assert "Sitemap" not in visitor.get("/robots.txt").text
    set_env(LIST_IN_SEARCH="true")
    assert "robots" not in open_page(visitor, "/").meta
    robots = visitor.get("/robots.txt").text
    assert "Sitemap: http://testserver/sitemap.xml" in robots and "Disallow: /office" in robots and "Disallow: /booking/" in robots
    listed = re.findall(r"<loc>http://testserver(/[^<]*)</loc>", visitor.get("/sitemap.xml").text)
    with work_in(company) as ctx:
        assert listed == public_paths(ctx)
    # Nothing of the working parts is offered to search engines.
    assert not [path for path in listed if path.startswith(("/office", "/crew", "/portal", "/booking", "/api", "/plan"))]


# ---------------------------------------------------------------- the home page


def test_the_home_page_follows_one_drawing_through_the_company(company: CompanyFacts, visitor: Someone, ctx: Context) -> None:
    """Price, deposit, weight and day on the stamps are the numbers of the plan above them."""
    plan = look_at(ctx, draw_event(ctx, first_answers(ctx)), ways=False)
    page = open_page(visitor, "/")
    words = page.words()
    items = load_catalog(ctx).items
    weight = sum(count * items[code].weight_lb for code, count in plan.counts.items())
    for stamp in (dollars(plan.price.total), f"{dollars(plan.price.deposit)} paid", f"{weight:,.0f} lb", day_text(plan.delivery_day)):
        assert stamp in words
    first = [line for line in plan.price.lines if line.kind == "item"][:3]
    assert all(line.name in words and dollars(line.amount) in words for line in first)
    assert [level for level, _ in page.headings].count(3) >= 5 + 6
    # The owner may write a longer headline. Then the letters get smaller.
    assert "is-long" not in page.html
    with work_in(company) as change:
        page_texts.publish(change, "home/headline", "Your garden is large enough.\nWe have measured.")
    page = open_page(visitor, "/")
    assert "Your garden is large enough." in page.words() and 'class="is-long"' in page.html


def test_the_screens_on_the_home_page_have_the_size_that_the_page_names() -> None:
    """Otherwise the page would jump while it loads."""
    for screen in SCREENS.values():
        for ending in ("avif", "webp"):
            with Image.open(PUBLIC / "pictures" / "screens" / f"{screen.name}.{ending}") as picture:
                assert picture.size == (screen.width, screen.height), screen.name


# ---------------------------------------------------------------- structured data


def test_search_engines_get_company_items_questions_and_the_way(visitor: Someone, ctx: Context) -> None:
    (company,) = open_page(visitor, "/").data_of("LocalBusiness")
    assert company["name"] == "Foldwell" and company["telephone"] == "(619) 555-0142" and len(company["areaServed"]) == 8
    assert company["address"]["postalCode"] == "92111" and company["openingHoursSpecification"]["closes"] == "18:00"
    assert len(company["openingHoursSpecification"]["dayOfWeek"]) == 6

    page = open_page(visitor, "/rentals/tents/tent-40-by-60-ft")
    (product,), (way,) = page.data_of("Product"), page.data_of("BreadcrumbList")
    item = load_catalog(ctx).items["tent-40x60"]
    assert Decimal(product["offers"]["price"]) == item.price and product["offers"]["priceCurrency"] == "USD" and product["sku"] == "tent-40x60"
    assert product["offers"]["businessFunction"].endswith("#LeaseOut")  # nobody buys the tent
    assert [step["item"] for step in way["itemListElement"]] == [
        "http://testserver/", "http://testserver/rentals", "http://testserver/rentals/tents", "http://testserver/rentals/tents/tent-40-by-60-ft",
    ]  # fmt: skip
    assert [step["position"] for step in way["itemListElement"]] == [1, 2, 3, 4]

    (questions,) = open_page(visitor, "/questions").data_of("FAQPage")
    assert len(questions["mainEntity"]) == 25
    for question in questions["mainEntity"]:
        answer = question["acceptedAnswer"]["text"]
        assert question["name"] and len(answer) > 80 and not re.search(r"\*\*|\]\(|<|\{", answer)


def test_text_in_structured_data_cannot_leave_its_block(ctx: Context) -> None:
    from app.website.view import safe_json

    text = safe_json({"name": "</script><script>alert(1)</script>"})
    assert "</script" not in text.lower() and "<" not in text


@pytest.mark.parametrize("words", ["by appointment", "Monday to Funday, 8 am to 6 pm", "Saturday to Monday, 8 am to 6 pm", ""])
def test_hours_in_other_words_are_left_out(words: str) -> None:
    assert data.opening_hours(words) is None


# ---------------------------------------------------------------- texts of the owner


def test_numbers_in_texts_follow_the_settings(ctx: Context) -> None:
    known = page_texts.facts(ctx)
    assert known["items"] == "46" and known["deposit"] == "40%" and known["trucks"] == "three" and known["exact_window"] == "$85"
    assert page_texts.fill("Pay {deposit}, and {typo} stays.", known) == "Pay 40%, and {typo} stays."


def test_every_word_in_braces_is_known(ctx: Context) -> None:
    known = page_texts.facts(ctx)
    for page in ALL_PAGES.values():
        for field in page.fields:
            assert set(re.findall(r"\{(\w+)\}", field.text)) <= known.keys(), f"{page.key}/{field.name}"
            assert len(field.text) <= field.most, f"{page.key}/{field.name} is longer than its own limit"
    for article in ctx.db.scalars(select(GuideArticle)):
        assert set(re.findall(r"\{(\w+)\}", article.body)) <= known.keys(), article.slug


def test_a_draft_is_seen_by_the_owner_only(company: CompanyFacts, visitor: Someone, owner: Someone) -> None:
    with work_in(company, Actor("Ingrid Solano", role=MemberRole.OWNER)) as ctx:
        page_texts.save_draft(ctx, "rentals/lead", "Everything stands dry in one hall.")
        assert page_texts.words_of(ctx, "rentals").has_drafts is False
    assert "one hall" not in open_page(visitor, "/rentals?preview=1").words()
    assert "one hall" not in open_page(owner, "/rentals").words()
    assert "one hall" not in open_page(Someone(company, MemberRole.OFFICE), "/rentals?preview=1").words()
    assert "one hall" in open_page(owner, "/rentals?preview=1").words()


def test_a_published_text_is_visible_at_once_and_the_old_one_is_kept(company: CompanyFacts, visitor: Someone) -> None:
    original = ALL_PAGES["rentals"].by_name["headline"].text
    with work_in(company) as ctx:
        ingrid = ctx.db.scalars(select(Member).where(Member.role == MemberRole.OWNER)).one()
        actor = Actor(ingrid.name, member_id=ingrid.id, role=ingrid.role)
    with work_in(company, actor) as ctx:
        page_texts.save_draft(ctx, "rentals/headline", "Come and count.")
        page_texts.publish(ctx, "rentals/headline")
    page = open_page(visitor, "/rentals")
    assert page.headings[0] == (1, "Come and count.")
    with work_in(company, actor) as ctx:
        page_texts.publish(ctx, "rentals/headline", "Count again.")
        versions = page_texts.history(ctx, "rentals/headline")
        assert [version["value"] for version in versions] == ["Count again.", "Come and count.", original]
        assert versions[0]["by"] == "Ingrid Solano" and versions[-1]["at"] is None
        # Back to the original is just another step forward.
        page_texts.publish(ctx, "rentals/headline", original)
        said = list(ctx.db.scalars(select(Activity).where(Activity.subject == "page_text").order_by(Activity.id)))
        assert len(said) == 3 and (said[0].old, said[0].new) == (original, "Come and count.")
    assert open_page(visitor, "/rentals").headings[0][1].split() == original.split()


@pytest.mark.parametrize(
    ("key", "value", "code"),
    [
        ("rentals/headline", "  ", "empty_text"),
        ("rentals/headline", "x" * 400, "long_text"),
        ("rentals/title", "Two\nlines", "one_line"),
        ("idea/wedding/picture", "999999", "wrong_picture"),
        ("idea/wedding/picture", "../../.env", "wrong_picture"),
        ("rentals/nothing", "Hello", "not_found"),
        ("nothing/headline", "Hello", "not_found"),
        ("headline", "Hello", "not_found"),
    ],
)
def test_a_text_that_cannot_be_right_is_refused(ctx: Context, key: str, value: str, code: str) -> None:
    with pytest.raises(AppError) as problem:
        page_texts.save_draft(ctx, key, value)
    assert problem.value.code == code


def test_a_private_file_never_becomes_a_picture_of_the_website(ctx: Context) -> None:
    file = StoredFile(
        workspace_id=ctx.workspace_id, storage_key="x", name="passport.jpg", content_type="image/jpeg", size=10, sha256="0" * 64, audience="office",
        order_id=None, created_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(file)
    ctx.db.flush()
    with pytest.raises(AppError, match="not here any more"):
        page_texts.save_draft(ctx, "idea/wedding/picture", str(file.id))


@pytest.mark.parametrize(
    ("text", "html"),
    [
        ("One\nline.\n\nAnother **strong** one.", "<p>One line.</p><p>Another <strong>strong</strong> one.</p>"),
        ("- a [rule](/questions/rain)\n- b", '<ul><li>a <a href="/questions/rain">rule</a></li><li>b</li></ul>'),
        ("<script>alert(1)</script>", "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"),
        ("[click](javascript:alert(1))", "<p>[click](javascript:alert(1))</p>"),
        ('[x](/a"onclick="alert(1))', None),
        ("[x](https://example.com/?a=1&b=2)", '<p><a href="https://example.com/?a=1&amp;b=2">x</a></p>'),
    ],
)
def test_a_text_can_be_formatted_but_never_bring_a_script(text: str, html: str | None) -> None:
    result = str(formatted(text))
    assert html is None or result == html
    page = Page(result)
    assert "<script" not in result and not [link for link in page.links if "javascript" in link]
    assert not re.search(r"<[^>]*\son\w+=", result)


# ---------------------------------------------------------------- addresses


def test_an_old_address_leads_to_the_newest_one(company: CompanyFacts, visitor: Someone) -> None:
    with work_in(company) as ctx:
        item = ctx.db.scalars(select(Item).where(Item.code == "tent-40x60")).one()
        assert addresses.rename(ctx, item, "The Big One!") == "/rentals/tents/the-big-one"
    with work_in(company) as ctx:
        item = ctx.db.scalars(select(Item).where(Item.code == "tent-40x60")).one()
        assert addresses.rename(ctx, item, "wedding-tent") == "/rentals/tents/wedding-tent"
        group = ctx.db.scalars(select(ItemGroup).where(ItemGroup.code == "tents")).one()
        assert addresses.rename(ctx, group, "Tents & Walls") == "/rentals/tents-walls"
    # Every step of the way still arrives, with a single jump.
    for old in ("tents/tent-40-by-60-ft", "tents/the-big-one", "tents/wedding-tent"):
        answer = visitor.get(f"/rentals/{old}", 301)
        assert answer.headers["location"] == "/rentals/tents-walls/wedding-tent", old
    assert visitor.get("/rentals/tents", 301).headers["location"] == "/rentals/tents-walls"
    assert visitor.get("/rentals/tents/tent-20-by-20-ft", 301).headers["location"] == "/rentals/tents-walls/tent-20-by-20-ft"
    open_page(visitor, "/rentals/tents-walls/wedding-tent")
    # Back to the first name: no circle.
    with work_in(company) as ctx:
        item = ctx.db.scalars(select(Item).where(Item.code == "tent-40x60")).one()
        addresses.rename(ctx, item, "tent-40-by-60-ft")
    open_page(visitor, "/rentals/tents-walls/tent-40-by-60-ft")
    assert visitor.get("/rentals/tents-walls/wedding-tent", 301).headers["location"] == "/rentals/tents-walls/tent-40-by-60-ft"


def test_ideas_towns_and_articles_can_be_renamed_too(company: CompanyFacts, visitor: Someone) -> None:
    renamed = {}
    with work_in(company) as ctx:
        for row in (
            ctx.db.scalars(select(EventIdea).where(EventIdea.code == "gala")).one(),
            ctx.db.scalars(select(Zone).where(Zone.code == "julian")).one(),
            ctx.db.scalars(select(GuideArticle).where(GuideArticle.slug == "rain")).one(),
        ):
            old = addresses.path_of(ctx, row)
            renamed[old] = addresses.rename(ctx, row, f"Ein schöner Name {row.id}")
    for old, new in renamed.items():
        assert new.rsplit("/", 1)[1].startswith("ein-schoner-name-")
        assert visitor.get(old, 301).headers["location"] == new
        open_page(visitor, new)
    # Links on other pages use the new address at once.
    links = {link for path in ("/", "/event-ideas", "/areas", "/questions") for link in open_page(visitor, path).links}
    assert not links & renamed.keys()


def test_two_pages_never_share_an_address(ctx: Context) -> None:
    item = ctx.db.scalars(select(Item).where(Item.code == "sofa")).one()
    with pytest.raises(AppError) as taken:
        addresses.rename(ctx, item, "armchair")
    assert taken.value.status == 409 and taken.value.fields
    with pytest.raises(AppError) as empty:
        addresses.rename(ctx, item, " !? ")
    assert empty.value.code == "empty_address"


# ---------------------------------------------------------------- rental items


def test_every_item_has_a_picture_words_and_company(ctx: Context) -> None:
    items = load_catalog(ctx).items
    assert items.keys() == ITEM_PICTURES.keys()
    for code in items:
        for name in (
            f"day-{code}.avif",
            f"day-{code}-small.avif",
            f"day-{code}.webp",
            f"evening-{code}.avif",
            f"evening-{code}-small.avif",
            f"evening-{code}.webp",
        ):
            assert (PUBLIC / "pictures" / "items" / name).is_file(), name
        assert (PUBLIC / "pictures" / "share" / "items" / f"{code}.jpg").is_file()
    assert {other for others in GOES_WITH.values() for other in others} <= items.keys()


def test_free_days_know_the_delivery_and_the_cleaning(company: CompanyFacts, visitor: Someone) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx, 2)
        item = load_catalog(ctx).items["tent-40x80"]
        assert item.owned == 2 and item.cleaning_days == 2
    for number in range(2):
        book(company, pieces_only(day, {"tent-40x80": 1}), f"guest{number}@example.com")
    with work_in(company) as ctx:
        free = {one.day: one for week in free_weeks(ctx, load_catalog(ctx).items["tent-40x80"]) for one in week}
    # The two events use the tents from Friday to Sunday and need two days of cleaning. Another event has to stay clear of
    # that on both sides, with its own delivery, pickup and cleaning.
    taken = [found for found, one in free.items() if one.free == 0]
    assert taken == [day + timedelta(days=step) for step in range(-4, 5)]
    assert all(free[found].level == "full" for found in taken) and free[day + timedelta(days=7)].free == 2
    page = open_page(visitor, "/rentals/tents/tent-40-by-80-ft")
    assert page.html.count('class="day is-full"') == len(taken)


def test_the_number_for_guests_is_the_number_in_the_plan(ctx: Context, visitor: Someone) -> None:
    """The page and the planner must never tell two different things."""
    items = load_catalog(ctx).items
    for guests in (40, 80, 120, 200):
        counts = bill(document(saturday(ctx), guests=guests).drawing())
        for code in ("table-round-60", "chair-chiavari", "cloth-round-120", "buffet-counter"):
            assert need(ctx, items[code], guests).count == counts.get(code, 0), (code, guests)
    small = need(ctx, items["tent-20x20"], 120)
    assert small.count == 0 and small.other is items["tent-40x60"] and "another one" in small.words
    page = open_page(visitor, "/rentals/tables/round-table-60-inch?guests=80")
    assert "For 80 guests we usually plan 10." in page.words() and page.fields["guests"] == "80"
    for nonsense in ("abc", "-5", "99999999999", "", "0"):
        assert page.title == open_page(visitor, f"/rentals/tables/round-table-60-inch?guests={nonsense}").title


def test_the_table_of_tents_follows_the_planning_rules(ctx: Context) -> None:
    rows = {row.item.code: row for row in tent_table(ctx)}
    assert len(rows) == 9
    # The numbers of the brief: 12 ft between round tables is comfortable, 10 ft is close.
    assert [rows[code].close for code in ("tent-20x20", "tent-40x40", "tent-40x60", "tent-40x80")] == [32, 128, 192, 256]
    assert rows["tent-40x60"].comfortable == 120
    assert all(row.comfortable <= row.close <= row.standing for row in rows.values())


def test_an_item_that_is_not_offered_has_no_page(company: CompanyFacts, visitor: Someone) -> None:
    with work_in(company) as ctx:
        ctx.db.scalars(select(Item).where(Item.code == "sofa")).one().is_active = False
        forget_catalog(ctx)
    open_page(visitor, "/rentals/chairs-and-sofas/sofa-for-three", 404)
    assert "/rentals/chairs-and-sofas/sofa-for-three" not in open_page(visitor, "/rentals/chairs-and-sofas").links


# ---------------------------------------------------------------- ideas and towns


def test_every_idea_shows_the_price_that_the_planner_gives(visitor: Someone, ctx: Context) -> None:
    from app.website.view import TEMPLATES

    big = TEMPLATES.filters["big_price"]
    assert [idea.answers["guests"] for idea in IDEAS] == [120, 200, 40, 300, 80, 160]
    for idea in IDEAS:
        page = open_page(visitor, f"/event-ideas/{idea.slug}")
        link = next(link for link in page.links if link.startswith("/plan?") and f"guests={idea.answers['guests']}" in link)
        said = dict(part.split("=", 1) for part in link.split("?")[1].split("&"))
        assert said["kind"] == idea.answers["kind"]
        answers = {"event_date": first_saturday(ctx.today).isoformat(), "zip": "92024"} | idea.answers
        total = visitor.post("/api/plans/draw", answers)["price"]["total"]
        shown = re.sub(r"<[^>]+>", "", str(big(Decimal(total))))
        assert shown in page.words(), (idea.slug, total)


def test_every_town_has_its_own_words(visitor: Someone, ctx: Context) -> None:
    pages = {town.slug: open_page(visitor, f"/areas/{town.slug}") for town in ctx.db.scalars(select(Zone))}
    assert len(pages) == 8
    texts = [{field.text for field in page.fields if len(field.text) > 60} for key, page in ALL_PAGES.items() if key.startswith("area/")]
    assert len(texts) == 8
    for number, own in enumerate(texts):
        others = set().union(*(other for place, other in enumerate(texts) if place != number))
        assert own and not own & others, "Two towns share a text"


# ---------------------------------------------------------------- contact


def test_a_message_arrives_without_javascript(company: CompanyFacts, visitor: Someone) -> None:
    form = {
        "text": "We plan a small fair for our neighborhood.", "kind": "school-festival", "guests": "420", "date": "2027-06-12", "zip": "92025",
        "name": "Ravi Menon", "email": "Ravi@Example.com", "phone": "",
    }  # fmt: skip
    answer = visitor.ask("POST", "/contact", status=303, data=None, **{"content": "&".join(f"{k}={v}" for k, v in form.items()), "headers": FORM})
    assert answer.headers["location"] == "/contact?sent=1"
    assert "Draw an event" in open_page(visitor, "/contact?sent=1").words()
    with work_in(company) as ctx:
        (message,) = ctx.db.scalars(select(Inquiry))
        assert (message.source, message.name, message.email) == ("website", "Ravi Menon", "ravi@example.com")
        assert message.answers == {"kind": "school-festival", "guests": 420, "event_date": "2027-06-12", "zip": "92025"}


FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def test_after_a_mistake_the_form_keeps_every_word(company: CompanyFacts, visitor: Someone) -> None:
    body = "text=A+party+%3Cb%3Ein%3C%2Fb%3E+June&kind=evening-gala&guests=many&zip=92&name=R&email=ravi%40&phone=call+me"
    page = Page(visitor.ask("POST", "/contact", status=422, content=body, headers=FORM).text)
    assert page.fields["text"] == "A party <b>in</b> June" and page.fields["guests"] == "many" and page.fields["email"] == "ravi@"
    assert [has["name"] for _, has in page.marked if "aria-invalid" in has] == ["guests", "zip", "name", "email", "phone"]
    assert "Please write a number." in page.words() and "A ZIP code has five digits." in page.words()
    assert page.html.count("autofocus") == 1  # the first problem
    with work_in(company) as ctx:
        assert not list(ctx.db.scalars(select(Inquiry)))


def test_the_planner_hands_its_answers_over(visitor: Someone) -> None:
    page = open_page(visitor, "/contact?large=1&guests=420&date=2027-06-12&zip=92024&kind=company-picnic")
    assert (page.fields["guests"], page.fields["date"], page.fields["zip"]) == ("420", "2027-06-12", "92024")
    assert 'value="company-picnic" selected' in page.html
    nonsense = open_page(visitor, "/contact?guests=%3Cscript%3E&date=soon&zip=1&kind=war")
    assert (nonsense.fields["guests"], nonsense.fields["date"], nonsense.fields["zip"]) == ("", "", "")


def test_nobody_can_flood_the_inbox(visitor: Someone, set_env: Callable[..., None]) -> None:
    set_env(LIMIT_MESSAGES=2, TRUST_PROXY="true")
    body = "text=Hello+there&name=Ravi+Menon&email=ravi%40example.com"
    headers = FORM | {"X-Forwarded-For": "203.0.113.9"}
    states = [visitor.ask("POST", "/contact", status=(303, 429), content=body, headers=headers).status_code for _ in range(4)]
    assert states == [303, 303, 429, 429]


# ---------------------------------------------------------------- the page about this project


def test_the_page_about_this_project_follows_the_settings(visitor: Someone, set_env: Callable[..., None]) -> None:
    words = open_page(visitor, "/about-this-project").words()
    assert "TabaTab" in words and "Simple rules" in words and "No money moves." in words
    set_env(AI_PROVIDER="claude")
    assert "Claude reads the messages" in open_page(visitor, "/about-this-project").words()
