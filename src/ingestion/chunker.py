from typing import Union, Optional
from re import compile, MULTILINE
from bs4 import BeautifulSoup, Tag, NavigableString
from config.config import CONFIG

_MARKDOWN_HEADING = compile(r"^#{2,3}\s+.+$", MULTILINE)
_BLANK_LINE = compile(r"\n\s*\n")
_SENTENCE = compile(r"(?<=[.!?])\s+")
_HEADING_TAGS = {"h1", "h2", "h3"}


class Chunker:
    _max_words: int

    def __init__(self):
        self._max_words = CONFIG.get("ingestion").get("embedding").get("chunk_size")

    def chunk(self, document: Union[str, BeautifulSoup]) -> list[str]:
        if isinstance(document, str):
            chunks = self._chunk_by_markdown_heading(document)
        elif isinstance(document, BeautifulSoup):
            chunks = self._chunk_by_html_heading(document)
        else:
            return []

        i = 0
        while i < len(chunks):
            if len(chunks[i].split()) <= self._max_words:
                i += 1
                continue

            heading = self._heading(chunks[i])
            body = self._body(chunks[i], heading)
            pieces = self._chunk_by_blank_line(chunks[i])
            if len(pieces) == 1:
                pieces = self._pack_sentences(body, heading)

            if len(pieces) == 1 and len(pieces[0].split()) > self._max_words:
                pieces = self._chunk_by_words(body, heading)

            pieces = [self._with_heading(heading, piece) for piece in pieces]
            if len(pieces) == 1 and len(pieces[0].split()) >= len(chunks[i].split()):
                i += 1
                continue

            chunks = chunks[:i] + pieces + chunks[i + 1 :]

        return chunks

    def _heading(self, section: str) -> str:
        first, _, _ = section.partition("\n")
        return first.strip()

    def _with_heading(self, heading: str, body: str) -> str:
        body = body.strip()
        if not heading or body == heading or body.startswith(f"{heading}\n"):
            return body

        return f"{heading}\n{body}"

    def _body(self, section: str, heading: str) -> str:
        if heading and section.startswith(heading):
            return section[len(heading) :].strip()

        return section

    def _pack_sentences(self, text: str, heading: str) -> list[str]:
        budget = self._max_words - len(heading.split())
        if budget < 1:
            budget = 1

        packed = []
        current = []
        count = 0
        for sentence in self._chunk_by_sentence(text):
            words = len(sentence.split())
            if current and count + words > budget:
                packed.append(" ".join(current))
                current = []
                count = 0

            current.append(sentence)
            count += words

        if current:
            packed.append(" ".join(current))

        return packed

    def _chunk_by_words(self, text: str, heading: str) -> list[str]:
        budget = self._max_words - len(heading.split())
        if budget < 1:
            budget = 1

        words = text.split()
        return [
            " ".join(words[start : start + budget])
            for start in range(0, len(words), budget)
        ]

    def _chunk_by_markdown_heading(self, text: str) -> list[str]:
        matches = list(_MARKDOWN_HEADING.finditer(text))
        if not matches:
            stripped = text.strip()
            return [stripped] if stripped else []

        chunks = []
        preamble = text[: matches[0].start()].strip()
        if preamble:
            chunks.append(preamble)

        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            chunk = text[match.start() : end].strip()
            if chunk:
                chunks.append(chunk)

        return chunks

    def _chunk_by_html_heading(self, soup: BeautifulSoup) -> list[str]:
        for tag in soup.find_all(
            ["script", "style", "header", "footer", "nav", "aside"]
        ):
            tag.decompose()

        headings = soup.find_all(["h2", "h3"])
        if not headings:
            text = soup.get_text(separator="\n", strip=True)
            return [text] if text else []

        chunks = []
        preamble = self._html_text_before(soup, headings[0])
        if preamble:
            chunks.append(preamble)

        for index, heading in enumerate(headings):
            stop = headings[index + 1] if index + 1 < len(headings) else None
            lines = [heading.get_text(" ", strip=True)]
            lines.extend(self._html_text_after(heading, stop))
            chunk = "\n".join(line for line in lines if line).strip()
            if chunk:
                chunks.append(chunk)

        return chunks

    def _html_text_before(self, soup: BeautifulSoup, stop: Tag) -> str:
        lines = []
        for node in soup.descendants:
            if node is stop:
                break

            if isinstance(node, NavigableString):
                text = str(node).strip()
                if text:
                    lines.append(text)

        return "\n".join(lines).strip()

    def _html_text_after(self, heading: Tag, stop: Optional[Tag]) -> list[str]:
        lines = []
        node = heading.next_element
        while node is not None and node is not stop:
            if isinstance(node, Tag) and node.name in _HEADING_TAGS:
                break

            if isinstance(node, NavigableString) and heading not in node.parents:
                text = str(node).strip()
                if text:
                    lines.append(text)

            node = node.next_element

        return lines

    def _chunk_by_blank_line(self, text: str) -> list[str]:
        return [chunk.strip() for chunk in _BLANK_LINE.split(text) if chunk.strip()]

    def _chunk_by_sentence(self, text: str) -> list[str]:
        return [
            chunk.strip() for chunk in _SENTENCE.split(text.strip()) if chunk.strip()
        ]
