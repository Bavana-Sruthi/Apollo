"""Who may talk to NEXUS, and what the interface may do.

NEXUS listens on this computer only. That does not keep out a website open in the same browser, which can send
requests to `localhost` too: so a request has to name this computer, and if it says which page it comes from, that
has to be ELSEWHERE itself. A website that gives its own name the address of this computer fails the first test.
"""
import base64
import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HERE = {"localhost", "127.0.0.1", "[::1]", "::1"}
BODY = 1 << 20  # nothing the interface sends is as large as this, except an archive that is brought in
SAFE = {"GET", "HEAD", "OPTIONS"}


def policy(interface: Path) -> str:
    """Scripts of ours only. The few that the build puts into the page itself are known by their hashes."""
    hashes = set()
    for page in interface.glob("*.html"):
        for script in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", page.read_text(encoding="utf-8"), re.S):
            hashes.add(f"'sha256-{base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()}'")
    return "; ".join(["default-src 'none'", f"script-src 'self' {' '.join(sorted(hashes))}".strip(), "style-src 'self' 'unsafe-inline'", "font-src 'self'",
                      "img-src 'self' data:", "connect-src 'self'", "frame-src 'self'", "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'"])


class Guard:
    def __init__(self, app: ASGIApp, origin: str, hosts: list[str], csp: str = "", large: tuple[str, ...] = (), large_bytes: int = 0):
        self.app, self.origins, self.hosts = app, {origin}, HERE | set(hosts)
        self.csp, self.large, self.large_bytes = csp, large, large_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self.app(scope, receive, send)
            return  # nothing here uses anything else, such as web sockets
        headers = {name.decode("latin-1"): value.decode("latin-1") for name, value in scope["headers"]}
        if refused := self.refusal(scope, headers):
            await JSONResponse({"code": "refused", "message": refused[1]}, refused[0])(scope, receive, send)
            return
        limit, seen = self.large_bytes if scope["path"] in self.large else BODY, 0

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > limit:  # it said it was smaller, or did not say
                return {"type": "http.disconnect"}
            return message

        async def marked(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = {"x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "cross-origin-resource-policy": "same-origin",
                         "x-frame-options": "DENY"}
                if self.csp:
                    extra["content-security-policy"] = self.csp
                message = {**message, "headers": [*message["headers"], *((k.encode(), v.encode()) for k, v in extra.items())]}
            await send(message)

        await self.app(scope, counted, marked)

    def refusal(self, scope: Scope, headers: dict) -> tuple[int, str] | None:
        host = headers.get("host", "")
        name = host if host.endswith("]") else host.rpartition(":")[0] or host
        if name.lower() not in self.hosts:
            return 421, "NEXUS only answers on this computer."
        origin = headers.get("origin")
        if origin and origin not in self.origins and not (origin.startswith("http://") and urlsplit(origin).netloc.lower() == host.lower()):
            return 403, "That page is not part of ELSEWHERE."
        # Browsers say where a request comes from even when it carries no origin.
        if scope["method"] not in SAFE and headers.get("sec-fetch-site") == "cross-site":
            return 403, "That page is not part of ELSEWHERE."
        size = headers.get("content-length", "0")
        if not size.isdigit() or int(size) > (self.large_bytes if scope["path"] in self.large else BODY):
            return 413, "That is too large."
        return None
