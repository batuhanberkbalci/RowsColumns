"""Milestone 2 feedback / TA note, checked through the code and the web app.

  * every complex query Q-01…Q-06 has a named owner (module header of its queries.py;
    the pages themselves show results only, never SQL — see test_core.py)
  * usage histories can be opened per member and per item (FR-12)
  * role / tier change (FR-02) and maintenance history (FR-09) are reachable from the lists
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

QUERY_OWNERS = [  # M3 report §6.2
    ("app/catalog/queries.py", "Q-01", "İsmail Al Hamdosh"),
    ("app/equipment/queries.py", "Q-02", "Abdullah Khanji"),
    ("app/auth/queries.py", "Q-03", "Beytullah Kaan Baba"),
    ("app/equipment/queries.py", "Q-04", "Abdullah Khanji"),
    ("app/reservations/queries.py", "Q-05", "Malek Al Soufi"),
    ("app/members/queries.py", "Q-06", "Batuhan Berk Balcı"),
]


@pytest.mark.parametrize("path, qid, owner", QUERY_OWNERS)
def test_each_complex_query_names_its_owner(path, qid, owner):
    header = (ROOT / path).read_text(encoding="utf-8").split('"""')[1]
    assert owner in header and qid in header


def test_lab_manager_sees_quota_in_menu(client, login, world):
    login(client, world["manager_a"])
    assert "/auth/quota" in client.get("/").get_data(as_text=True)
    assert client.get("/auth/quota").status_code == 200


def test_usage_history_linked_per_item_and_per_member(client, login, world):
    login(client, world["manager_a"])
    item_page = client.get(f"/equipment/{world['laser1']}/maintenance").get_data(as_text=True)
    assert f"/reservations/usage?equipment_id={world['laser1']}" in item_page
    member_page = client.get(f"/members/users/{world['m1']}").get_data(as_text=True)
    assert f"/reservations/usage?user_id={world['m1']}" in member_page


def test_usage_history_filters_per_member_and_per_item(client, login, world):
    login(client, world["manager_a"])

    def page(**args):
        return client.get("/reservations/usage", query_string=args).get_data(as_text=True)

    past = f"#{world['r_m1_past']}<"
    assert past in page(user_id=world["m1"])
    assert past not in page(user_id=world["m2"])
    assert past in page(equipment_id=world["laser1"])
    assert past not in page(equipment_id=world["camera1"])


def test_role_tier_and_maintenance_history_reachable(client, login, world):
    login(client, world["admin_a"])
    assert f"/auth/users/{world['m1']}/edit" in client.get("/auth/users").get_data(as_text=True)
    assert f"/equipment/{world['laser1']}/maintenance" in client.get("/equipment/").get_data(as_text=True)
