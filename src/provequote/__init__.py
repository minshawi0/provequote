"""Check that a quote is really on a web page, and that the numbers in a claim match the quote."""

from .check import Result, check, check_text
from .numbers import NumberCheck, check_numbers
from .quotes import QuoteMatch, find_quote
from .reader import Page, ReadError, UnsafeURL, read

__version__ = "0.1.0"
__all__ = ["NumberCheck", "Page", "QuoteMatch", "ReadError", "Result", "UnsafeURL", "check", "check_numbers",
           "check_text", "find_quote", "read"]
