import pytest

from outagebell.app import create_app


@pytest.fixture
def client(make_config):
    return create_app(make_config()).test_client()


def test_status_page_does_not_exist_without_a_public_site(client, add_site):
    add_site()

    assert client.get("/status").status_code == 404


def test_status_page_shows_only_public_names(client, add_site):
    add_site(name="Shop", url="https://shop.test/secret-path", is_public=True)
    add_site(name="Internal tool", url="https://internal.test/")

    page = client.get("/status").text

    assert "Shop" in page
    assert "secret-path" not in page
    assert "Internal tool" not in page


def test_language_follows_the_browser_then_the_choice(client):
    french = {"Accept-Language": "fr-CA,fr;q=0.9"}
    assert "Mot de passe" in client.get("/login", headers=french).text
    assert "Password" in client.get("/login").text

    client.get("/login?lang=fr")
    assert "Mot de passe" in client.get("/login").text


def test_theme_choice_is_remembered(client):
    client.get("/login?theme=dark")

    assert 'data-theme="dark"' in client.get("/login").text
    assert 'data-theme="dark"' in client.get("/login?theme=%22evil").text


def test_health_check(client):
    assert client.get("/healthz").text == "ok"
