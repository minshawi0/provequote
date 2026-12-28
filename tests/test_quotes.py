import pytest

from provequote import find_quote

PAGE = "Intro text.\nThe tower “was  built” in 1889 — and it’s 330 metres tall. It is not safe for children to climb."


@pytest.mark.parametrize("quote", [
    "The tower \"was built\" in 1889 - and it's 330 metres tall", "the tower “was built” IN 1889",
    '"it is not safe for children"',
])
def test_found_when_only_typography_differs(quote):
    assert find_quote(quote, PAGE).found


@pytest.mark.parametrize("quote", ["The tower was built in 1889", "it's 330 metres high", "ower \"was built\" in 1889",
                                   "The tower \"was built\" in 188", "The tower ... 330 metres tall"])
def test_not_found_when_any_word_differs(quote):
    assert not find_quote(quote, PAGE).found


def test_context_shows_what_the_quote_leaves_out():
    match = find_quote("safe for children", PAGE)
    assert match.found and "It is not safe for children" in match.context


def test_short_quotes_prove_nothing():
    assert "too short" in find_quote("tower", PAGE).problem


def test_nearest_sentence():
    assert find_quote("it is safe for all children to climb", PAGE).nearest == "It is not safe for children to climb."
    assert find_quote("completely unrelated sentence about cooking", PAGE).nearest == ""


def test_quote_does_not_stop_inside_a_number():
    assert not find_quote("the price is 1", "The price is 1.5 dollars").found
    assert find_quote("the price is 1", "The price is 1. Next").found
