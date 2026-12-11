"""Core: app factory, Flask -> PostgreSQL connectivity, blueprints, stubs."""


def test_health_check_returns_counts_for_all_tables(client, world):
    data = client.get("/health/db").get_json()
    assert data["status"] == "ok" and "PostgreSQL" in data["postgres_version"]
    assert len(data["row_counts"]) == 12
    assert data["row_counts"]["organizations"] == 2


def test_home_page_lists_organizations_from_db(client, world):
    resp = client.get("/")
    assert resp.status_code == 200 and b"Org A" in resp.data and b"Org B" in resp.data


def test_all_blueprints_registered(app):
    assert {"main", "auth", "catalog", "equipment", "reservations", "members", "dev"} <= set(app.blueprints)


def test_dev_login_and_logout(client, login, world):
    login(client, world["m1"])
    assert client.get("/members/me").status_code == 200
    client.post("/auth/logout")
    assert client.get("/members/me").status_code == 302


def test_every_module_landing_page_renders(client, login, world):
    login(client, world["admin_a"])
    for url in ["/catalog/", "/reservations/", "/equipment/", "/auth/", "/locations/", "/categories/",
                "/members/me"]:
        resp = client.get(url, follow_redirects=True)
        assert resp.status_code == 200, url
        assert b"not implemented yet" not in resp.data, url


def test_database_error_safety_net_returns_400_not_500(app, client, login, world):
    """A constraint violation nobody caught becomes a 400 page naming the constraint."""
    from app.db import transaction

    @app.route("/_test/violate")
    def _violate():
        with transaction() as cur:
            cur.execute("INSERT INTO organizations (name, type) VALUES ('X', 'spaceship')")
        return "unreachable"

    resp = client.get("/_test/violate")
    page = resp.get_data(as_text=True)
    assert resp.status_code == 400 and "not saved" in page and "not allowed" in page
    assert "organizations_type_check" not in page and "violates" not in page   # no technical details for users


def test_logged_in_users_see_only_their_own_organization(client, login, world):
    page = client.get("/").get_data(as_text=True)                      # guest: names to register
    assert "Org A" in page and "Org B" in page
    login(client, world["m1"])
    page = client.get("/").get_data(as_text=True)
    assert "Org A" in page and "Org B" not in page
    login(client, world["admin_b"])
    page = client.get("/").get_data(as_text=True)
    assert "Org B" in page and "Org A" not in page


def test_home_dashboard_shows_numbers(client, login, world):
    """Regression: a column named 'items' rendered dict.items ('<built-in method items ...>')."""
    login(client, world["admin_a"])
    page = client.get("/").get_data(as_text=True)
    assert "built-in method" not in page and "<function" not in page
    assert 'href="/catalog/">2</a>' in page   # CAM-1 and LAS-1 in org A


def test_no_developer_details_on_any_page(client, login, world):
    """Users never see SQL, constraint names or developer links."""
    pages = ["/", "/catalog/", "/catalog/search", "/reservations/", "/reservations/manage", "/reservations/utilization",
             "/equipment/", "/equipment/due", "/locations/", "/categories/", "/auth/users", "/auth/tiers", "/auth/quota",
             "/members/certifications", "/members/certifications/history", "/members/certifications/risk",
             "/members/penalties", "/members/me", "/auth/profile"]
    login(client, world["admin_a"])
    for url in pages:
        page = client.get(url).get_data(as_text=True)
        for marker in ("SQL used", "SELECT ", "ON DELETE", "trg_", "fk_", "Q-0", "health/db", "Query owner"):
            assert marker not in page, (url, marker)
