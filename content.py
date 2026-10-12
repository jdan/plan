"""Shared validation for the one deliberately public file."""

import unicodedata

MAX_BYTES = 64 * 1024


def validate(data: bytes) -> bytes:
    if len(data) > MAX_BYTES:
        raise ValueError("plan.txt must be at most 64 KiB")
    text = data.decode("utf-8").replace("\r\n", "\n")
    if not text.strip():
        raise ValueError("plan.txt must not be empty")
    for char in text:
        if char not in "\n\t" and unicodedata.category(char).startswith("C"):
            raise ValueError("plan.txt contains a control or invisible formatting character")
    normalized = (text.rstrip("\n") + "\n").encode("utf-8")
    if len(normalized) > MAX_BYTES:
        raise ValueError("plan.txt including its final newline must be at most 64 KiB")
    return normalized
