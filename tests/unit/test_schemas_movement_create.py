# Criterion (AC#4): a movement with change of 0 or an empty reason is rejected
# (returns 422), so MovementCreate must raise a validation error for both.
import pytest
from pydantic import ValidationError

from stockroom.schemas import MovementCreate


def test_movement_create_change_zero_raises_validation_error():
    with pytest.raises(ValidationError):
        MovementCreate(change=0, reason="restock")


def test_movement_create_empty_reason_raises_validation_error():
    with pytest.raises(ValidationError):
        MovementCreate(change=5, reason="")


def test_movement_create_zero_change_and_empty_reason_raises_validation_error():
    with pytest.raises(ValidationError):
        MovementCreate(change=0, reason="")


@pytest.mark.parametrize(
    "change",
    [5, -3],
    ids=["positive", "negative"],
)
def test_movement_create_nonzero_change_and_reason_is_valid(change):
    m = MovementCreate(change=change, reason="adjustment")
    assert m.change == change
    assert m.reason == "adjustment"
