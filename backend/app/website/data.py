"""Structured data for search engines: the company, its items and its answers in the words of schema.org."""

import re
from collections.abc import Iterable, Sequence
from typing import Any

from app.models import GuideArticle, Item, Zone
from app.services.company_settings import Business

type Data = dict[str, Any]
CONTEXT = "https://schema.org"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def opening_hours(text: str) -> Data | None:
    """ "Monday to Saturday, 8 am to 6 pm" for machines. Hours in other words are left out and never guessed."""
    found = re.fullmatch(r"(\w+) to (\w+), (\d{1,2}) (am|pm) to (\d{1,2}) (am|pm)", text.strip())
    if not found or found[1] not in DAYS or found[2] not in DAYS or DAYS.index(found[1]) > DAYS.index(found[2]):
        return None
    opens, closes = (f"{int(hour) % 12 + (12 if half == 'pm' else 0):02d}:00" for hour, half in ((found[3], found[4]), (found[5], found[6])))
    days = DAYS[DAYS.index(found[1]) : DAYS.index(found[2]) + 1]
    return {"@type": "OpeningHoursSpecification", "dayOfWeek": list(days), "opens": opens, "closes": closes}


def address_of(business: Business) -> Data:
    """ "San Diego, CA 92111" becomes town, state and ZIP code."""
    found = re.fullmatch(r"(.+), ([A-Z]{2}) (\d{5})", business.city)
    town, state, code = found.groups() if found else (business.city, "CA", "")
    return {
        "@type": "PostalAddress", "streetAddress": business.street, "addressLocality": town, "addressRegion": state, "postalCode": code, "addressCountry": "US",
    }  # fmt: skip


def company(business: Business, zones: Iterable[Zone], site: str) -> Data:
    hours = opening_hours(business.hours)
    return {
        "@context": CONTEXT, "@type": "LocalBusiness", "@id": f"{site}/#company", "name": business.name, "url": f"{site}/", "telephone": business.phone,
        "email": business.email, "image": f"{site}/pictures/share.jpg", "address": address_of(business), "areaServed": [zone.name for zone in zones],
        "description": "Rental of tents, tables, chairs, floors and lights, with delivery and setup.",
        **({"openingHoursSpecification": hours} if hours else {}),
    }  # fmt: skip


def product(item: Item, group: str, path: str, picture: str, site: str) -> Data:
    """One rental item. The price is the rental price, so the offer says that it is a lease and not a sale."""
    return {
        "@context": CONTEXT, "@type": "Product", "name": item.name, "description": item.summary, "sku": item.code, "category": group,
        **({"image": f"{site}{picture}"} if picture else {}),
        "offers": {
            "@type": "Offer", "price": f"{item.price:.2f}", "priceCurrency": "USD", "url": f"{site}{path}", "availability": f"{CONTEXT}/InStock",
            "businessFunction": "http://purl.org/goodrelations/v1#LeaseOut", "seller": {"@id": f"{site}/#company"},
        },
    }  # fmt: skip


def plain(text: str) -> str:
    """A text of the guide without its signs for links, lists and strong words."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\s+", " ", re.sub(r"\*\*|(?m:^- )", "", text)).strip()


def questions(articles: Sequence[tuple[GuideArticle, str]]) -> Data:
    return {
        "@context": CONTEXT, "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": article.title, "acceptedAnswer": {"@type": "Answer", "text": plain(body)}} for article, body in articles
        ],
    }  # fmt: skip


def breadcrumbs(crumbs: Sequence[tuple[str, str]], site: str) -> Data:
    return {
        "@context": CONTEXT, "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": number, "name": name, "item": f"{site}{path}"} for number, (name, path) in enumerate(crumbs, 1)
        ],
    }  # fmt: skip
