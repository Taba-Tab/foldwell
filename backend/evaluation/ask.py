"""Asks the guide the test questions, and counts how many lead to the right article.

python -m evaluation.ask                      the search alone, on the screen. It needs the demo company.
python -m evaluation.ask --reader claude      Claude writes the answers. It needs a key or a login and costs a few cents.
add --write to put the tables into docs/ai-evaluation.md
"""

import argparse
from collections import Counter
from decimal import Decimal

from app.adapters.assistant import NoAnswer, get_assistant
from app.adapters.assistant.base import Assistant
from app.domain.reading.hide import hide
from app.services import help
from app.services.context import Context, work_in
from app.services.guide import passages
from app.services.workspaces import shared_company
from evaluation.questions import LATER, NOTHING, OWN_ORDER, QUESTIONS, Asked
from evaluation.run import write

RIGHT, SILENT, WRONG, INVENTED = "right", "nothing, although an article knows it", "the wrong article", "an answer, although the guide does not know it"


def judge(asked: Asked, led_to: tuple[str, ...]) -> str:
    """`led_to` holds the articles that the visitor sees first, or one word for "nothing" and "own order"."""
    if set(led_to) & set(asked.right):
        return RIGHT
    if led_to == (NOTHING,):
        return SILENT
    return INVENTED if asked.right == (NOTHING,) else WRONG


def answer(ctx: Context, reader: Assistant, asked: Asked) -> tuple[tuple[str, ...], str, Decimal]:
    """The same steps as in the app: search, hide personal details, ask, and drop every sentence without a source."""
    found = help.look_up(ctx, asked.text)
    if found.state != help.ARTICLES:
        return (found.state,), "", Decimal(0)
    if not reader.can_answer:
        return (found.articles[0].slug,), "", Decimal(0)
    sent = passages(ctx, found.articles)
    sentences, usage = reader.answer(hide(asked.text).text, sent)
    said = help.proven(sentences, [one.slug for one in sent])
    sources = tuple(dict.fromkeys(slug for one in said for slug in one.sources))
    return sources or (NOTHING,), " ".join(one.text for one in said), usage.cost_usd


def report(ctx: Context, reader: Assistant, questions: list[Asked]) -> str:
    counts: Counter[str] = Counter()
    cost = Decimal(0)
    lines = ["| Question | Led to | |", "| --- | --- | --- |"]
    for asked in questions:
        led_to, said, paid = answer(ctx, reader, asked)
        result = judge(asked, led_to)
        # A sentence can name the right article and still miss the point.
        if result == RIGHT and said and asked.says and not any(word in said.lower() for word in asked.says):
            result = f"right article, but the answer does not say “{asked.says[0]}”"
        counts[result] += 1
        cost += paid
        lines.append(f"| {asked.text} | {', '.join(led_to).replace(OWN_ORDER, 'the own event page')} | {result} |")
    return "\n".join([*lines, "", *(f"- {number} of {len(questions)}: {result}" for result, number in counts.most_common()), f"- Cost: ${cost:.4f}"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reader", choices=("rules", "claude"), default="rules")
    parser.add_argument("--write", action="store_true", help="put the tables into docs/ai-evaluation.md")
    chosen = parser.parse_args()
    company = shared_company()
    if company is None:
        raise SystemExit("There is no demo company yet. Run: python -m scripts.build_demo")
    reader = get_assistant(chosen.reader)
    for title, questions in (("questions", QUESTIONS), ("later questions", LATER)):
        try:
            with work_in(company) as ctx:
                text = report(ctx, reader, questions)
        except NoAnswer as problem:
            raise SystemExit(f"No question was answered. The reason: {problem.outcome}") from None
        print(f"## {title}\n\n{text}\n")
        if chosen.write:
            write(f"{reader.name} {title}", text)


if __name__ == "__main__":
    main()
