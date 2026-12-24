"""The stage of one run: people with their own browsers, a stopwatch, and a protocol of everything that happens.

The browsers live inside of the server. Their requests take the same way as requests from outside: the gate, the session, the
rights, the route, the transaction. Only the network is missing.
"""

import asyncio
import json
import secrets
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from functools import partial
from time import perf_counter, sleep
from typing import Any

from sqlalchemy import func, select
from starlette.types import ASGIApp, Message, Scope

from app.core.database import Role, open_session
from app.core.security import cookie_name
from app.jobs.queue import run_all
from app.models import Job, JobState
from app.services.context import CompanyFacts
from app.services.sessions import start_session

HOST = "proof.inside"
PATIENCE = 15  # seconds
# How a line of the drawing looks: something came true, was refused, was done in the background, or should not have happened.
WON, REFUSED, WORK, WRONG = "won", "refused", "work", "wrong"


@dataclass(frozen=True, slots=True)
class Answer:
    who: str
    status: int
    body: Any
    # Milliseconds after the start of the run
    start: float
    end: float

    @property
    def error(self) -> dict[str, Any]:
        return self.body["error"] if isinstance(self.body, dict) and "error" in self.body else {"code": "", "message": ""}

    @property
    def message(self) -> str:
        return str(self.error["message"])


class Unexpected(Exception):
    """The app has answered in a way that this run does not know. The page shows it, and nothing is hidden."""


@dataclass(slots=True)
class Protocol:
    """What the page shows. Every number in it was measured or counted during the run."""

    before: str = ""
    # What was sent and what the app did, each with its milliseconds
    steps: list[dict[str, Any]] = field(default_factory=list)
    # The requests as lines on a scale of time
    lanes: list[dict[str, Any]] = field(default_factory=list)
    # What must be, and what is
    counts: list[dict[str, Any]] = field(default_factory=list)
    # The words that a customer reads at the end, if the run has written some
    letter: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        """Every number is right, and no request has done what it should not do."""
        return bool(self.counts) and all(count["ok"] for count in self.counts) and all(lane["tone"] != WRONG for lane in self.lanes)

    def out(self) -> dict[str, Any]:
        return asdict(self) | {"steps": sorted(self.steps, key=lambda step: float(step["at"])), "ok": self.ok}


