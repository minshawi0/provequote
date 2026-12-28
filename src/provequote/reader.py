"""Read a public web page without letting the URL reach a private network (SSRF protection).

For the first URL and again for every redirect:
1. only http(s) on the normal ports, without a username or password in the URL
2. look the host up once, and refuse it if ANY of its addresses is not public
3. connect to the address that was checked. The name is not looked up a second time, so a DNS server cannot answer
   "public" for the check and "private" for the connection (DNS rebinding)
"""

import ipaddress
import re
import socket
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser

import httpx

USER_AGENT = "provequote/0.1 (+https://github.com/minshawi0/provequote)"
MAX_BYTES = 3_000_000
MAX_REDIRECTS = 5
DEFAULT_PORTS = {"http": 80, "https": 443}
NAT64 = ipaddress.ip_network("64:ff9b::/96")
NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")

Resolver = Callable[[str, int], list[str]]


class ReadError(Exception):
    """The page could not be read."""


class UnsafeURL(ReadError):
    """The URL is not allowed: it is not a plain public web address."""


@dataclass
class Page:
    url: str  # the address after redirects
    text: str


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        if ip in NAT64:  # an IPv4 address written inside an IPv6 one: judge the IPv4 address
            return is_public(str(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)))
        if ip.ipv4_mapped:
            return is_public(str(ip.ipv4_mapped))
        if ip.sixtofour or ip.teredo or ip in NAT64_LOCAL:
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def system_resolver(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def checked_addresses(url: httpx.URL, resolver: Resolver = system_resolver) -> list[str]:
    """The addresses that may be connected to for this URL. Raises UnsafeURL if the URL is not allowed."""
    if url.scheme not in DEFAULT_PORTS or not url.host:
        raise UnsafeURL("only http and https addresses are allowed")
    if url.userinfo:
        raise UnsafeURL("a username or password in the URL is not allowed")
    if url.port not in (None, *DEFAULT_PORTS.values()):
        raise UnsafeURL(f"port {url.port} is not allowed")
    host = url.raw_host.decode("ascii")
    try:
        addresses = resolver(host, url.port or DEFAULT_PORTS[url.scheme])
    except (OSError, UnicodeError) as e:
        raise ReadError(f"cannot find the host {host}") from e
    if not addresses:
        raise ReadError(f"cannot find the host {host}")
    if not all(is_public(a) for a in addresses):
        raise UnsafeURL(f"{host} points to an address that is not public")
    return addresses


def _get(url: httpx.URL, address: str, transport: httpx.BaseTransport | None, deadline: float):
    """One request to one checked address -> (redirect target or None, content type, body)."""
    headers = {"Host": url.netloc.decode("ascii"), "User-Agent": USER_AGENT, "Accept-Encoding": "gzip",
               "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1"}
    # sni_hostname: the TLS certificate is still checked against the real host name, not the address.
    # trust_env=False: a proxy from the environment would look the name up again by itself.
    with httpx.Client(transport=transport, trust_env=False, follow_redirects=False, timeout=10) as client:
        request = client.build_request("GET", url.copy_with(host=address, fragment=None), headers=headers,
                                       extensions={"sni_hostname": url.raw_host.decode("ascii"),
                                                   "timeout": httpx.Timeout(10).as_dict()})
        response = client.send(request, stream=True)
        try:
            if response.has_redirect_location:
                return response.headers["location"], "", b""
            if response.status_code != 200:
                raise ReadError(f"the site answered HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "").lower()
            if not re.match(r"text/(html|plain|markdown)|application/xhtml\+xml", content_type):
                raise ReadError(f"not a web page ({content_type[:60] or 'no content type'})")
            return None, content_type, _body(response, deadline)
        finally:
            response.close()


def _body(response: httpx.Response, deadline: float) -> bytes:
    """The body, limited in time and in size AFTER unpacking, so a small zip bomb cannot fill the memory."""
    encoding = response.headers.get("content-encoding", "identity").lower().strip()
    if encoding not in ("identity", "", "gzip", "x-gzip"):
        raise ReadError(f"unsupported compression ({encoding[:20]})")
    unpack = zlib.decompressobj(wbits=31) if "gzip" in encoding else None
    body = bytearray()
    for chunk in response.iter_raw():
        if time.monotonic() > deadline:
            raise ReadError("the page took too long")
        try:
            body += unpack.decompress(chunk, MAX_BYTES + 1 - len(body)) if unpack else chunk
        except zlib.error as e:
            raise ReadError("the page is damaged") from e
        if len(body) > MAX_BYTES:
            raise ReadError(f"the page is larger than {MAX_BYTES:,} bytes")
    return bytes(body)


class _Text(HTMLParser):
    """Page text. Inline tags join ("<b>8</b>49" is "849"), every other tag separates."""

    SKIP = {"script", "style", "noscript", "template", "svg"}
    INLINE = {"a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "dfn", "em", "font", "i", "kbd", "mark", "q",
              "s", "samp", "small", "span", "strong", "time", "u", "var", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skipping: str | None = None
        self.depth = 0
        self.sup: int | None = None  # where the open <sup> starts in out

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            self.depth += tag == self.skipping
        elif tag in self.SKIP:
            self.skipping, self.depth = tag, 1
        elif tag == "sup":
            self.sup = len(self.out)
            self.out.append("^")
        elif tag not in self.INLINE:
            self.out.append("\n")

    def handle_startendtag(self, tag, attrs):
        if not self.skipping and tag not in self.INLINE | self.SKIP:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if self.skipping:
            self.depth -= tag == self.skipping
            if self.depth == 0:
                self.skipping = None
        elif tag == "sup" and self.sup is not None:
            if "".join(self.out[self.sup + 1:]).lstrip().startswith("["):  # a footnote marker like [3]
                del self.out[self.sup:]
            self.sup = None
        elif tag not in self.INLINE and tag != "sup":
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.out.append(data)


def html_to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    parser.close()
    text = re.sub(r"[^\S\n]+", " ", "".join(parser.out))
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def _decode(body: bytes, content_type: str) -> str:
    found = re.search(r"charset=[\"']?([\w-]+)", content_type) or re.search(
        rb"<meta[^>]{0,200}charset=[\"']?([\w-]+)", body[:4096], re.I)
    name = found.group(1) if found else "utf-8"
    try:
        return body.decode(name if isinstance(name, str) else name.decode("ascii"), "replace")
    except (LookupError, UnicodeError):
        return body.decode("utf-8", "replace")


def read(url: str, *, resolver: Resolver = system_resolver, transport: httpx.BaseTransport | None = None,
         timeout: float = 20) -> Page:
    """Read a public web page as text. Raises UnsafeURL or ReadError."""
    deadline = time.monotonic() + timeout
    try:
        current = httpx.URL(url)
    except (httpx.InvalidURL, TypeError) as e:
        raise UnsafeURL("not a valid address") from e
    for _ in range(MAX_REDIRECTS + 1):
        error: Exception | None = None
        for address in checked_addresses(current, resolver)[:4]:
            if time.monotonic() > deadline:
                raise ReadError("the page took too long")
            try:
                location, content_type, body = _get(current, address, transport, deadline)
                break
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                error = e  # try the host's next checked address
            except httpx.HTTPError as e:
                raise ReadError(f"the page could not be read ({type(e).__name__})") from e
        else:
            raise ReadError("cannot connect to the site") from error
        if location is None:
            text = _decode(body, content_type)
            plain = content_type.startswith(("text/plain", "text/markdown"))
            return Page(str(current), text if plain else html_to_text(text))
        try:
            current = current.join(location)
        except httpx.InvalidURL as e:
            raise UnsafeURL("redirect to an address that is not valid") from e
    raise ReadError("too many redirects")
