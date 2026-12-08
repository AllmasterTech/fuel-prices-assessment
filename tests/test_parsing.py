import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from common.highways import parse_address_highways, parse_route_highways
from locations.normalization import city_key
from locations.states import parse_state
from planner.polyline import cumulative_miles, decode_polyline
from tests.factories import Point, encode_polyline


@pytest.mark.parametrize(
    ("address", "state", "expected"),
    [
        ("I-44, EXIT 283 & US-69", "OK", {"I-44", "US-69"}),
        ("I-86/SR-17, EXIT 51A & CR-64", "NY", {"I-86", "NY-17"}),
        ("I-35E, EXIT 42", "TX", {"I-35E"}),
        ("US HWY 41", "WI", {"US-41"}),
        ("SR-12 & FM-1136", "TX", {"TX-12", "FM-1136"}),
        ("ASHLEY PHOSPHATE RD", "SC", set()),
    ],
)
def test_address_highways(address: str, state: str, expected: set[str]) -> None:
    assert parse_address_highways(address, state) == expected


@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        ("I 80; I 90", {"I-80", "I-90"}),
        ("I 80 Expr", {"I-80"}),
        ("I 80; PA 28 Truck", {"I-80", "PA-28"}),
        ("K 10", {"KS-10"}),
        ("CR 508", set()),
        ("", set()),
    ],
)
def test_route_highways(ref: str, expected: set[str]) -> None:
    assert parse_route_highways(ref) == expected


@pytest.mark.parametrize(
    ("left", "right"), [("De Forest", "DeForest"), ("St. Louis", "Saint Louis"), ("Coeur d'Alene", "COEUR DALENE")]
)
def test_city_key_ignores_spelling_variants(left: str, right: str) -> None:
    assert city_key(left) == city_key(right)


@pytest.mark.parametrize(
    ("text", "expected"), [("tx", "TX"), ("New  York", "NY"), ("D.C.", "DC"), ("ON", None), ("", None)]
)
def test_parse_state(text: str, expected: str | None) -> None:
    assert parse_state(text) == expected


@given(st.lists(st.tuples(st.floats(-90, 90), st.floats(-180, 180)), min_size=1, max_size=40))
def test_polyline_round_trip(points: list[Point]) -> None:
    np.testing.assert_allclose(decode_polyline(encode_polyline(points)), np.array(points), atol=6e-6)


def test_polyline_reference_example() -> None:
    expected = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    np.testing.assert_allclose(decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@"), expected)


def test_empty_geometry() -> None:
    assert decode_polyline("").shape == (0, 2)
    assert cumulative_miles(np.array([(40.0, -100.0)])).tolist() == [0.0]
