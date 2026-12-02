
import pytest

from app.errors import RuleViolation
from app.reservations.queries import (
    list_my_reservations,
    cancel_reservation,
    utilization_report
)


def test_list_my_reservations(cur, world):
    rows = list_my_reservations(cur, world["m1"])
    assert len(rows) == 2
    assert all(r["user_id"] == world["m1"] for r in rows)


def test_upcoming_reservations(cur, world):
    rows = list_my_reservations(cur, world["m1"], True)
    assert len(rows) == 1
    assert rows[0]["reservation_id"] == world["r_m1_future"]


def test_cancel_reservation(cur, world):
    row = cancel_reservation(
        cur, world["org_a"],
        world["r_m1_future"], world["m1"]
    )
    assert row["status"] == "cancelled"


def test_unauthorized_cancellation(cur, world):
    with pytest.raises(RuleViolation):
        cancel_reservation(
            cur, world["org_a"],
            world["r_m2_future"], world["m1"]
        )


def test_utilization_report(cur, world):
    rows = utilization_report(cur, world["org_a"])

    assert len(rows) == 2
    assert {r["equipment_id"] for r in rows} == {
        world["laser1"], world["camera1"]
    }
    assert all(r["category_rank"] == 1 for r in rows)
