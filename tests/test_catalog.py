"""Catalog (FR-06) and Q-01 availability search (owner: İsmail): queries and routes."""
from datetime import datetime, time, timedelta

import pytest

from app.catalog import queries as q
from app.errors import RuleViolation


def at(w, days, hour, minute=0):
    return datetime.combine(w["today"] + timedelta(days=days), time(hour, minute))


def names(rows):
    return sorted(r["name"] for r in rows)


# ------------------------------------------ browse ----------------------------------------

def test_browse_is_scoped_to_org_and_hides_retired(cur, world):
    assert names(q.browse_items(cur, world["org_a"])) == ["CAM-1", "LAS-1"]
    assert names(q.browse_items(cur, world["org_b"])) == ["PRN-1"]
    assert names(q.browse_items(cur, world["org_a"], category_id=world["laser"])) == ["LAS-1"]
    assert q.browse_items(cur, world["org_a"], category_id=world["printer_b"]) == []  # other org's category
    cur.execute("UPDATE equipment SET status = 'retired' WHERE equipment_id = %s", (world["camera1"],))
    assert names(q.browse_items(cur, world["org_a"])) == ["LAS-1"]
    cur.execute("UPDATE equipment SET status = 'out_of_service' WHERE equipment_id = %s", (world["laser1"],))
    assert names(q.browse_items(cur, world["org_a"])) == ["LAS-1"]  # shown, with its status


# ------------------------------------------- Q-01 -----------------------------------------

def test_q01_free_window(cur, world):
    rows = q.availability_search(cur, world["org_a"], at(world, 3, 10), at(world, 3, 12))
    assert names(rows) == ["CAM-1", "LAS-1"]


def test_q01_overlapping_booking_excludes_item_touching_does_not(cur, world):
    # r_m1_future: laser1 day 5 10:00-12:00
    assert names(q.availability_search(cur, world["org_a"], at(world, 5, 11), at(world, 5, 13))) == ["CAM-1"]
    assert names(q.availability_search(cur, world["org_a"], at(world, 5, 9), at(world, 5, 10, 30))) == ["CAM-1"]
    assert names(q.availability_search(cur, world["org_a"], at(world, 5, 12), at(world, 5, 14))) == ["CAM-1", "LAS-1"]
    assert names(q.availability_search(cur, world["org_a"], at(world, 5, 9), at(world, 5, 10))) == ["CAM-1", "LAS-1"]


def test_q01_cancelled_booking_frees_the_item(cur, world):
    cur.execute("UPDATE reservations SET status = 'cancelled' WHERE reservation_id = %s", (world["r_m1_future"],))
    assert "LAS-1" in names(q.availability_search(cur, world["org_a"], at(world, 5, 10), at(world, 5, 12)))


def test_q01_maintenance_and_status(cur, world):
    cur.execute("""INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end, status)
                   VALUES (%s, 'calibration', %s, %s, 'in_progress')""", (world["camera1"], at(world, 3, 8), at(world, 3, 11)))
    assert names(q.availability_search(cur, world["org_a"], at(world, 3, 10), at(world, 3, 12))) == ["LAS-1"]
    assert names(q.availability_search(cur, world["org_a"], at(world, 3, 11), at(world, 3, 12))) == ["CAM-1", "LAS-1"]
    cur.execute("UPDATE equipment SET status = 'out_of_service' WHERE equipment_id = %s", (world["laser1"],))
    assert names(q.availability_search(cur, world["org_a"], at(world, 3, 10), at(world, 3, 12))) == []


def test_q01_session_length_opening_hours_and_filters(cur, world):
    assert q.availability_search(cur, world["org_a"], at(world, 3, 9), at(world, 3, 14)) == []     # 5 h > 4 h
    assert q.availability_search(cur, world["org_a"], at(world, 3, 7), at(world, 3, 9)) == []      # before opening
    assert q.availability_search(cur, world["org_a"], at(world, 3, 17), at(world, 3, 19)) == []    # after closing
    assert names(q.availability_search(cur, world["org_a"], at(world, 3, 10), at(world, 3, 11),
                                       category_id=world["camera"])) == ["CAM-1"]
    assert names(q.availability_search(cur, world["org_b"], at(world, 3, 10), at(world, 3, 11))) == ["PRN-1"]


def test_q01_invalid_window(cur, world):
    with pytest.raises(RuleViolation, match="after the start"):
        q.availability_search(cur, world["org_a"], at(world, 3, 10), at(world, 3, 10))
    with pytest.raises(RuleViolation, match="Choose"):
        q.availability_search(cur, world["org_a"], None, at(world, 3, 10))


def test_item_calendar_lists_bookings_and_maintenance(cur, world):
    cur.execute("""INSERT INTO maintenance_records (equipment_id, type, planned_start, planned_end)
                   VALUES (%s, 'preventive', %s, %s)""", (world["laser1"], at(world, 9, 9), at(world, 9, 12)))
    start = datetime.combine(world["today"], time())
    rows = q.item_calendar(cur, world["laser1"], start, show_names=True)
    assert [r["kind"] for r in rows] == ["reservation", "reservation", "maintenance"]
    assert rows[0]["who"] == "M1"
    assert all(r["who"] is None for r in q.item_calendar(cur, world["laser1"], start))  # guests: no names


# ------------------------------------------ routes ----------------------------------------

def test_guest_catalog_choose_org_and_read_only(client, world):
    page = client.get("/catalog/").get_data(as_text=True)
    assert "Org A" in page and "Org B" in page
    page = client.get(f"/catalog/?org={world['org_a']}").get_data(as_text=True)
    assert "LAS-1" in page and "PRN-1" not in page and "Search a free time window" not in page
    assert client.get("/catalog/?org=999").status_code == 404
    page = client.get(f"/catalog/items/{world['laser1']}?org={world['org_a']}").get_data(as_text=True)
    assert "Availability" in page and "M1" not in page and "Book this item" not in page
    assert client.get(f"/catalog/items/{world['laser1']}?org={world['org_b']}").status_code == 404
    assert client.get(f"/catalog/items/{world['laser1']}").status_code == 404
    assert client.get("/catalog/search").status_code == 302  # login required


def test_member_catalog_search_and_item(client, login, world):
    login(client, world["m2"])
    page = client.get(f"/catalog/?org={world['org_b']}").get_data(as_text=True)  # ?org ignored for members
    assert "LAS-1" in page and "PRN-1" not in page
    s, e = at(world, 5, 10).strftime("%Y-%m-%dT%H:%M"), at(world, 5, 12).strftime("%Y-%m-%dT%H:%M")
    page = client.get(f"/catalog/search?start_time={s}&end_time={e}").get_data(as_text=True)
    assert "1 item(s) free" in page and "CAM-1" in page and "NOT EXISTS" not in page
    page = client.get(f"/catalog/search?start_time={e}&end_time={s}").get_data(as_text=True)
    assert "after the start" in page
    assert "not a valid date" in client.get("/catalog/search?start_time=x&end_time=y").get_data(as_text=True)
    page = client.get(f"/catalog/items/{world['laser1']}").get_data(as_text=True)
    assert "Book this item" in page and "M1" in page
    assert client.get(f"/catalog/items/{world['printer1']}").status_code == 404
