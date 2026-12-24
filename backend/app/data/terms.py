"""The terms of the contract in plain words. Every number comes from the settings, and every deadline is a real day.

They are an example for a concept project. A real company has to show its own terms to a lawyer first.
"""

from datetime import date, timedelta

from app.core.clock import day_text
from app.domain.orders import balance_due_on
from app.domain.prices import percent
from app.services.company_settings import Terms

# Requirements for tents of the City of San Diego, read on 24 December 2026
PERMIT_PAGE = "https://www.sandiego.gov/sites/default/files/2023-12/tentmemreq.pdf"


def permit_note(tent_sqft: int) -> str:
    """Only for large tents. A hint and never advice about the law."""
    if tent_sqft <= 400:
        return ""
    return (
        f"Your tents cover {tent_sqft:,} sq ft. In San Diego a tent above 400 sq ft usually needs a permit of the fire department, and other towns have "
        "their own rules. Ask at least two weeks before the event. This is a reminder and not legal advice."
    )


def terms_for(terms: Terms, event_date: date, delivery_day: date, pickup_day: date, tent_sqft: int, has_waiver: bool) -> list[tuple[str, str]]:
    """Title and text of every section."""
    booking, cancel = terms.booking, terms.cancel
    full_until, half_until = event_date - timedelta(days=cancel.full_refund_days), event_date - timedelta(days=cancel.half_deposit_days)
    due = day_text(balance_due_on(delivery_day, booking.balance_due_days), year=True)
    waiver = (
        "You have booked the damage waiver, so repairs are on us. It does not cover pieces that do not come back."
        if has_waiver
        else "A repair costs what it costs us. You can add the damage waiver until the day before the delivery."
    )
    sections = [
        ("What you rent", f"Everything on the list, from {day_text(delivery_day)} to {day_text(pickup_day, year=True)}. It stays our property."),
        (
            "What it costs",
            f"The total on the list, with tax. {percent(booking.deposit_percent)} are due now, and the rest is due on {due}. If the event is less than "
            f"{booking.full_payment_days} days away, everything is due now. There are no other fees.",
        ),
        (
            "If you cancel",
            f"Until {day_text(full_until, year=True)} you get everything back. Until {day_text(half_until, year=True)} we keep half of the deposit. "
            "After that day nothing comes back, because nobody else can take your date any more.",
        ),
        (
            "If you change the plan",
            "You can change it until the rest is due, as long as the new pieces are free. The price follows the plan, up or down. We both see the difference "
            "before it counts.",
        ),
        (
            "Delivery and pickup",
            "Somebody has to be there and show us the place. The way from the truck needs 3 ft of width and no steps that you have not told us about. "
            "Please mark water pipes and cables in the ground. We cannot see them.",
        ),
        (
            "Weather",
            "Rain is fine. If wind of more than 35 miles per hour is forecast, we do not put up a tent, and an empty tent has to be left. Then we look for "
            "another day together, or you get your money back.",
        ),
        (
            "While it is with you",
            "Keep open fire, grills and heaters 10 ft away from every tent. Please do not move the tent, its stakes or its weights. A few crumbs are fine.",
        ),
        (
            "Damage and loss",
            f"Normal use costs nothing. {waiver} A piece that is gone costs what a new one costs. We send you a photo and the price first, and you can answer "
            "before we charge anything.",
        ),
        ("The plan", "The drawing helps with planning. It is not a safety check, and it does not replace a permit."),
    ]
    note = permit_note(tent_sqft)
    return [*sections, *([("Permit", note)] if note else [])]
