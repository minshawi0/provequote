"""Put the checks together: read the page, find the quote, compare the numbers of the claim with the quote."""

from dataclasses import asdict, dataclass, field

from .numbers import NumberCheck, check_numbers
from .quotes import find_quote
from .reader import ReadError, read

FEW_CHARS = 200


@dataclass
class Result:
    """status: "pass" (every check passed), "fail" (a check failed) or "unreadable" (the page could not be checked)."""

    status: str
    problems: list[str] = field(default_factory=list)
    url: str = ""
    context: str = ""
    nearest: str = ""
    numbers: list[NumberCheck] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == "pass"

    def as_dict(self) -> dict:
        return asdict(self)


def check_text(text: str, quote: str, claim: str = "") -> Result:
    """Check a quote, and optionally a claim based on it, against text you already have."""
    match = find_quote(quote, text)
    # The claim is compared with the quote, not the whole page: some number on a long page always fits.
    numbers = check_numbers(claim, quote) if claim else []
    problems = [match.problem] if match.problem else []
    problems += [f'"{n.text}" in the claim is not supported by the quote' for n in numbers if not n.supported]
    return Result("fail" if problems else "pass", problems, context=match.context, nearest=match.nearest,
                  numbers=numbers)


def check(url: str, quote: str, claim: str = "", **read_options) -> Result:
    """Check a quote, and optionally a claim based on it, against a public web page."""
    try:
        page = read(url, **read_options)
    except ReadError as e:
        return Result("unreadable", [str(e)], url=url)
    result = check_text(page.text, quote, claim)
    result.url = page.url
    if not result.context and len(page.text) < FEW_CHARS:
        result.status = "unreadable"
        result.problems.append("the page has almost no text: it may need JavaScript or block automated readers")
    return result
