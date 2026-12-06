"""Wrap plan text for terminals: Finger and the plain-text web responses.

The stored plan and archive are left exactly as written; this runs as they
are sent. The HTML page wraps itself with CSS, using the same HANG rule.
"""

import re
import unicodedata

WIDTH = 80
# Leading whitespace plus an optional list marker and/or checkbox: where a
# wrapped line's text resumes ("- ", "2. ", "[x] ", "- [ ] ").
HANG = re.compile(r"[ \t]*(?:(?:[-*+•]|\d{1,3}[.)])[ \t]+)?(?:\[[ xX]\][ \t]+)?")
MAX_HANG = 16
FENCE = re.compile(r"[ \t]*(```|~~~)")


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


def wrap(text: str, width: int = WIDTH) -> str:
    """Wrap every line, except inside ``` or ~~~ fenced blocks (code stays as is)."""
    out, fence = [], None
    for line in text.split("\n"):
        if match := FENCE.match(line):
            fence = None if fence == match.group(1) else fence or match.group(1)
            out.append(line)
        elif fence:
            out.append(line)
        else:
            out.extend(wrap_line(line, width))
    return "\n".join(out)
