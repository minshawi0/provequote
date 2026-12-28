import gzip
import time

import httpx
import pytest

from provequote import ReadError, UnsafeURL, read
from provequote.reader import MAX_BYTES, html_to_text, is_public

PUBLIC = "93.184.215.14"


def site(handler, addresses=(PUBLIC,)):
    return {"transport": httpx.MockTransport(handler), "resolver": lambda host, port: list(addresses)}


def html(body, **headers):
    return httpx.Response(200, headers={"content-type": "text/html", **headers}, stream=httpx.ByteStream(body))


def never(request):
    raise AssertionError(f"connected to {request.url}")


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
    "::1", "::", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe",
    "64:ff9b:1::1", "2002:7f00:1::", "ff02::1",
])
def test_private_addresses_are_refused(address):
    assert not is_public(address)
    with pytest.raises(UnsafeURL):
        read("http://attacker.example/", **site(never, [address]))


def test_public_addresses_are_allowed():
    assert is_public(PUBLIC) and is_public("2606:4700:4700::1111") and is_public("64:ff9b::5db8:d70e")


def test_one_private_address_among_public_ones_is_refused():
    with pytest.raises(UnsafeURL):
        read("http://attacker.example/", **site(never, [PUBLIC, "127.0.0.1"]))


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com/", "http://user:pw@example.com/",
                                 "http://example.com:22/", "http:///x", "not a url", ""])
def test_other_kinds_of_url_are_refused(url):
    with pytest.raises(UnsafeURL):
        read(url, **site(never))


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://[::1]/", "http://2130706433/", "http://localhost/"])
def test_real_lookup_of_local_names_is_refused(url):
    with pytest.raises(ReadError):  # some systems refuse the odd spellings already in the lookup
        read(url, transport=httpx.MockTransport(never))


def test_every_redirect_is_checked():
    def resolver(host, port):
        return ["169.254.169.254"] if host == "metadata.example" else [PUBLIC]

    def handler(request):
        assert request.headers["host"] == "good.example"
        return httpx.Response(302, headers={"location": "http://metadata.example/latest/"})

    with pytest.raises(UnsafeURL):
        read("http://good.example/", resolver=resolver, transport=httpx.MockTransport(handler))


def test_dns_rebinding_connects_to_the_checked_address():
    answers = iter([[PUBLIC], ["127.0.0.1"]])
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers["host"], request.extensions["sni_hostname"]))
        return html(b"<p>hello</p>")

    page = read("https://rebind.example/a", resolver=lambda h, p: next(answers), transport=httpx.MockTransport(handler))
    assert seen == [(PUBLIC, "rebind.example", "rebind.example")]
    assert page.url == "https://rebind.example/a" and page.text == "hello"


def test_relative_redirect_and_redirect_loop():
    def handler(request):
        return html(b"<p>done</p>") if request.url.path == "/b" else httpx.Response(301, headers={"location": "/b"})

    assert read("http://good.example/a", **site(handler)).url == "http://good.example/b"
    with pytest.raises(ReadError, match="too many redirects"):
        read("http://good.example/", **site(lambda r: httpx.Response(302, headers={"location": "/"})))


def test_next_address_is_tried_when_the_first_is_down():
    def handler(request):
        if request.url.host == PUBLIC:
            raise httpx.ConnectError("down")
        return html(b"<p>second</p>")

    assert read("http://good.example/", **site(handler, [PUBLIC, "1.1.1.1"])).text == "second"


def test_large_pages_and_zip_bombs_are_stopped():
    with pytest.raises(ReadError, match="larger"):
        read("http://good.example/", **site(lambda r: html(b"a" * (MAX_BYTES + 1))))
    bomb = gzip.compress(b"a" * 50_000_000)
    with pytest.raises(ReadError, match="larger"):
        read("http://good.example/", **site(lambda r: raw(bomb)))


def raw(content, encoding="gzip"):
    return httpx.Response(200, headers={"content-type": "text/html", "content-encoding": encoding},
                          stream=httpx.ByteStream(content))


def test_compressed_pages():
    assert read("http://good.example/", **site(lambda r: raw(gzip.compress(b"<p>small</p>")))).text == "small"
    with pytest.raises(ReadError, match="damaged"):
        read("http://good.example/", **site(lambda r: raw(b"not gzip")))
    with pytest.raises(ReadError, match="unsupported"):
        read("http://good.example/", **site(lambda r: raw(b"x", "br")))


def test_http_errors_and_other_files():
    with pytest.raises(ReadError, match="404"):
        read("http://good.example/", **site(lambda r: httpx.Response(404)))
    with pytest.raises(ReadError, match="not a web page"):
        read("http://good.example/", **site(lambda r: httpx.Response(200, headers={"content-type": "image/png"})))


def test_hostile_markup_is_not_slow():
    start = time.monotonic()
    html_to_text("<sup>[" * 200_000)
    html_to_text("<sup>" + "[" * 1_000_000)
    assert time.monotonic() - start < 10


def test_html_to_text():
    page = """<title>T</title><script>var x = "<p>hidden</p>"</script><style>p{}</style>
    <p>It is <b>8</b>,849&nbsp;m high.<sup class="ref"><a href="#1">[3]</a></sup> Next<br>line</p>
    <table><tr><td>one</td><td>two</td></tr></table>10<sup>6</sup> <svg><title>icon</title></svg>end"""
    assert html_to_text(page) == "T\nIt is 8,849\u00a0m high. Next\nline\none\ntwo\n10^6 end".replace("\u00a0", " ")
