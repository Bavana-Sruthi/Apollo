"""Fictional addresses: `host` or `host/path`, always lowercase, no scheme."""
import re

HOST = re.compile(r"^(?=.{3,80}$)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
SEGMENT = re.compile(r"^[a-z0-9_~.'()+,-]+$")
MAX_LENGTH = 200


class BadAddress(ValueError):
    pass


def normalize(raw: str, base: str | None = None) -> str:
    """Canonical form of an address. `base` is the page a relative link sits on."""
    text = re.sub(r"[?#].*$", "", raw.strip().lower())
    has_scheme = re.match(r"^[a-z][a-z0-9+.]*://", text)
    text = text[has_scheme.end():] if has_scheme else text
    if text.startswith("//"):
        text = text[2:]
    elif base and not has_scheme:
        base_host, _, base_path = base.partition("/")
        first = text.split("/")[0]
        if text.startswith("/"):
            text = base_host + text
        elif not text:
            text = base
        # "dreambank.uni/x" names a host; "about" and "./about" are relative.
        elif not (HOST.match(first) and not first.endswith((".html", ".htm"))):
            folder = base_path.rpartition("/")[0]
            text = "/".join(part for part in (base_host, folder, text) if part)

    host, _, path = text.partition("/")
    if not HOST.match(host):
        raise BadAddress(f"{raw!r} is not an address")
    segments: list[str] = []
    for segment in path.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            segments = segments[:-1]
            continue
        segment = re.sub(r"(%20|\s)+", "-", segment)
        if not SEGMENT.match(segment):
            raise BadAddress(f"{raw!r} is not an address")
        segments.append(segment)
    address = "/".join([host, *segments])
    if len(address) > MAX_LENGTH:
        raise BadAddress("address is too long")
    return address