class Stage:
    def __init__(self, app: ASGIApp, company: CompanyFacts, words: str = "") -> None:
        self.app, self.company, self.words = app, company, words
        self.run = secrets.token_hex(4)
        self.people = 0
        self.protocol = Protocol()
        self.started = perf_counter()

    # ------------------------------------------------------------ the protocol

    def begin(self, before: str) -> None:
        """The preparation is over, and the stopwatch starts. `before` tells what was prepared."""
        self.protocol.before, self.started = before, perf_counter()

    def now(self) -> float:
        return round((perf_counter() - self.started) * 1000, 1)

    def sent(self, text: str) -> None:
        self._step("sent", text)

    def told(self, text: str, at: float | None = None) -> None:
        self._step("app", text, at)

    def _step(self, side: str, text: str, at: float | None = None) -> None:
        self.protocol.steps.append({"at": self.now() if at is None else at, "side": side, "text": text})

    def lane(self, who: str, start: float, end: float, words: str, tone: str = WON) -> None:
        self.protocol.lanes.append({"who": who, "start": start, "end": end, "words": words, "tone": tone})

    def draw(self, answers: Iterable[Answer], words: Callable[[Answer], tuple[str, str]]) -> None:
        """Every request becomes a line with a few words and a tone."""
        for answer in answers:
            self.lane(answer.who, answer.start, answer.end, *words(answer))

    def count(self, what: str, wanted: object, got: object) -> None:
        """Compares what must be with what is. One difference, and the run has failed."""
        self.protocol.counts.append({"what": what, "wanted": str(wanted), "got": str(got), "ok": wanted == got})

    # ------------------------------------------------------------ requests

    def person(self, name: str, customer_id: int | None = None, member_id: int | None = None) -> Person:
        self.people += 1
        browser = start_session(self.company, member_id=member_id, customer_id=customer_id)
        return Person(self, name, f"proof-{self.run}-{self.people}", browser.new_token, browser.csrf_token)

    def together(self, asks: Iterable[Callable[[], Any]]) -> list[Answer]:
        """All requests start at the same moment."""

        async def all_at_once() -> list[Answer]:
            return list(await asyncio.gather(*(ask() for ask in asks)))

        return asyncio.run(all_at_once())

    def outside(self, who: str, path: str, body: bytes, headers: dict[str, str]) -> Callable[[], Any]:
        """A message of another server, for example of the payment provider. It has no browser and no cookie."""
        address = f"proof-{self.run}-outside"
        return partial(self.send, who, address, "POST", path, body, {"content-type": "application/json", **headers})

    async def send(self, who: str, address: str, method: str, path: str, body: bytes, headers: dict[str, str]) -> Answer:
        start = self.now()
        status, content = await call(self.app, address, method, f"/api{path}", body, headers)
        try:
            read = json.loads(content)
        except ValueError:
            read = content
        return Answer(who, status, read, start, self.now())

    def work(self, who: str, words: str) -> None:
        """The work in the background as a line of its own."""
        start = self.now()
        self.finish_jobs()
        self.lane(who, start, self.now(), words, WORK)

    def finish_jobs(self) -> None:
        """Works on everything in the background of this company, and waits for what the usual worker has already begun."""
        until = perf_counter() + PATIENCE
        while perf_counter() < until:
            run_all(self.company.id)
            busy = select(func.count()).select_from(Job).where(Job.workspace_id == self.company.id, Job.state.in_([JobState.WAITING, JobState.RUNNING]))
            with open_session(Role.APP) as db:
                if not db.scalar(busy.where(Job.run_at <= func.now())):
                    return
            sleep(0.01)
        raise Unexpected("The work in the background did not end in time.")


@dataclass(slots=True)
class Person:
    """Somebody with an own browser and an own address."""

    stage: Stage
    name: str
    address: str
    token: str
    csrf: str

    def ask(self, method: str, path: str, data: Any = None) -> Callable[[], Any]:
        """A request that waits for its start."""
        headers = {"origin": f"http://{HOST}", "cookie": f"{cookie_name()}={self.token}", "x-csrf-token": self.csrf, "content-type": "application/json"}
        body = b"" if data is None else json.dumps(data, default=str).encode()
        return partial(self.stage.send, self.name, self.address, method, path, body, headers)

    def send(self, method: str, path: str, data: Any = None) -> Answer:
        return self.stage.together([self.ask(method, path, data)])[0]

    def get(self, path: str) -> Any:
        return self._good(self.send("GET", path))

    def post(self, path: str, data: Any = None) -> Any:
        return self._good(self.send("POST", path, data))

    def _good(self, answer: Answer) -> Any:
        """For the usual way: anything but a success stops the run."""
        if answer.status not in (200, 201):
            raise Unexpected(f"{self.name} got the answer {answer.status}: {answer.message or 'no words'}")
        return answer.body


async def call(app: ASGIApp, address: str, method: str, path: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
    """Hands a request to the app in the same form as the web server does it."""
    all_headers = {"host": HOST, "content-length": str(len(body)), **headers}
    scope: Scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http", "path": path, "raw_path": path.encode(),
        "query_string": b"", "root_path": "", "headers": [(name.encode(), value.encode()) for name, value in all_headers.items()],
        "client": (address, 0), "server": (HOST, 80),
    }  # fmt: skip
    waiting: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]
    status, parts = 0, bytearray()

    async def receive() -> Message:
        return waiting.pop() if waiting else {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
        else:
            parts.extend(message.get("body", b""))

    try:
        await app(scope, receive, send)
    except Exception:
        # The app has already answered with its error page and written the reason into the log.
        if not status:
            raise
    return status, bytes(parts)
