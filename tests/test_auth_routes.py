"""Flask routes of the auth module (owner: Beytullah): registration, login, admin, tiers, Q-03."""
from werkzeug.security import generate_password_hash


def count(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchone()["n"]


def set_password(conn, cur, user_id, password="demo1234"):
    cur.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (generate_password_hash(password), user_id))
    conn.commit()


def html(resp):
    return resp.get_data(as_text=True)


# ------------------------------------ registration ----------------------------------------

def test_register_creates_pending_user_with_hashed_password(client, world, conn, cur):
    resp = client.post("/auth/register", data={
        "organization_id": world["org_a"], "full_name": "  Ayşe   Yılmaz ", "email": "Ayse@Example.com",
        "student_no": "150210001", "password": "secret123", "confirm_password": "secret123"})
    assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]
    conn.rollback()
    cur.execute("SELECT * FROM users WHERE email = 'ayse@example.com'")
    row = cur.fetchone()
    assert row["status"] == "pending" and row["role"] == "member" and row["tier_id"] is None
    assert row["full_name"] == "Ayşe Yılmaz"
    assert row["password_hash"] != "secret123" and row["password_hash"].startswith(("scrypt:", "pbkdf2:"))


def test_register_rejects_bad_input_without_inserting(client, world, conn, cur):
    base = {"organization_id": world["org_a"], "full_name": "Valid Name", "email": "new@a.test",
            "password": "secret123", "confirm_password": "secret123"}
    cases = [
        ({"password": "short", "confirm_password": "short"}, "at least 8"),
        ({"confirm_password": "different1"}, "do not match"),
        ({"email": "not-an-email"}, "valid email"),
        ({"email": "M1@A.TEST"}, "already registered"),               # case-insensitive duplicate
        ({"full_name": "A"}, "Full name"),
        ({"full_name": "x" * 101}, "Full name"),
        ({"organization_id": ""}, "Choose an organization"),
        ({"organization_id": "999"}, "organization does not exist"),
        ({"organization_id": "abc"}, "whole number"),
        ({"student_no": "1" * 21}, "Student number"),
    ]
    for override, message in cases:
        resp = client.post("/auth/register", data={**base, **override})
        assert resp.status_code == 200 and message in html(resp), override
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM users WHERE email = 'new@a.test'") == 0


def test_register_duplicate_student_no_in_same_org(client, world, conn, cur):
    cur.execute("UPDATE users SET student_no = '777' WHERE user_id = %s", (world["m1"],))
    conn.commit()
    data = {"organization_id": world["org_a"], "full_name": "Dup", "email": "dup@a.test", "student_no": "777",
            "password": "secret123", "confirm_password": "secret123"}
    assert "already registered" in html(client.post("/auth/register", data=data))
    data["organization_id"] = world["org_b"]  # same number, other organization: fine
    assert client.post("/auth/register", data=data).status_code == 302


# --------------------------------------- login --------------------------------------------

def test_login_success_and_wrong_password(client, world, conn, cur):
    set_password(conn, cur, world["m1"])
    assert "Wrong e-mail or password" in html(client.post("/auth/login", data={"email": "m1@a.test", "password": "nope"}))
    assert "Wrong e-mail or password" in html(client.post("/auth/login", data={"email": "ghost@a.test", "password": "x"}))
    assert client.get("/members/me").status_code == 302
    resp = client.post("/auth/login", data={"email": " M1@A.test ", "password": "demo1234"})
    assert resp.status_code == 302
    assert client.get("/members/me").status_code == 200


def test_pending_rejected_and_deactivated_users_cannot_log_in(client, world, conn, cur):
    cur.execute("""INSERT INTO users (organization_id, full_name, email, password_hash, status)
                   VALUES (%s, 'Rej', 'rej@a.test', 'x', 'rejected')""", (world["org_a"],))
    cur.execute("UPDATE users SET is_active = FALSE WHERE user_id = %s", (world["m2"],))
    conn.commit()
    cur.execute("SELECT user_id FROM users WHERE email = 'rej@a.test'")
    rej = cur.fetchone()["user_id"]
    for uid in (world["pending_a"], rej, world["m2"]):
        set_password(conn, cur, uid)
    for email, message in [("pending@a.test", "waiting for approval"), ("rej@a.test", "rejected"),
                           ("m2@a.test", "deactivated")]:
        resp = client.post("/auth/login", data={"email": email, "password": "demo1234"})
        assert message in html(resp), email
        assert client.get("/members/me").status_code == 302


def test_login_next_parameter_is_not_an_open_redirect(client, world, conn, cur):
    set_password(conn, cur, world["m1"])
    resp = client.post("/auth/login?next=https://evil.example/", data={"email": "m1@a.test", "password": "demo1234"})
    assert resp.headers["Location"] == "/"
    client.post("/auth/logout")
    resp = client.post("/auth/login?next=/members/me", data={"email": "m1@a.test", "password": "demo1234"})
    assert resp.headers["Location"] == "/members/me"


