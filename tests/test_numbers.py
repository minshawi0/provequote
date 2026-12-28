import pytest

from provequote import check_numbers


@pytest.mark.parametrize("claim, source", [
    ("It has 5 parts", "There are 5 parts"),
    ("8,849 m high", "a height of 8849 metres"),
    ("about 29,000 feet", "a height of 8,849 m"),
    ("8.8 km", "a height of 8,849 m"),
    ("62 miles away", "100 km away"),
    ("300 million users", "299.8 million users"),
    ("1.2 million", "1,234,567 people"),
    ("$5M raised", "raised $5 million"),
    ("water boils at 212 °F", "boils at 100 °C"),
    ("it was -5 °C", "a low of −5 °C"),
    ("24 percent", "24% of people"),
    ("90 minutes", "1.5 hours"),
    ("between 5 and 6 km", "5-6 km"),
    ("uses T1546.004", "technique T1546.004."),
    ("version 1.2.3", "released 1.2.3 today"),
    ("no digits here", "none"),
    ("a 330-metre tower", "330 m tall"),
])
def test_supported(claim, source):
    assert all(n.supported for n in check_numbers(claim, source)), check_numbers(claim, source)


@pytest.mark.parametrize("claim, source", [
    ("6 parts", "5 parts"),
    ("5 km", "5 miles"),
    ("5 km", "5 people"),
    ("1 million", "1.4 million"),
    ("5 billion", "5 million"),
    ("100% of attacks", "99.6% of attacks"),
    ("5 percentage points", "5 percent"),
    ("$5", "€5"),
    ("70 miles", "100 km"),
    ("in 2025", "in 2026"),
    ("5 °C", "-5 °C"),
    ("1 km", "1,5 km"),
    ("uses T1546.004", "technique T1546.005"),
    ("version 1.2.3", "version 1.2.34"),
    ("10 m²", "10 m"),
    ("1.5 dollars", "1.4 dollars"),
])
def test_not_supported(claim, source):
    assert not all(n.supported for n in check_numbers(claim, source)), check_numbers(claim, source)
