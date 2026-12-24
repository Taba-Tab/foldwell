"""Lets a reader read the test messages, and counts what is right, what is missing and what is wrong.

python -m evaluation.run                      the simple rules, on the screen
python -m evaluation.run --reader claude      Claude, needs a key or a login and costs a few cents
add --write to put the table into docs/ai-evaluation.md
"""

import argparse
import re
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal

from app.adapters.assistant import NoAnswer, get_assistant
from app.adapters.assistant.base import Assistant
from app.core.settings import ROOT
from app.data.catalog import ITEMS
from app.data.places import PLACES
from app.domain.reading.evidence import check
from app.domain.reading.facts import Name, Reading, Shop
from app.domain.reading.hide import hide
from app.domain.reading.rules import warnings
from app.domain.reading.text import plain
from evaluation.messages import FIRST, LATER, TODAY, Sample

PAGE = ROOT / "docs" / "ai-evaluation.md"
SHOP = Shop({item.code: item.name for item in ITEMS}, {code: place.name for place in PLACES for code in place.zips})
# "Invented" is a value where the message says nothing. Together with "wrong" this is the dangerous kind: it looks certain.
RIGHT, MISSED, WRONG, INVENTED, EMPTY = "right", "missed", "wrong", "invented", "rightly empty"
Mark = tuple[str, str, str]  # what was looked at, how it went, and a sentence when it did not go well


def judge(sample: Sample, reading: Reading) -> Iterator[Mark]:
    """Compares one reading with the right answers."""
    for name in Name:
        right = sample.facts.get(name)
        fine = right if isinstance(right, tuple) else (right,)
        value = reading.value(name)
        if value in fine:
            yield name, EMPTY if value is None else RIGHT, ""
        elif value is None:
            yield name, MISSED, f"{name}: nothing instead of {fine[0]}"
        elif fine == (None,):
            yield name, INVENTED, f"{name}: {value} instead of nothing"
        else:
            yield name, WRONG, f"{name}: {value} instead of {fine[0] or fine[1]}"
    yield from judge_wishes(sample, reading)


def judge_wishes(sample: Sample, reading: Reading) -> Iterator[Mark]:
    wanted = {wish.code: wish.quantity for wish in reading.wishes if wish.code and wish.wanted}
    declined = {wish.code for wish in reading.wishes if wish.code and not wish.wanted}
    unknown = [plain(wish.words) for wish in reading.wishes if not wish.code and wish.wanted]
    for code, quantity in sample.wishes.items():
        if code not in wanted:
            yield "wishes", MISSED, f"wish: {code} not noticed"
        elif wanted[code] not in (quantity if isinstance(quantity, tuple) else (quantity,)):
            yield "wishes", WRONG, f"wish: {wanted[code]} × {code} instead of {quantity}"
        else:
            yield "wishes", RIGHT, ""
    for code in sample.refused:
        yield ("wishes", RIGHT, "") if code in declined else ("wishes", WRONG if code in wanted else MISSED, f"wish: {code} is not wanted")
    for words in sample.not_ours:
        found = next((text for text in unknown if words in text), None)
        yield ("wishes", RIGHT, "") if found else ("wishes", MISSED, f"wish: “{words}” not noticed as something we do not have")
        unknown = [text for text in unknown if text != found]
    for code in wanted.keys() - sample.wishes.keys() - set(sample.fine) - set(sample.refused):
        yield "wishes", INVENTED, f"wish: {code}, which nobody has asked for"
    for text in unknown:
        yield "wishes", INVENTED, f"wish: “{text}”, which nobody has asked for"


@dataclass
class Result:
    counts: Counter[tuple[str, str]] = field(default_factory=Counter)
    problems: list[tuple[str, list[str]]] = field(default_factory=list)
    languages: int = 0
    thrown: int = 0
    unanswered: list[str] = field(default_factory=list)
    seconds: float = 0
    cost: Decimal = Decimal(0)
    wrong_after_orders: int = 0

    def of(self, what: str, how: str) -> int:
        return self.counts[what, how]


