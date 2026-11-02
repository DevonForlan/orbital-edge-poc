"""Depth-aware reader of the dashboard HTML for tests (stdlib only).

``parse(html).cells`` maps every ``data-src`` to ``(text, basis)`` where ``text`` is all text inside that element and
``basis`` is the ``data-basis`` of the nearest enclosing panel (or ``None``). It also collects ids, in-page links,
headings, tables and the ``aria-labelledby`` references, so structure tests need no second parser.
"""

from __future__ import annotations

from html.parser import HTMLParser

VOID = {"meta", "br", "hr", "img", "input", "link", "col", "wbr"}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.cells: dict[str, tuple[str, str | None]] = {}
        self.duplicates: list[str] = []
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.headings: list[tuple[int, str]] = []
        self.labelledby: list[str] = []
        self.tables: list[dict] = []
        self._stack: list[tuple[str, str | None, str | None]] = []
        self._open: list[list] = []
        self._h: list | None = None
        self._table: list[dict] = []

    def _basis(self):
        return next((b for _, _, b in reversed(self._stack) if b), None)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if "aria-labelledby" in a:
            self.labelledby.append(a["aria-labelledby"])
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        if tag == "table":
            self._table.append({"th": 0, "caption": False})
        if tag == "th" and self._table:
            self._table[-1]["th"] += 1
        if tag == "caption" and self._table:
            self._table[-1]["caption"] = True
        if tag in VOID:
            return
        self._stack.append((tag, a.get("data-src"), a.get("data-basis")))
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._h = [int(tag[1]), []]
        if "data-src" in a:
            self._open.append([a["data-src"], len(self._stack), [], self._basis()])

    def handle_data(self, data):
        for o in self._open:
            o[2].append(data)
        if self._h is not None:
            self._h[1].append(data)

    def handle_endtag(self, tag):
        if tag in VOID or not self._stack:
            return
        depth = len(self._stack)
        self._stack.pop()
        if tag == "table" and self._table:
            self.tables.append(self._table.pop())
        if self._h is not None and tag == f"h{self._h[0]}":
            self.headings.append((self._h[0], "".join(self._h[1]).strip()))
            self._h = None
        if self._open and self._open[-1][1] == depth:
            src, _, buf, basis = self._open.pop()
            if src in self.cells:
                self.duplicates.append(src)
            self.cells[src] = ("".join(buf), basis)


def parse(html: str) -> Page:
    p = Page()
    p.feed(html)
    return p


def cells(html: str) -> dict[str, str]:
    """``data-src`` -> displayed text."""
    return {k: v[0] for k, v in parse(html).cells.items()}
