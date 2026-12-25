"""Reads an HTML page the way a search engine and a screen reader do."""

import json
from html.parser import HTMLParser
from typing import Any


class Page(HTMLParser):
    """Links, pictures, headings, ids, forms and structured data of one page."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.pictures: list[dict[str, str]] = []
        self.sources: list[str] = []
        self.ids: list[str] = []
        self.headings: list[tuple[int, str]] = []
        self.meta: dict[str, str] = {}
        self.data: list[Any] = []
        self.marked: list[tuple[str, dict[str, str]]] = []  # every tag that carries aria-current or aria-invalid
        self.fields: dict[str, str] = {}
        self.title = self.text = ""
        self._open: list[str] = []
        self._data = ""
        self.html = html
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        has = {name: value or "" for name, value in attrs}
        if "id" in has:
            self.ids.append(has["id"])
        if tag == "a" and "href" in has:
            self.links.append(has["href"])
        elif tag == "form" and has.get("method", "get") == "get" and has.get("action"):
            self.links.append(has["action"])
        elif tag == "img":
            self.pictures.append(has)
            self.sources.append(has["src"])
        elif tag == "source":
            self.sources += [part.split()[0] for part in has["srcset"].split(",")]
        elif tag == "meta":
            self.meta[has.get("name") or has.get("property", "")] = has.get("content", "")
        elif tag == "input":
            self.fields[has.get("name", "")] = has.get("value", "")
        elif tag in ("h1", "h2", "h3", "h4"):
            self.headings.append((int(tag[1]), ""))
        elif tag == "script" and has.get("type") == "application/ld+json":
            self._data = ""
            self._open.append("json")
            return
        if "aria-current" in has or "aria-invalid" in has:
            self.marked.append((tag, has))
        if tag in ("title", "h1", "h2", "h3", "h4", "script", "style", "textarea"):
            self._open.append(tag)
        if tag == "textarea":
            self._name = has.get("name", "")
            self.fields[self._name] = ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._open and self._open[-1] == "json":
            self.data.append(json.loads(self._data))
            self._open.pop()
        elif self._open and self._open[-1] == tag:
            self._open.pop()

    def handle_data(self, data: str) -> None:
        inside = self._open[-1] if self._open else ""
        if inside == "json":
            self._data += data
        elif inside == "title":
            self.title += data
        elif inside == "textarea":
            self.fields[self._name] += data
        elif inside not in ("script", "style"):
            self.text += data
            if inside.startswith("h") and self.headings:
                level, words = self.headings[-1]
                self.headings[-1] = (level, words + data)

    def words(self) -> str:
        return " ".join(self.text.split())

    def data_of(self, kind: str) -> list[Any]:
        return [block for block in self.data if block["@type"] == kind]
