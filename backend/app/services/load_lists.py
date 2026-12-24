"""The load list of a truck and the setup plan of a stop, as PDF. For the crew, so without any price."""

from sqlalchemy import select

from app.core.clock import day_text
from app.core.errors import not_found
from app.documents import papers
from app.documents.papers import LoadLine, LoadStop
from app.domain.crew import pack_words
from app.domain.trucks import hours
from app.models import Stop, StopState, Trip, Truck
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.documents import facts_of
from app.services.trucks import StopFacts, crew_of, place_notes, stop_facts, trip_plan


def load_stop(ctx: Context, facts: StopFacts) -> LoadStop:
    catalog, order = load_catalog(ctx), facts.order
    ordered = sorted(facts.counts.items(), key=lambda pair: catalog.priced[pair[0]].position)
    notes = place_notes(order.place)
    if facts.document.answers.options.set_up_furniture and not facts.is_pickup:
        notes.append("Set up tables and chairs as well. It is booked.")
    return LoadStop(
        facts=facts_of(ctx, order),
        is_pickup=facts.is_pickup,
        window=(facts.stop.window_start, facts.stop.window_end),
        place=facts.zone.name if facts.zone and facts.zone.name not in order.address else "",
        phone=facts.customer.phone if facts.customer else "",
        notes=notes,
        lines=[LoadLine(code, catalog.names[code], count, pack_words(code, count)) for code, count in ordered],
    )


def load_list_pdf(ctx: Context, trip_id: int) -> tuple[bytes, str]:
    """Returns the PDF and its name."""
    trip = ctx.db.get(Trip, (ctx.workspace_id, trip_id))
    if trip is None:
        raise not_found("trip")
    truck = ctx.db.get_one(Truck, (ctx.workspace_id, trip.truck_id))
    stops = ctx.db.scalars(select(Stop).where(Stop.trip_id == trip.id, Stop.state != StopState.CANCELLED).order_by(Stop.position, Stop.id))
    facts, crew = stop_facts(ctx, stops), crew_of(ctx, [trip.id]).get(trip.id, [])
    plan = trip_plan(ctx, truck, trip, facts, len(crew))
    load = f"{plan.most.volume:,.0f} of {truck.volume_cuft:,} cu ft, {plan.most.weight:,.0f} of {truck.weight_lb:,} lb, about {hours(plan.work)} of work."
    names = ", ".join(member.name for member in crew)
    pdf = papers.load_list(truck.name, trip.day, names, [load_stop(ctx, fact) for fact in facts], ctx.terms.business, load)
    return pdf, f"Load list {truck.name}, {day_text(trip.day, year=True)}.pdf"


def setup_plan_pdf(ctx: Context, stop: Stop) -> tuple[bytes, str]:
    facts = stop_facts(ctx, [stop])[0]
    return papers.setup_plan(load_stop(ctx, facts)), f"Setup plan F-{facts.order.number}.pdf"
