"""Flask routes of the members module (owner: Batuhan): roles, organization isolation, CRUD."""
from datetime import timedelta

from app.members import queries as q


def count(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchone()["n"]


# ---------------------------------------- access ------------------------------------------

def test_anonymous_is_redirected_to_login(client, world):
    resp = client.get("/members/me")
    assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]


def test_member_sees_own_record_but_not_staff_pages(client, login, world):
    login(client, world["m1"])
    assert client.get("/members/me").status_code == 200
    for url in ["/members/certifications", "/members/certifications/new", "/members/penalties",
                "/members/penalties/new", "/members/certifications/risk",
                f"/members/categories/{world['laser']}/certified", f"/members/users/{world['m2']}"]:
        assert client.get(url).status_code == 403, url


def test_staff_pages_load(client, login, world):
    for staff in ("manager_a", "admin_a"):
        login(client, world[staff])
        for url in ["/members/certifications", "/members/certifications/new", "/members/penalties",
                    "/members/penalties/new", "/members/certifications/risk",
                    f"/members/categories/{world['laser']}/certified", f"/members/users/{world['m1']}"]:
            assert client.get(url).status_code == 200, (staff, url)


def test_pending_user_cannot_log_in(client, world):
    client.post(f"/dev/login/{world['pending_a']}")
    assert client.get("/members/me").status_code == 302  # still anonymous


def test_other_organization_records_are_404(client, login, world, cur):
    login(client, world["manager_b"])
    assert client.get(f"/members/users/{world['m1']}").status_code == 404
    assert client.get(f"/members/categories/{world['laser']}/certified").status_code == 404


# -------------------------------- certifications through Flask ----------------------------

def test_grant_renew_revoke_through_flask(client, login, world, conn, cur):
    login(client, world["manager_a"])
    expires = (world["today"] + timedelta(days=60)).isoformat()
    resp = client.post("/members/certifications/new",
                       data={"user_id": world["m1"], "category_id": world["laser"], "expires_at": expires})
    assert resp.status_code == 302
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM user_certifications WHERE status = 'active'") == 1

    resp = client.post(f"/members/certifications/{world['m1']}/{world['laser']}/revoke")
    assert resp.status_code == 302
    conn.rollback()
    assert q.get_certification(cur, world["org_a"], world["m1"], world["laser"])["status"] == "revoked"

    resp = client.post(f"/members/certifications/{world['m1']}/{world['laser']}/renew", data={"expires_at": ""})
    assert resp.status_code == 302
    conn.rollback()
    cert = q.get_certification(cur, world["org_a"], world["m1"], world["laser"])
    assert cert["status"] == "active" and cert["expires_at"] is None

    # the member now sees it
    login(client, world["m1"])
    assert b"Laser Cutter" in client.get("/members/me").data


def test_rule_violation_is_flashed_and_nothing_saved(client, login, world, conn, cur):
    login(client, world["manager_a"])
    resp = client.post("/members/certifications/new",
                       data={"user_id": world["m1"], "category_id": world["camera"]}, follow_redirects=True)
    assert resp.status_code == 200 and b"does not require training" in resp.data
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM user_certifications") == 0


def test_cross_org_ids_in_form_are_rejected(client, login, world, conn, cur):
    login(client, world["manager_b"])
    resp = client.post("/members/certifications/new",
                       data={"user_id": world["m1"], "category_id": world["laser"]}, follow_redirects=True)
    assert b"does not belong to your organization" in resp.data
    resp = client.post(f"/members/certifications/{world['m1']}/{world['laser']}/revoke")
    assert resp.status_code == 404


def test_only_admin_deletes_certificate(client, login, world, conn, cur):
    q.grant_certification(cur, world["org_a"], world["m1"], world["laser"])
    conn.commit()
    login(client, world["manager_a"])
    assert client.post(f"/members/certifications/{world['m1']}/{world['laser']}/delete").status_code == 403
    login(client, world["admin_a"])
    assert client.post(f"/members/certifications/{world['m1']}/{world['laser']}/delete").status_code == 302
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM user_certifications") == 0


