"""The few signs that a text of the owner may use: paragraphs, lists with "- ", [links](/address) and **strong** words.

Everything else is shown as it was typed. Afterwards nh3 looks at the result once more, so no text can ever bring a script.
"""

import re

import nh3
from markupsafe import Markup, escape

ALLOWED = {"p", "ul", "li", "a", "strong"}


def inline(text: str) -> str:
    safe = str(escape(text))
    safe = re.sub(r"\[([^\]]+)\]\(((?:/|https://|mailto:|tel:)[^\s)]*)\)", r'<a href="\2">\1</a>', safe)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", safe)


def formatted(text: str) -> Markup:
    parts: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if lines and all(line.startswith("- ") for line in lines):
            parts.append("<ul>" + "".join(f"<li>{inline(line[2:])}</li>" for line in lines) + "</ul>")
        elif lines:
            parts.append(f"<p>{inline(' '.join(lines))}</p>")
    clean = nh3.clean("".join(parts), tags=ALLOWED, attributes={"a": {"href"}}, url_schemes={"https", "mailto", "tel"}, link_rel=None)
    return Markup(clean)  # noqa: S704
