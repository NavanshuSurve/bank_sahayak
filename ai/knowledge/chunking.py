"""Split the help guide into section-aware, retrievable chunks."""

import re
from dataclasses import dataclass

# Sections in HELP_GUIDE.txt are delimited by lines of "=" with the
# section heading between two separator lines.
SECTION_PATTERN = re.compile(
    r"={10,}\n(?P<title>[^\n]+)\n={10,}\n(?P<body>.*?)(?=\n={10,}\n|\Z)",
    re.DOTALL,
)

MAX_CHUNK_CHARS = 1200
OVERLAP_LINES = 4


@dataclass(frozen=True)
class HelpChunk:
    """One retrievable piece of the help guide."""

    section: str
    title: str
    index: int
    content: str

    @property
    def embedding_text(self):
        """Text sent to the embedding model.

        The section title is included so a chunk carries its topic even
        when the matching keyword sits elsewhere in the section.
        """
        return f"{self.title}\n\n{self.content}"


def normalize_document(text):
    """Normalize line endings and guarantee a trailing newline."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"


def split_sections(text):
    """Return ``(title, body)`` pairs, including the introduction."""
    text = normalize_document(text)
    sections = []

    first_match = SECTION_PATTERN.search(text)
    intro = (
        text[: first_match.start()].strip()
        if first_match
        else text.strip()
    )
    if intro:
        sections.append(("Introduction", intro))

    for match in SECTION_PATTERN.finditer(text):
        title = match.group("title").strip()
        body = match.group("body").strip()
        if body:
            sections.append((title, body))

    return sections


def _section_id(title):
    match = re.match(r"(\d+)\.", title)
    return match.group(1) if match else "intro"


def _pack_lines(lines, max_chars, overlap_lines):
    """Greedily pack lines into chunks with a small line overlap."""
    chunks = []
    current = []
    current_length = 0

    for line in lines:
        line_length = len(line) + 1

        if current and current_length + line_length > max_chars:
            chunks.append("\n".join(current).strip())
            kept = current[-overlap_lines:] if overlap_lines else []
            current = list(kept)
            current_length = sum(len(item) + 1 for item in current)

        current.append(line)
        current_length += line_length

    if current:
        chunks.append("\n".join(current).strip())

    return [chunk for chunk in chunks if chunk]


def chunk_document(
    text,
    max_chars=MAX_CHUNK_CHARS,
    overlap_lines=OVERLAP_LINES,
):
    """Chunk every section of the help guide.

    Returns a list of :class:`HelpChunk` in document order.
    """
    chunks = []

    for title, body in split_sections(text):
        section = _section_id(title)
        lines = body.splitlines()

        for index, content in enumerate(
            _pack_lines(lines, max_chars, overlap_lines)
        ):
            chunks.append(
                HelpChunk(
                    section=section,
                    title=title,
                    index=index,
                    content=content,
                )
            )

    return chunks