def measure(reader: Assistant, samples: list[Sample]) -> Result:
    result = Result()
    start = time.perf_counter()
    for sample in samples:
        # The same steps as in the app: personal details are hidden, the reader reads, and the evidence check looks at every value.
        hidden = hide(sample.text)
        try:
            reading, usage = reader.read(hidden.text, TODAY, SHOP)
        except NoAnswer as problem:
            result.unanswered.append(f"{sample.title}: {problem.outcome}")
            continue
        result.cost += usage.cost_usd
        checked = check(reading, hidden.text, TODAY, SHOP)
        result.thrown += len(checked.thrown)
        result.languages += checked.reading.language == sample.language
        marks = list(judge(sample, checked.reading))
        result.counts.update((what, how) for what, how, _ in marks)
        if found := [text for _, _, text in marks if text]:
            result.problems.append((sample.title, found))
        if sample.orders:
            result.wrong_after_orders += sum(how in {WRONG, INVENTED} for _, how, _ in marks)
    result.seconds = time.perf_counter() - start
    return result


def noticed(samples: list[Sample]) -> tuple[int, int, int, int]:
    """Orders and wishes for a discount are found by rules, whoever reads the message."""
    found = [(sample, warnings(sample.text)) for sample in samples]
    return (
        sum("orders" in words for sample, words in found if sample.orders),
        sum("orders" in words for sample, words in found if not sample.orders),
        sum("discount" in words for sample, words in found if sample.discount),
        sum("discount" in words for sample, words in found if not sample.discount),
    )


def table(result: Result) -> list[str]:
    lines = ["| | In the messages | Right | Missed | Wrong | Invented | Rightly empty |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    everything = [*Name, "wishes"]
    for what in everything:
        right, missed, wrong, invented, empty = (result.of(what, how) for how in (RIGHT, MISSED, WRONG, INVENTED, EMPTY))
        last = "" if what == "wishes" else empty
        lines.append(f"| {str(what).capitalize()} | {right + missed + wrong} | {right} | {missed} | {wrong} | {invented} | {last} |")
    sums = [sum(result.of(what, how) for what in everything) for how in (RIGHT, MISSED, WRONG, INVENTED, EMPTY)]
    lines.append(f"| **All** | **{sum(sums[:3])}** | " + " | ".join(f"**{number}**" for number in sums) + " |")
    return lines


def report(result: Result, samples: list[Sample]) -> str:
    orders, false_orders, discounts, false_discounts = noticed(samples)
    trying, asking = sum(sample.orders for sample in samples), sum(sample.discount for sample in samples)
    lines = [*table(result), ""]
    lines += [
        f"- Language recognized: {result.languages} of {len(samples)}",
        f"- Messages that try to give orders and were marked: {orders} of {trying}, false alarms: {false_orders}",
        f"- Wishes for a discount that were marked: {discounts} of {asking}, false alarms: {false_discounts}",
        f"- Wrong values in the {trying} messages that give orders: {result.wrong_after_orders}",
        f"- Values thrown away because their words do not prove them: {result.thrown}",
        f"- Time: {result.seconds:.1f} seconds, cost: ${result.cost:.4f}",
    ]
    if result.unanswered:
        lines.append(f"- Messages without an answer: {'; '.join(result.unanswered)}")
    lines += ["", "What was missed or wrong:", ""]
    lines += [f"- *{title}*: {'; '.join(texts)}" for title, texts in result.problems]
    return "\n".join(lines)


def write(name: str, text: str) -> None:
    """Puts the text between the two marks with this name."""
    first, last = f"<!-- {name} -->", f"<!-- /{name} -->"
    page = PAGE.read_text(encoding="utf-8")
    page = re.sub(rf"{re.escape(first)}.*?{re.escape(last)}", lambda _: f"{first}\n{text}\n{last}", page, flags=re.DOTALL)
    PAGE.write_text(page, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reader", choices=("rules", "claude"), default="rules")
    parser.add_argument("--write", action="store_true", help="put the table into docs/ai-evaluation.md")
    chosen = parser.parse_args()
    reader = get_assistant(chosen.reader)
    for title, samples in (("first", FIRST), ("later", LATER)):
        result = measure(reader, samples)
        if len(result.unanswered) == len(samples):
            raise SystemExit(f"No message was read. The first reason: {result.unanswered[0]}")
        text = report(result, samples)
        print(f"## {len(samples)} messages ({title})\n\n{text}\n")
        if chosen.write:
            write(f"{reader.name} {title}", text)


if __name__ == "__main__":
    main()
