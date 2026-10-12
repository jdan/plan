#!/usr/bin/env python3
"""A deliberately single-profile Finger service. Python standard library only."""

import argparse
import asyncio
import logging
from pathlib import Path

from content import MAX_BYTES, validate

MAX_QUERY = 256
MAX_CONNECTIONS = 64
TIMEOUT = 5


def response(query: bytes, path: Path) -> bytes:
    if len(query) > MAX_QUERY or not query.endswith(b"\n"):
        return b"Invalid query.\r\n"
    try:
        text = query.decode("ascii").removesuffix("\n").removesuffix("\r")
    except UnicodeDecodeError:
        return b"Invalid query.\r\n"
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        return b"Invalid query.\r\n"
    if "@" in text:
        return b"Finger forwarding service denied.\r\n"
    tokens = text.split()
    if tokens and tokens[0] == "/W":
        tokens.pop(0)
    # A blank query is our single public profile, never a real account listing.
    if tokens not in ([], ["plan"], ["me"]):
        return b"No such public profile.\r\n"
    try:
        with path.open("rb") as source:
            data = validate(source.read(MAX_BYTES + 1))
        return data.replace(b"\n", b"\r\n")
    except (OSError, ValueError, UnicodeError):
        logging.exception("Public plan unavailable")
        return b"Plan temporarily unavailable.\r\n"


class Finger:
    def __init__(self, path: Path):
        self.path = path
        self.active = 0

    async def handle(self, reader, writer):
        if self.active >= MAX_CONNECTIONS:
            writer.close()
            return
        self.active += 1
        try:
            query = await asyncio.wait_for(reader.readline(), TIMEOUT)
            writer.write(response(query, self.path))
            await asyncio.wait_for(writer.drain(), TIMEOUT)
        except (asyncio.TimeoutError, ValueError, ConnectionError):
            pass
        finally:
            self.active -= 1
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), TIMEOUT)
            except (asyncio.TimeoutError, ConnectionError):
                pass


async def serve(host: str, port: int, path: Path):
    app = Finger(path)
    server = await asyncio.start_server(app.handle, host, port, limit=MAX_QUERY)
    logging.info("Serving public plan on %s:%s", host, port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7979)
    parser.add_argument("--file", type=Path, default=Path(__file__).with_name("plan.txt"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        asyncio.run(serve(args.host, args.port, args.file))
    except KeyboardInterrupt:
        pass
