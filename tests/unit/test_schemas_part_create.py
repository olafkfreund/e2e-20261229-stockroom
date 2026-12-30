# Criterion (AC#2): invalid SKU, empty name, reorder_level below 0 rejected
# by PartCreate (and the normalize_sku validator).
import pytest
from pydantic import ValidationError

from stockroom.schemas import PartCreate


def _valid(**overrides):
    data = {"sku": "ABC-123", "name": "Widget", "reorder_level": 0}
    data.update(overrides)
    return data


def test_part_create_valid_payload_accepted():
    part = PartCreate(**_valid())
    assert part.name == "Widget"


@pytest.mark.parametrize(
    "bad_sku",
    ["", "   ", "has space", "bad/sku", "sku!", "a@b"],
    ids=["empty", "blank", "space", "slash", "bang", "at"],
)
def test_part_create_invalid_sku_rejected(bad_sku):
    with pytest.raises(ValidationError):
        PartCreate(**_valid(sku=bad_sku))


@pytest.mark.parametrize("bad_name", ["", "   "], ids=["empty", "blank"])
def test_part_create_empty_name_rejected(bad_name):
    with pytest.raises(ValidationError):
        PartCreate(**_valid(name=bad_name))


@pytest.mark.parametrize("level", [-1, -100], ids=["minus-one", "minus-hundred"])
def test_part_create_negative_reorder_level_rejected(level):
    with pytest.raises(ValidationError):
        PartCreate(**_valid(reorder_level=level))


def test_part_create_reorder_level_zero_accepted():
    part = PartCreate(**_valid(reorder_level=0))
    assert part.reorder_level == 0
