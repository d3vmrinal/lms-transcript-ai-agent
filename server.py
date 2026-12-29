"""
server.py - the front door.   Run:  streamlit run server.py

Wraps app.py with a small layer that sees every request before Streamlit does:
  - robots.txt and "don't index / don't train on this" headers
  - turns away known AI crawlers, scrapers and scripting tools
  - limits how fast one address can make requests
  - security headers (no embedding in other sites, no content sniffing)

Polite bots obey robots.txt and rude ones can fake a browser name, so this layer is a
filter, not a lock. The tutor is open to anyone with the link. What protects the lectures
is that transcripts are never sent: see CopyGuard and looks_like_dump in security.py, and
the question limits. Only /admin has a password.
"""

import re

from starlette.middleware import Middleware
from streamlit.starlette import App

from security import Limiter, normalise_ip

BLOCKED_AGENTS = re.compile(
    r"bot\b|bot/|crawl|spider|scrap|gpt|openai|oai-|claude|anthropic|perplexity|cohere|ccbot"
    r"|google-extended|bytespider|amazonbot|applebot|meta-external|facebookexternal|diffbot"
    r"|firecrawl|jina|headless|phantom|puppeteer|playwright|selenium|webdriver"
    r"|curl|wget|python|aiohttp|httpx|requests|go-http|java/|okhttp|axios|node|undici"
    r"|libwww|httpclient|postman|insomnia",
    re.I,
)

ROBOTS = b"User-agent: *\nDisallow: /\n"

HEADERS = [
    (b"x-robots-tag", b"noindex, nofollow, noarchive, nosnippet, noimageindex, noai, noimageai"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"frame-ancestors 'none'; object-src 'none'; base-uri 'self'"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]

requests_per_ip = Limiter(1500, 60)      # one page load is ~50-100 small files
sockets_per_ip = Limiter(90, 60)


class FrontDoor:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)

        # start.sh's own "is it up yet?" check
        if scope["path"] == "/_stcore/health":
            return await self.app(scope, receive, send)

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        ip = normalise_ip(headers.get("cf-connecting-ip"))
        is_http = scope["type"] == "http"

        if is_http and scope["path"] == "/robots.txt":
            return await self._reply(send, 200, ROBOTS)

        agent = headers.get("user-agent", "")
        if not agent or BLOCKED_AGENTS.search(agent):
            return await self._refuse(scope, receive, send, 403, b"Automated access is not allowed.")
        if (requests_per_ip if is_http else sockets_per_ip).hit(ip):
            return await self._refuse(scope, receive, send, 429, b"Too many requests. Try again in a minute.")

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                ours = {k for k, _ in HEADERS}
                message = {**message, "headers": [
                    h for h in message.get("headers", []) if h[0].lower() not in ours] + HEADERS}
            await send(message)

        await self.app(scope, receive, send_with_headers)

    async def _refuse(self, scope, receive, send, status, body):
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1008})
        await self._reply(send, status, body)

    @staticmethod
    async def _reply(send, status, body):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain; charset=utf-8")] + HEADERS})
        await send({"type": "http.response.body", "body": body})


app = App("app.py", middleware=[Middleware(FrontDoor)])
