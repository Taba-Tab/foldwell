"""A phone without a signal sends the work of a whole delivery twice."""

from collections import Counter

from sqlalchemy import func, select

from app.domain.crew import step_words
from app.domain.orders import STATE_WORDS
from app.models import Activity, CrewAction, Order, Stop, StopState
from app.services.context import work_in
from app.services.proof.people import FIRST, on_the_road, small_event
from app.services.proof.stage import REFUSED, WON, Stage


def no_signal(stage: Stage) -> None:
    delivery = on_the_road(stage, small_event(stage, FIRST))
    crew, order_id, wanted = delivery.crew, delivery.event.order_id, len(delivery.actions)
    stage.begin(
        f"{crew.name} has set up a birthday for 40 guests in a valley without a signal. "
        f"{wanted} actions wait on the phone: loaded, on the way, arrived, set up, and the signature of {FIRST}."
    )
    stage.sent("The signal is back. The phone sends everything, gets no answer, and sends everything again.")
    answers = stage.together(crew.ask("POST", "/crew/actions", {"reports": delivery.actions}) for _ in range(2))
    outcomes = [Counter(result["outcome"] for result in answer.body.get("results", [])) for answer in answers]
    for name, answer, outcome in zip(("First sending", "Second sending"), answers, outcomes, strict=True):
        stage.lane(name, answer.start, answer.end, f"{outcome['saved']} new, {outcome['known']} known", WON if outcome["saved"] else REFUSED)
    saved, known = (sum(outcome[name] for outcome in outcomes) for name in ("saved", "known"))
    stage.told(f"{wanted * 2} actions arrive. {saved} are new and count. The numbers of the other {known} are known already, so they change nothing.")
    with work_in(stage.company) as ctx:
        stop, order = ctx.db.get_one(Stop, (ctx.workspace_id, delivery.stop.id)), ctx.db.get_one(Order, (ctx.workspace_id, order_id))
        history = select(func.count()).select_from(Activity).where(Activity.subject == "order", Activity.subject_id == order_id)
        signatures = select(func.count()).select_from(CrewAction).where(CrewAction.stop_id == stop.id, CrewAction.kind == "sign")
        stage.told(f"The office sees one delivery, signed by {stop.signed_by}. The order is “{STATE_WORDS[order.state].lower()}”.")
        stage.count("Actions that count", wanted, saved)
        stage.count("Repeated actions without any effect", wanted, known)
        stage.count("Finished deliveries in the history", 1, ctx.db.scalar(history.where(Activity.new == step_words(StopState.DONE, False))))
        stage.count("Signatures", 1, ctx.db.scalar(signatures))
