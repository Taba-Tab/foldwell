"""A customer tries to open the event, the contract and the photo of another customer."""

from uuid import uuid4

from sqlalchemy import func, select, text

from app.core.database import Role
from app.models import Base, Order
from app.services.context import Actor, work_in
from app.services.crew import add_photo
from app.services.proof.people import FIRST, SECOND, arrive, pay, small_event
from app.services.proof.stage import REFUSED, WON, WRONG, Answer, Stage
from app.services.stand_in import PHOTOS

READABLE = "SELECT table_name FROM information_schema.role_table_grants WHERE grantee = current_user AND privilege_type = 'SELECT'"


def foreign_order(stage: Stage) -> None:
    owner, stranger = small_event(stage, FIRST), small_event(stage, SECOND)
    pay(owner)
    arrive(stage, FIRST, owner.paid)
    with work_in(stage.company) as ctx:
        photo = add_photo(ctx, uuid4(), owner.order_id, None, "setup", (PHOTOS / "setup-garden-wedding.webp").read_bytes(), "Everything stands")
        owner_id, stranger_id = (ctx.db.get_one(Order, (ctx.workspace_id, one.order_id)).customer_id for one in (owner, stranger))
        photo_id = photo.file_id
    event = f"/portal/events/{owner.order_id}"
    contract = next(paper["file"] for paper in owner.person.get(event)["documents"] if paper["file"].startswith("contract"))
    places = {"Event": event, "Contract": f"{event}/documents/{contract}", "Photo": f"/portal/files/{photo_id}"}
    stage.begin(f"{FIRST} and {SECOND} are both signed in, each with their own event. {SECOND} has found the direct links to the other event.")
    stage.sent(f"{SECOND} opens three of them: the event, its contract and its photo.")
    refused = stage.together(stranger.person.ask("GET", path) for path in places.values())
    show(stage, "Stranger", places, refused, 404)
    stage.told(f"Three times “not found”. The words for the event: “{refused[0].message}”")
    nowhere = stranger.person.send("GET", f"/portal/events/{owner.order_id + 1_000_000}")
    stage.sent(f"{FIRST} opens the same three addresses.")
    opened = stage.together(owner.person.ask("GET", path) for path in places.values())
    show(stage, "Owner", places, opened, 200)
    stage.told(f"Everything is there: the event, a contract of {size(opened[1])} and a photo of {size(opened[2])}.")
    stage.sent("Then we leave the app out. We ask the database for every row of this order, with the rights of the portal, and name no customer.")
    foreign, own = rows_of(stage, stranger_id, owner.order_id), rows_of(stage, owner_id, owner.order_id)
    stage.told(f"For {SECOND} it finds {foreign} rows, for {FIRST} {own}.")
    stage.count("“Not found” for the stranger", 3, sum(answer.status == 404 for answer in refused))
    stage.count("The same words as for an event that does not exist", nowhere.message, refused[0].message)
    stage.count("Addresses that work for the owner", 3, sum(answer.status == 200 for answer in opened))
    stage.count("Rows from the database for the stranger", 0, foreign)


def show(stage: Stage, who: str, places: dict[str, str], answers: list[Answer], wanted: int) -> None:
    words, tone = ("not found", REFUSED) if wanted == 404 else ("opens", WON)
    for name, answer in zip(places, answers, strict=True):
        is_right = answer.status == wanted
        stage.lane(f"{who}: {name.lower()}", answer.start, answer.end, words if is_right else f"answer {answer.status}", tone if is_right else WRONG)


def size(answer: Answer) -> str:
    return f"{len(answer.body) // 1024} KB" if isinstance(answer.body, bytes) else "0 KB"


def rows_of(stage: Stage, customer_id: int | None, order_id: int) -> int:
    """Counts the rows of an order in every table that the portal may read. Only the walls of the database stand in the way."""
    found = 0
    with work_in(stage.company, Actor("Customer", customer_id=customer_id), Role.PORTAL) as ctx:
        for name in ctx.db.scalars(text(READABLE)).all():
            table = Base.metadata.tables[name]
            column = table.c.id if name == "orders" else table.c.get("order_id")
            if column is not None:
                found += ctx.db.scalar(select(func.count()).select_from(table).where(column == order_id)) or 0
    return found
