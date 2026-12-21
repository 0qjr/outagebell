import re

import pytest

from conftest import TEST_PASSWORD, TEST_PASSWORD_HASH
from outagebell.app import create_app
from outagebell.sites import get_site, list_sites

NEW_SITE = {"name": "Blog", "url": "https://blog.test/", "interval": "5"}


@pytest.fixture
def client(make_config):
    return create_app(make_config()).test_client()


def read_token(page):
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]


def post(client, path, form_page="/", **fields):
    token = read_token(client.get(form_page))
    return client.post(path, data={"csrf_token": token, **fields})


def log_in(client, password=TEST_PASSWORD):
    return post(client, "/login", "/login", password=password)


@pytest.fixture
def owner(client):
    log_in(client)
    return client


@pytest.mark.parametrize("path", ["/", "/sites/new", "/sites/1", "/sites/1/edit"])
def test_dashboard_requires_a_login(client, path):
    assert client.get(path).headers["Location"] == "/login"


def test_actions_require_a_login(client, connection, add_site):
    site_id = add_site()
    post(client, f"/sites/{site_id}/delete", "/login")

    assert get_site(connection, site_id) is not None


def test_login_and_logout(client):
    assert log_in(client, "wrong").status_code == 401
    assert log_in(client).headers["Location"] == "/"
    assert client.get("/").status_code == 200

    post(client, "/logout")
    assert client.get("/").status_code == 302


def test_login_is_blocked_after_five_failures(client):
    assert [log_in(client, "wrong").status_code for _ in range(6)] == [401] * 5 + [429]
    assert log_in(client).status_code == 429


def test_changing_the_password_closes_sessions(owner, make_config):
    changed = create_app(make_config(password_hash=TEST_PASSWORD_HASH + "0")).test_client()
    changed.set_cookie("outagebell_session", owner.get_cookie("outagebell_session").value)

    assert changed.get("/").status_code == 302


@pytest.mark.parametrize("token", [None, "", "wrong", "\u00e9"])
def test_forms_without_a_valid_token_are_refused(owner, connection, token):
    fields = NEW_SITE if token is None else {**NEW_SITE, "csrf_token": token}

    assert owner.post("/sites/new", data=fields).status_code == 400
    assert list_sites(connection) == []


@pytest.mark.parametrize(("proxy_count", "is_secure"), [(0, False), (1, True)])
def test_cookie_is_secure_behind_a_trusted_https_proxy(make_config, proxy_count, is_secure):
    client = create_app(make_config(proxy_count=proxy_count)).test_client()

    response = client.get("/login", headers={"X-Forwarded-Proto": "https"})

    assert ("Secure" in response.headers["Set-Cookie"]) == is_secure
    assert "HttpOnly" in response.headers["Set-Cookie"]


def test_site_lifecycle(owner, connection):
    created = post(owner, "/sites/new", "/sites/new", **NEW_SITE)
    site_id = list_sites(connection)[0]["id"]
    assert created.headers["Location"] == f"/sites/{site_id}"

    post(owner, f"/sites/{site_id}/edit", f"/sites/{site_id}/edit", **{**NEW_SITE, "name": "News"})
    assert get_site(connection, site_id)["name"] == "News"

    post(owner, f"/sites/{site_id}/pause", f"/sites/{site_id}")
    assert get_site(connection, site_id)["is_paused"]

    post(owner, f"/sites/{site_id}/resume", f"/sites/{site_id}")
    assert not get_site(connection, site_id)["is_paused"]

    post(owner, f"/sites/{site_id}/delete", f"/sites/{site_id}/edit")
    assert get_site(connection, site_id) is None


def test_invalid_site_keeps_the_typed_values(owner, connection):
    response = post(owner, "/sites/new", "/sites/new", name="Blog", url="blog.test", interval="5")

    assert response.status_code == 422
    assert 'value="blog.test"' in response.text
    assert list_sites(connection) == []


def test_site_content_is_escaped(owner, add_site):
    site_id = add_site(name="<script>alert(1)</script>", expected_text="<b>bold</b>")

    for path in ("/", f"/sites/{site_id}", f"/sites/{site_id}/edit"):
        page = owner.get(path).text
        assert "<script>alert" not in page
        assert "<b>bold" not in page


@pytest.mark.parametrize("period", ["24h", "7d", "30d", "unknown"])
def test_detail_page_accepts_every_period(owner, add_site, period):
    assert owner.get(f"/sites/{add_site()}?period={period}").status_code == 200


def test_unknown_site_is_not_found(owner):
    assert owner.get("/sites/999").status_code == 404


def test_security_headers_are_present(client):
    headers = client.get("/login").headers

    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
