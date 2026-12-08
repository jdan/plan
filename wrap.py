"""Fill plan text to 80 columns with Markdown's paragraph rules.

A single line break inside a paragraph or list item is just a space, so each
one is refilled as a whole. Used three ways:

- Finger and plain-text web responses: wrap(text), filled to 80 columns.
- The HTML page: unwrap(text), one line per paragraph; CSS wraps it.
- Neovim, on open and save: `python3 wrap.py < plan`, the same as wrap().

The stored archive is never rewritten by the server.
"""

import re
import unicodedata

WIDTH = 80
# Leading whitespace plus an optional list marker and/or checkbox: where a
# wrapped line's text resumes ("- ", "2. ", "[x] ", "- [ ] ").
HANG = re.compile(r"[ \t]*(?:(?:[-*+•]|\d{1,3}[.)])[ \t]+)?(?:\[[ xX]\][ \t]+)?")
MAX_HANG = 16
FENCE = re.compile(r"[ \t]*(```|~~~)")
MARKER = re.compile(r"[ \t]*(?:[-*+•]|\d{1,3}[.)])[ \t]+")  # a list marker, without any checkbox
HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
TABLE = re.compile(r"[ \t]*\|")


def columns(text: str) -> int:
    """Terminal columns: wide (CJK, most emoji) characters take two, combining
    marks and zero-width joiners none."""
    total = 0
    for char in text.expandtabs(8):
        if unicodedata.combining(char) or char in "‍️":
            continue
        total += 2 if unicodedata.east_asian_width(char) in "WF" else 1
    return total


def hang(line: str) -> int:
    """How far a wrapped line's continuation is indented, in columns."""
    return min(columns(HANG.match(line).group()), MAX_HANG)


def wrap_line(line: str, width: int = WIDTH) -> list[str]:
    """Break at spaces so each line fits in `width` columns. Continuations line
    up under the text after any indent or list marker. A single word longer
    than the line (usually a URL) is kept whole rather than cut."""
    if columns(line) <= width:
        return [line]
    prefix = HANG.match(line).group()
    indent = " " * hang(line)
    words = line[len(prefix):].split()
    lines, current = [], prefix + (words[0] if words else "")
    for word in words[1:]:
        if columns(current) + 1 + columns(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = indent + word
    lines.append(current)
    return lines


def indent(line: str) -> int:
    return columns(line[:len(line) - len(line.lstrip())])


def content_indent(item: str) -> int:
    """How far a continuation of this list item must be indented: past its
    marker ("- ", "12. "), as in Markdown. A checkbox is part of the content."""
    match = MARKER.match(item)
    return columns(match.group()) if match else indent(item)


def is_item(line: str) -> bool:
    """Does this line start a list item (a marker or checkbox, not just indent)?"""
    return HANG.match(line).group().strip() != ""


def hard_break(line: str) -> bool:
    """Markdown's explicit line break: two trailing spaces or a backslash."""
    return line.endswith("  ") or line.endswith("\\")


def fill(text: str, width: int | None) -> str:
    """Refill paragraphs and list items. width=None puts each on one line.

    Blank lines separate paragraphs. A list item starts a new block; a line
    after it continues it only if indented past the item's marker, as in
    Markdown, so a less-indented note under a sub-item stays its own line. Headings, table rows and fenced
    code are kept as their own lines; so is text indented 4+ spaces that
    doesn't continue a paragraph (Markdown's indented code). A hard break ends
    a block without joining the next line.
    """
    out: list[str] = []
    block: list[str] = []
    fence = None

    def flush():
        if not block:
            return
        hard = hard_break(block[-1])
        joined = " ".join([block[0].rstrip()] + [line.strip() for line in block[1:]])
        lines = [joined] if width is None else wrap_line(joined, width)
        if hard and not lines[-1].endswith("\\"):
            lines[-1] += "  "
        out.extend(lines)
        block.clear()

    for line in text.split("\n"):
        if match := FENCE.match(line):
            flush()
            fence = None if fence == match.group(1) else fence or match.group(1)
            out.append(line)
        elif fence:
            out.append(line)
        elif not line.strip():
            flush()
            out.append(line)
        elif HEADING.match(line) or TABLE.match(line):
            flush()
            out.append(line if width is None else "\n".join(wrap_line(line, width)))
        elif is_item(line):
            flush()
            block.append(line)
        elif not block and indent(line) >= 4:
            out.append(line)  # indented code
        elif block and is_item(block[0]) and indent(line) < content_indent(block[0]):
            flush()  # not lined up under the item's text: a line of its own
            block.append(line)
        else:
            block.append(line)
        if block and hard_break(line):
            flush()
    flush()
    return "\n".join(out)


def wrap(text: str, width: int = WIDTH) -> str:
    """Fill to `width` columns (Finger, .txt, and Neovim on save)."""
    return fill(text, width)


def unwrap(text: str) -> str:
    """One line per paragraph or list item, for the browser to wrap."""
    return fill(text, None)


if __name__ == "__main__":  # Neovim: python3 -I -B wrap.py < ~/.plan
    import sys
    sys.stdout.write(wrap(sys.stdin.read()))
