# provequote

**Did the AI make that up?** `provequote` opens the web page, checks that the quote is really there, and checks that
the numbers in the claim match the quote.

It uses plain code, not another AI model, so the same input gives the same answer and there is nothing to pay for.

```console
$ provequote check https://en.wikipedia.org/wiki/Eiffel_Tower \
    --quote "The tower is 330 metres" --claim "It is about 1,083 ft tall"
PASS
  number 1,083 ft: ok
  on the page: ...The tower is 330 metres (1,083 ft) tall, about the same height as an 81-storey building...

$ provequote check https://en.wikipedia.org/wiki/Eiffel_Tower --quote "The tower is 400 metres tall"
FAIL
  - the quote is not on the page
```

## Install

Python 3.10 or newer. For the command line, use [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/):

```bash
uv tool install git+https://github.com/minshawi0/provequote
# or
pipx install git+https://github.com/minshawi0/provequote
```

To use it in your Python code, install it inside a virtual environment:

```bash
pip install git+https://github.com/minshawi0/provequote
```

If `pip` answers `externally-managed-environment` (Ubuntu, Debian and others), you are outside a virtual environment:
use one of the two commands above.

## Use it in Python

Ask your AI model to return a source URL and an exact quote with every claim, then check each one:

```python
from provequote import check

result = check(
    url="https://en.wikipedia.org/wiki/Eiffel_Tower",
    quote="The tower is 330 metres",
    claim="It is about 1,083 ft tall",
)
result.ok        # True
result.status    # "pass", "fail" or "unreadable"
result.problems  # what went wrong, in plain words
result.context   # the text around the quote
```

Already have the text? Use `check_text(text, quote, claim)`. On the command line, `--json` prints JSON, and the exit
code is 0 for pass, 1 for fail and 2 when the page could not be checked.

## What it checks

| Check | Rule |
|---|---|
| **Quote** | Word for word on the page. Only case, spacing, curly quotes and dashes may differ. |
| **Numbers** | Each number in the claim must be in the quote: the same, a fair rounding, or a unit conversion (330 m = 1,083 ft). "100%" does not match 99.6%. |
| **URL** | Must be a public web address (see below). |

## Safe page reading

When an AI chooses which links to open, an attacker can feed it a link to your own network, such as a cloud server's
metadata address `169.254.169.254`. This is server-side request forgery (SSRF). For the first link and for every
redirect, `provequote`:

- allows only `http` and `https` on ports 80 and 443, with no password in the URL
- refuses the host if **any** of its addresses is private, local or reserved, including IPv4 hidden inside IPv6
- connects to the exact address it checked, so a second DNS answer cannot swap it (DNS rebinding)
- still verifies the TLS certificate against the real host name
- ignores proxy settings, and limits redirects, time and size (measured after unpacking)

## What it does not do

- **A pass does not mean the claim is true.** It means the quote is on the page and the numbers match. The page can be
  wrong, and a claim can still twist a real quote. Read `context`: "safe for children" is also found inside "not safe
  for children".
- It does not run JavaScript, read PDFs or get past pages that block automated readers. Those come back as
  `unreadable`, or as `fail` when the page shows other text.
- It does not check number words such as "three", or convert currencies.
- The time limit does not cover a slow DNS lookup.
- It is a second layer. Keep blocking private addresses in your firewall too.

## Development

```bash
uv sync
uv run ruff check .
uv run pytest
```

Found a way past the URL checks? Please [report it privately](https://github.com/minshawi0/provequote/security/advisories/new)
rather than in a public issue.

## License

MIT
