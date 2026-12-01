"""Core: app factory, Flask -> PostgreSQL connectivity, blueprints, stubs."""


def test_health_check_returns_counts_for_all_tables(client, world):
    data = client.get("/health/db").get_json()
    assert data["status"] == "ok" and "PostgreSQL" in data["postgres_version"]
    assert len(data["row_counts"]) == 11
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


def test_stub_pages_render(client, login, world):
    login(client, world["admin_a"])
    for url in ["/catalog/", "/reservations/", "/equipment/", "/auth/"]:
        assert client.get(url).status_code == 200, url