def test_deactivating_a_logged_in_user_ends_their_session(client, login, world, conn, cur):
    login(client, world["m1"])
    assert client.get("/members/me").status_code == 200
    cur.execute("UPDATE users SET is_active = FALSE WHERE user_id = %s", (world["m1"],))
    conn.commit()
    assert client.get("/members/me").status_code == 302


# ------------------------------------ profile / password ----------------------------------

def test_profile_update_and_duplicate_email(client, login, world, conn, cur):
    login(client, world["m1"])
    assert client.get("/auth/profile").status_code == 200
    assert "already in use" in html(client.post("/auth/profile", data={"full_name": "M One", "email": "M2@a.test"}))
    assert client.post("/auth/profile", data={"full_name": "M One", "email": "m1.new@a.test"}).status_code == 302
    conn.rollback()
    cur.execute("SELECT full_name, email FROM users WHERE user_id = %s", (world["m1"],))
    assert cur.fetchone() == {"full_name": "M One", "email": "m1.new@a.test"}


def test_change_password(client, login, world, conn, cur):
    set_password(conn, cur, world["m1"], "oldpass123")
    login(client, world["m1"])
    bad = [({"current_password": "wrong", "new_password": "newpass123", "confirm_password": "newpass123"}, "not correct"),
           ({"current_password": "oldpass123", "new_password": "short", "confirm_password": "short"}, "at least 8"),
           ({"current_password": "oldpass123", "new_password": "newpass123", "confirm_password": "other1234"}, "do not match"),
           ({"current_password": "oldpass123", "new_password": "oldpass123", "confirm_password": "oldpass123"}, "must differ")]
    for data, message in bad:
        assert message in html(client.post("/auth/password", data=data)), message
    assert client.post("/auth/password", data={"current_password": "oldpass123", "new_password": "newpass123",
                                               "confirm_password": "newpass123"}).status_code == 302
    client.post("/auth/logout")
    assert client.post("/auth/login", data={"email": "m1@a.test", "password": "newpass123"}).status_code == 302


# ---------------------------------------- access ------------------------------------------

ADMIN_URLS = ["/auth/users", "/auth/tiers", "/auth/tiers/new", "/auth/users/{m1}/edit"]


def test_only_admins_reach_admin_pages(client, login, world):
    for who, expected in [("m1", 403), ("manager_a", 403), ("admin_a", 200)]:
        login(client, world[who])
        for url in ADMIN_URLS:
            assert client.get(url.format(m1=world["m1"])).status_code == expected, (who, url)
    client.post("/auth/logout")
    assert client.get("/auth/users").status_code == 302


def test_admin_of_other_org_gets_404(client, login, world):
    login(client, world["admin_b"])
    assert client.get(f"/auth/users/{world['m1']}/edit").status_code == 404
    for action in ("approve", "reject", "deactivate", "activate", "delete"):
        target = world["pending_a"] if action in ("approve", "reject") else world["m1"]
        assert client.post(f"/auth/users/{target}/{action}").status_code == 404, action
    cur_tier = "/auth/tiers/1/edit"  # tier 1 belongs to org A
    assert client.get(cur_tier).status_code == 404
    assert client.post("/auth/tiers/1/delete").status_code == 404


# ------------------------------------- admin actions --------------------------------------

def test_approve_then_reapprove_and_reject_rules(client, login, world, conn, cur):
    login(client, world["admin_a"])
    assert client.get("/auth/users?status=pending").status_code == 200
    client.post(f"/auth/users/{world['pending_a']}/approve")
    conn.rollback()
    cur.execute("SELECT status, tier_id, approved_at FROM users WHERE user_id = %s", (world["pending_a"],))
    row = cur.fetchone()
    assert row["status"] == "approved" and row["tier_id"] is not None and row["approved_at"] is not None
    assert "already approved" in html(client.post(f"/auth/users/{world['pending_a']}/approve", follow_redirects=True))
    assert "Only pending" in html(client.post(f"/auth/users/{world['m1']}/reject", follow_redirects=True))


def test_admin_cannot_lock_out_themselves_or_the_last_admin(client, login, world, conn, cur):
    login(client, world["admin_a"])
    me = world["admin_a"]
    assert "your own account" in html(client.post(f"/auth/users/{me}/deactivate", follow_redirects=True))
    assert "your own account" in html(client.post(f"/auth/users/{me}/delete", follow_redirects=True))
    tier = count(cur, "SELECT tier_id AS n FROM membership_tiers WHERE organization_id = %s", (world["org_a"],))
    resp = client.post(f"/auth/users/{me}/edit", data={"role": "member", "tier_id": tier}, follow_redirects=True)
    assert "your own account" in html(resp)
    conn.rollback()
    cur.execute("SELECT role, is_active FROM users WHERE user_id = %s", (me,))
    assert cur.fetchone() == {"role": "org_admin", "is_active": True}


