import json

import httpx

import provequote.cli as cli
from provequote import Result, check, check_text

TEXT = "The Eiffel Tower is 330 metres tall. " * 2 + "It opened in 1889 and has 1,665 steps to the top. " * 4


def options(body, content_type="text/html"):
    def reply(request):
        return httpx.Response(200, headers={"content-type": content_type}, stream=httpx.ByteStream(body.encode()))

    return {"transport": httpx.MockTransport(reply), "resolver": lambda h, p: ["1.1.1.1"]}


def test_pass():
    r = check("https://a.example/", "The Eiffel Tower is 330 metres tall", "It is 1,083 feet tall", **options(TEXT))
    assert r.ok and r.url == "https://a.example/" and r.numbers[0].supported


def test_the_claim_is_compared_with_the_quote_not_the_whole_page():
    r = check_text(TEXT, "The Eiffel Tower is 330 metres tall", "It has 1,665 steps")
    assert r.status == "fail" and "1,665" in r.problems[0] and r.context


def test_invented_quote():
    r = check_text(TEXT, "The Eiffel Tower is 400 metres tall")
    assert not r.ok and r.nearest == "The Eiffel Tower is 330 metres tall."


def test_unreadable():
    assert check("http://127.0.0.1/", "a quote that is long").status == "unreadable"
    empty = check("https://a.example/", "a quote that is long", **options("<div id=app></div>"))
    assert empty.status == "unreadable" and "JavaScript" in empty.problems[-1]


def test_command_line(monkeypatch, capsys):
    nasty = Result("fail", ["the quote is not on the page"], nearest="red \x1b[31mtext")
    monkeypatch.setattr(cli, "check", lambda *a: nasty)
    assert cli.main(["check", "https://a.example/", "--quote", "x"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL") and "\x1b" not in out
    assert cli.main(["check", "https://a.example/", "--quote", "x", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "fail"
    assert cli.main(["read", "http://127.0.0.1/"]) == 2