# ----------------------------------- penalties through Flask ------------------------------

def test_record_edit_delete_penalty_through_flask(client, login, world, conn, cur):
    login(client, world["manager_a"])
    resp = client.post("/members/penalties/new", data={
        "user_id": world["m1"], "reason": "no_show", "points": "3",
        "reservation_id": world["r_m1_past"], "notes": "Did not show up"})
    assert resp.status_code == 302
    conn.rollback()
    cur.execute("SELECT penalty_id, issued_by FROM penalties")
    row = cur.fetchone()
    assert row["issued_by"] == world["manager_a"]
    pid = row["penalty_id"]

    # lab manager may not edit/delete (admin only, FR-14)
    assert client.get(f"/members/penalties/{pid}/edit").status_code == 403
    assert client.post(f"/members/penalties/{pid}/delete").status_code == 403

    login(client, world["admin_a"])
    assert client.get(f"/members/penalties/{pid}/edit").status_code == 200
    resp = client.post(f"/members/penalties/{pid}/edit",
                       data={"reason": "damage", "points": "6", "reservation_id": "", "notes": "edited"})
    assert resp.status_code == 302
    conn.rollback()
    assert q.get_penalty(cur, world["org_a"], pid)["points"] == 6

    assert client.post(f"/members/penalties/{pid}/delete").status_code == 302
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM penalties") == 0


def test_invalid_points_flashed(client, login, world):
    login(client, world["manager_a"])
    resp = client.post("/members/penalties/new", data={"user_id": world["m1"], "reason": "no_show", "points": "15"},
                       follow_redirects=True)
    assert b"between 1 and 10" in resp.data


def test_member_sees_own_penalties_and_total(client, login, world, conn, cur):
    q.create_penalty(cur, world["org_a"], world["manager_a"], world["m1"], "late_return", 2)
    q.create_penalty(cur, world["org_a"], world["manager_a"], world["m1"], "misuse", 4)
    conn.commit()
    login(client, world["m1"])
    assert b"6 points total" in client.get("/members/me").data


def test_risk_page_shows_q06_rows(client, login, world):
    login(client, world["manager_a"])
    resp = client.get("/members/certifications/risk")
    assert resp.status_code == 200 and b"missing" in resp.data


def test_certificate_history_pages_and_revoking_twice(client, login, world, conn, cur):
    login(client, world["manager_a"])
    expires = (world["today"] + timedelta(days=60)).isoformat()
    client.post("/members/certifications/new", data={"user_id": world["m1"], "category_id": world["laser"], "expires_at": expires})
    client.post(f"/members/certifications/{world['m1']}/{world['laser']}/revoke")
    resp = client.post(f"/members/certifications/{world['m1']}/{world['laser']}/revoke", follow_redirects=True)
    assert "already revoked" in resp.get_data(as_text=True)
    page = client.get("/members/certifications/history").get_data(as_text=True)
    assert "granted" in page and "revoked" in page and "Manager" in page      # who did it
    assert "revoked" in client.get(f"/members/users/{world['m1']}").get_data(as_text=True)
    login(client, world["m1"])
    assert "Certificate history" in client.get("/members/me").get_data(as_text=True)
    assert client.get("/members/certifications/history").status_code == 403


def test_q06_shows_the_last_certificate_change(client, login, world, conn, cur):
    login(client, world["manager_a"])
    # m1 books laser on day 5 (world); give a certificate, then revoke it -> Q-06 lists 'revoked' with history
    client.post("/members/certifications/new", data={"user_id": world["m1"], "category_id": world["laser"]})
    client.post(f"/members/certifications/{world['m1']}/{world['laser']}/revoke")
    rows = q.certification_risk(cur, world["org_a"])
    row = [r for r in rows if r["user_id"] == world["m1"]][0]
    assert row["risk"] == "revoked" and row["last_action"] == "revoked" and row["last_changed_by"] == "Manager"