def test_change_role_and_tier_through_flask(client, login, world, conn, cur):
    login(client, world["admin_a"])
    cur.execute("INSERT INTO membership_tiers (organization_id, name, max_active_reservations, max_hours_per_week, "
                "max_advance_days) VALUES (%s, 'Gold', 9, 30, 60) RETURNING tier_id", (world["org_a"],))
    gold = cur.fetchone()["tier_id"]
    cur.execute("SELECT tier_id FROM membership_tiers WHERE organization_id = %s", (world["org_b"],))
    tier_b = cur.fetchone()["tier_id"]
    conn.commit()
    resp = client.post(f"/auth/users/{world['m1']}/edit", data={"role": "member", "tier_id": tier_b}, follow_redirects=True)
    assert "does not belong to your organization" in html(resp)
    resp = client.post(f"/auth/users/{world['m1']}/edit", data={"role": "god", "tier_id": gold}, follow_redirects=True)
    assert "Invalid role" in html(resp)
    assert client.post(f"/auth/users/{world['m1']}/edit", data={"role": "lab_manager", "tier_id": gold}).status_code == 302
    conn.rollback()
    cur.execute("SELECT role, tier_id FROM users WHERE user_id = %s", (world["m1"],))
    assert cur.fetchone() == {"role": "lab_manager", "tier_id": gold}


def test_deactivate_cancels_upcoming_bookings_and_activate_restores_login(client, login, world, conn, cur):
    login(client, world["admin_a"])
    client.post(f"/auth/users/{world['m1']}/deactivate")
    conn.rollback()
    cur.execute("SELECT status FROM reservations WHERE reservation_id = %s", (world["r_m1_future"],))
    assert cur.fetchone()["status"] == "cancelled"
    cur.execute("SELECT status FROM reservations WHERE reservation_id = %s", (world["r_m1_past"],))
    assert cur.fetchone()["status"] == "completed"  # history untouched
    client.post(f"/auth/users/{world['m1']}/activate")
    conn.rollback()
    cur.execute("SELECT is_active FROM users WHERE user_id = %s", (world["m1"],))
    assert cur.fetchone()["is_active"] is True


def test_delete_user_with_history_is_refused_without_history_allowed(client, login, world, conn, cur):
    login(client, world["admin_a"])
    resp = client.post(f"/auth/users/{world['m1']}/delete", follow_redirects=True)
    assert "Deactivate instead" in html(resp)
    client.post(f"/auth/users/{world['pending_a']}/delete")
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM users WHERE user_id = %s", (world["pending_a"],)) == 0
    assert count(cur, "SELECT COUNT(*) AS n FROM users WHERE user_id = %s", (world["m1"],)) == 1


# ------------------------------------------ tiers -----------------------------------------

def test_tier_crud_through_flask(client, login, world, conn, cur):
    login(client, world["admin_a"])
    data = {"name": "Gold", "max_active_reservations": "5", "max_hours_per_week": "20", "max_advance_days": "30"}
    assert client.post("/auth/tiers/new", data=data).status_code == 302
    assert "already exists" in html(client.post("/auth/tiers/new", data=data))
    for field, value in [("max_hours_per_week", "0"), ("max_active_reservations", "-3"), ("max_advance_days", "abc"),
                         ("max_hours_per_week", ""), ("max_hours_per_week", "99999999999"), ("name", "")]:
        resp = client.post("/auth/tiers/new", data={**data, "name": "Other", field: value} if field != "name"
                           else {**data, "name": value})
        assert resp.status_code == 200 and "alert-danger" in html(resp), (field, value)
    conn.rollback()
    cur.execute("SELECT tier_id FROM membership_tiers WHERE name = 'Gold'")
    gold = cur.fetchone()["tier_id"]
    assert client.post(f"/auth/tiers/{gold}/edit", data={**data, "max_hours_per_week": "25", "is_default": "on"}).status_code == 302
    conn.rollback()
    assert count(cur, "SELECT COUNT(*) AS n FROM membership_tiers WHERE organization_id = %s AND is_default",
                 (world["org_a"],)) == 1
    assert "default tier cannot be deleted" in html(client.post(f"/auth/tiers/{gold}/delete", follow_redirects=True))
    cur.execute("SELECT tier_id FROM membership_tiers WHERE name = 'Student' AND organization_id = %s", (world["org_a"],))
    student = cur.fetchone()["tier_id"]
    assert "users are still assigned" in html(client.post(f"/auth/tiers/{student}/delete", follow_redirects=True))
    # removing the default flag without choosing another default is refused
    resp = client.post(f"/auth/tiers/{gold}/edit", data=data, follow_redirects=True)
    assert "needs a default tier" in html(resp)


def test_quota_page_shows_sql(client, login, world):
    login(client, world["admin_a"])
    page = html(client.get("/auth/quota"))
    assert "weekly limit" in page and "HAVING" not in page
    login(client, world["m1"])
    assert client.get("/auth/quota").status_code == 403
