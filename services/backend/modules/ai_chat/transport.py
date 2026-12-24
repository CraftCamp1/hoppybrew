"""The only way from HoppyBrew to an AI provider.

``utils/safe_fetch.py`` refuses every private address, because the addresses it
fetches come from users and from scraped pages. An AI on the home network
(Ollama, LM Studio) *is* a private address, so it needs a rule of its own:

- The address comes from one place: the admin's settings. Nothing a chat user
  types, a recipe says or a model answers reaches this module as an address.
- Mistral, Anthropic and OpenAI have a fixed https address and must resolve to a
  public one.
- The "local or other" address may be private or on this machine. A public one
  must be https, so a key and a conversation never cross the internet in the
  clear.
- Never, for any of them: link-local addresses (169.254.0.0/16 and fe80::/10,
  where cloud servers keep their credentials), the other known metadata
  addresses, multicast, reserved and unspecified addresses, and an IPv6
  address that hides one of those.
- The name is looked up once per connection, every answer is checked, and the
  connection goes to a checked address, so a name cannot point elsewhere after
  the check (DNS rebinding). TLS still verifies the certificate for the name.
- No redirects: a provider's API does not redirect, and following one would
  carry the key to an address nobody entered.
- No proxy and no ``.netrc`` from the environment.

Time and size limits are here too, so that a provider that is slow, endless or
broken costs one task in the event loop and nothing else.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional
from urllib.parse import urlsplit

import httpx

from utils.safe_fetch import _embedded_ipv4, _is_blocked_ip

from .errors import AIError

# httpx logs every request at INFO. The Activity Log does not need them, and
# an install at DEBUG must not have httpcore write headers there.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

CONNECT_SECONDS = 10.0
#: Between two pieces of an answer. Generous: a model on a home server first
#: has to be loaded, then to read the question, before it says anything.
READ_SECONDS = 180.0
#: One request, from the first byte to the last.
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_LINE_BYTES = 1024 * 1024
MAX_ERROR_BYTES = 16 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024

#: Metadata services outside the link-local range. 168.63.129.16 is Azure's,
#: and is a public address by its number.
_METADATA = frozenset(
    ipaddress.ip_address(value)
    for value in (
        "100.100.100.200", "168.63.129.16", "192.0.0.192", "fd00:ec2::254", "fd20:ce::254",
    )
)


def address_allowed(value: str, *, private_ok: bool, https: bool) -> bool:
    """Whether a connection to this IP address is allowed; see the module text."""
    try:
        ip = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        inner = _embedded_ipv4(ip)
        if inner is not None:
            return address_allowed(str(inner), private_ok=private_ok, https=https)
    if ip in _METADATA:
        return False
    if not _is_blocked_ip(ip):
        return https  # public: never in the clear
    if not private_ok or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        return False
    if ip.is_loopback:
        return True
    # Home and VPN ranges: 10/8, 172.16/12, 192.168/16, fc00::/7, and
    # 100.64/10, which Python calls neither private nor global.
    shared = ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10")
    return shared or (ip.is_private and not ip.is_reserved)


class PinnedTransport(httpx.AsyncBaseTransport):
    """Look the host up once, check it, connect to what was checked."""

    def __init__(self, *, private_ok: bool):
        self._private_ok = private_ok
        self._inner = httpx.AsyncHTTPTransport(
            trust_env=False, retries=0,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=1),
        )

    async def _addresses(self, host: str, port: int, https: bool) -> List[str]:
        loop = asyncio.get_running_loop()
        try:
            infos = await asyncio.wait_for(
                loop.getaddrinfo(host, port, type=socket.SOCK_STREAM), CONNECT_SECONDS
            )
        except (OSError, UnicodeError, asyncio.TimeoutError) as exc:
            raise AIError("unreachable", f"The name {host} could not be looked up.") from exc
        found = list(dict.fromkeys(info[4][0] for info in infos))
        for address in found:
            if not address_allowed(address, private_ok=self._private_ok, https=https):
                raise AIError("address_refused", f"{host} is at an address that is not allowed.")
        if not found:
            raise AIError("unreachable", f"The name {host} has no address.")
        return found

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        https = url.scheme == "https"
        addresses = await self._addresses(url.host, url.port or (443 if https else 80), https)
        last: Optional[Exception] = None
        for address in addresses[:4]:
            pinned = httpx.Request(
                method=request.method,
                url=url.copy_with(host=address),
                headers=request.headers,  # Host already names the host
                stream=request.stream,
                extensions={**request.extensions, "sni_hostname": url.host},
            )
            try:
                return await self._inner.handle_async_request(pinned)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                last = exc
        raise last or httpx.ConnectError("no address answered")

    async def aclose(self) -> None:
        await self._inner.aclose()


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        return False
    return True


def clean_base_url(value: str) -> str:
    """The admin's address, tidied, or ``ValueError`` with a sentence.

    ``http://server:11434`` becomes ``http://server:11434/v1``: every program
    with an OpenAI-compatible API keeps it below a path, and that is the usual
    one.
    """
    text = (value or "").strip()
    if not text:
        raise ValueError("Enter the address of the AI server.")
    if len(text) > 300 or any(c.isspace() or ord(c) < 32 for c in text):
        raise ValueError("That is not a web address.")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise ValueError("That is not a web address.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("The address must start with http:// or https://.")
    if parts.username or parts.password:
        raise ValueError("Put the key in the key box, not in the address.")
    if parts.query or parts.fragment:
        raise ValueError("The address cannot have a ? or a #.")
    host = parts.hostname
    if _is_ip(host) and not address_allowed(host, private_ok=True, https=parts.scheme == "https"):
        # A name is checked when it is looked up, which is at every connection.
        raise ValueError(
            "That address is not allowed: a cloud or link-local address, or one on the internet without https."
        )
    host = f"[{host}]" if ":" in host else host
    default = {"http": 80, "https": 443}[parts.scheme]
    netloc = host if port in (None, default) else f"{host}:{port}"
    path = parts.path.rstrip("/")
    for ending in ("/chat/completions", "/models"):
        path = path.removesuffix(ending)
    return f"{parts.scheme}://{netloc}{path or '/v1'}"


@asynccontextmanager
async def open_client(*, private_ok: bool) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=PinnedTransport(private_ok=private_ok),
        timeout=httpx.Timeout(READ_SECONDS, connect=CONNECT_SECONDS, write=30.0, pool=5.0),
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": "HoppyBrew", "Accept-Encoding": "identity"},
    ) as client:
        yield client


def _connection_error(exc: httpx.HTTPError) -> AIError:
    if isinstance(exc, httpx.ConnectTimeout):
        return AIError("unreachable", "No answer to the connection.")
    if isinstance(exc, httpx.TimeoutException):
        return AIError("timeout")
    if isinstance(exc, httpx.ConnectError):
        text = str(exc)
        if "certificate" in text.lower():
            return AIError("unreachable", "The server's certificate is not trusted.")
        return AIError("unreachable", "The connection was refused.")
    return AIError("interrupted")


async def _read(response: httpx.Response, limit: int) -> bytes:
    """The body, raw. ``Accept-Encoding: identity`` was asked for; a compressed
    answer is refused rather than unpacked, so its size is what it looks like."""
    if response.headers.get("content-encoding", "identity").lower() not in ("", "identity"):
        raise AIError("bad_answer", "The answer is compressed.")
    body = b""
    async for chunk in response.aiter_raw():
        body += chunk
        if len(body) > limit:
            raise AIError("too_large")
    return body


class HTTPFailure(Exception):
    """A status that is not 200, for the provider to make sense of."""

    def __init__(self, status: int, body: bytes):
        super().__init__(status)
        self.status = status
        self.body = body


async def _check_status(response: httpx.Response) -> None:
    if response.status_code == 200:
        return
    if 300 <= response.status_code < 400:
        raise AIError("bad_answer", "The address redirects. Enter the address it redirects to.")
    try:
        body = await _read(response, MAX_ERROR_BYTES)
    except AIError:
        body = b""
    raise HTTPFailure(response.status_code, body)


async def get_json_bytes(
    client: httpx.AsyncClient, url: str, headers: Dict[str, str], params: Optional[dict] = None
) -> bytes:
    try:
        async with client.stream(
            "GET", url, headers=headers, params=params, timeout=httpx.Timeout(20.0, connect=CONNECT_SECONDS)
        ) as response:
            await _check_status(response)
            return await _read(response, MAX_JSON_BYTES)
    except httpx.HTTPError as exc:
        raise _connection_error(exc) from exc


async def post_events(
    client: httpx.AsyncClient, url: str, headers: Dict[str, str], body: Dict[str, Any]
) -> AsyncIterator[str]:
    """POST and yield the ``data`` of each server-sent event as it arrives."""
    try:
        async with client.stream(
            "POST", url, headers={**headers, "Accept": "text/event-stream"}, json=body
        ) as response:
            await _check_status(response)
            if response.headers.get("content-encoding", "identity").lower() not in ("", "identity"):
                raise AIError("bad_answer", "The answer is compressed.")
            async for data in read_events(response.aiter_raw()):
                yield data
    except httpx.HTTPError as exc:
        raise _connection_error(exc) from exc


async def read_events(chunks: AsyncIterator[bytes]) -> AsyncIterator[str]:
    """Server-sent events -> each event's data. Comments and names are skipped."""
    buffer = b""
    data: List[str] = []
    size = total = 0
    async for chunk in chunks:
        total += len(chunk)
        if total > MAX_RESPONSE_BYTES:
            raise AIError("too_large")
        buffer += chunk
        *lines, buffer = buffer.split(b"\n")
        for raw in lines:
            line = raw.rstrip(b"\r")
            if not line:
                if data:
                    yield "\n".join(data)
                data, size = [], 0
            elif line.startswith(b"data:"):
                size += len(line)
                if size > MAX_LINE_BYTES:
                    raise AIError("too_large")
                data.append(line[5:].removeprefix(b" ").decode("utf-8", "replace"))
        if len(buffer) > MAX_LINE_BYTES:
            raise AIError("too_large")
    # A last event without its blank line still counts.
    if buffer.startswith(b"data:"):
        data.append(buffer[5:].strip().decode("utf-8", "replace"))
    if data:
        yield "\n".join(data)
