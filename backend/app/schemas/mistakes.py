"""What Pydantic finds, in the words of this app. Forms, plain pages and imported lists all say the same."""

from decimal import Decimal
from typing import Any

MISTAKES = {
    "missing": "This is missing.",
    "extra_forbidden": "The app does not know this field.",
    "string_pattern_mismatch": "This does not look right.",
    "string_too_short": "This is too short.",
    "string_too_long": "This is too long. {max_length} characters at most.",
    "greater_than": "This has to be more than {gt}.",
    "greater_than_equal": "At least {ge}, please.",
    "less_than_equal": "{le} at most, please.",
    "decimal_max_places": "Two digits after the point at most.",
    "int_from_float": "Please enter a whole number.",
    "literal_error": "Please choose one of these.",
    "enum": "Please choose one of these.",
}
KINDS = {"decimal": "Please enter a number.", "int": "Please enter a whole number.", "float": "Please enter a number.", "date": "Please enter a date."}


def field_words(error: Any) -> tuple[str, str]:
    """The place of the mistake and a sentence without technical words."""
    where = error["loc"]
    # The first part says how the value came to us. A field may have the same name, so only the first one goes.
    places = [str(part) for part in (where[1:] if where and where[0] in ("body", "query", "path") else where)]
    kind = str(error["type"])
    if error.get("input") == "" and kind != "value_error":
        message = "Please fill this in."
    elif kind in MISTAKES:
        limits = {name: f"{limit:,}" if isinstance(limit, int | float | Decimal) else limit for name, limit in error.get("ctx", {}).items()}
        message = MISTAKES[kind].format_map(limits)
    else:
        message = KINDS.get(kind.split("_")[0]) or str(error["msg"]).removeprefix("Value error, ")
    return ".".join(places) or "form", message
