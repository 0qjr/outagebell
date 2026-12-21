from pathlib import Path

import pytest

from outagebell.config import ConfigError, load_config

VALID_ENVIRONMENT = {
    "OUTAGEBELL_PASSWORD_HASH": "scrypt:32768:8:1$salt$digest",
    "OUTAGEBELL_SECRET_KEY": "k" * 32,
    "OUTAGEBELL_LANGUAGE": "en",
}


def test_optional_values_have_defaults():
    config = load_config(VALID_ENVIRONMENT)

    assert config.database_path == Path("outagebell.db")
    assert config.discord_webhook is None
    assert config.proxy_count == 0


@pytest.mark.parametrize(
    ("name", "value", "message_key"),
    [
        ("OUTAGEBELL_PASSWORD_HASH", "", "config_password_hash_missing"),
        ("OUTAGEBELL_PASSWORD_HASH", "plain password", "config_password_hash_invalid"),
        ("OUTAGEBELL_PASSWORD_HASH", "scrypt:32768:8:1", "config_password_hash_invalid"),
        ("OUTAGEBELL_SECRET_KEY", "short", "config_secret_key_invalid"),
        ("OUTAGEBELL_DISCORD_WEBHOOK", "discord.com/api", "config_webhook_invalid"),
        ("OUTAGEBELL_PROXY_COUNT", "-1", "config_proxy_count_invalid"),
        ("OUTAGEBELL_PROXY_COUNT", "many", "config_proxy_count_invalid"),
        ("OUTAGEBELL_LANGUAGE", "de", "config_language_invalid"),
    ],
)
def test_invalid_values_are_rejected(name, value, message_key):
    with pytest.raises(ConfigError) as error:
        load_config({**VALID_ENVIRONMENT, name: value})

    assert error.value.message_key == message_key
