import pytest

from outagebell import cli
from outagebell.server import create_app_or_exit, is_reloader_parent


@pytest.mark.parametrize(
    ("debug", "environment", "expected"),
    [(False, {}, False), (True, {}, True), (True, {"WERKZEUG_RUN_MAIN": "true"}, False)],
)
def test_only_one_debug_process_runs_the_scheduler(debug, environment, expected):
    assert is_reloader_parent(debug, environment) == expected


def test_missing_configuration_is_explained(monkeypatch):
    monkeypatch.delenv("OUTAGEBELL_PASSWORD_HASH", raising=False)

    with pytest.raises(SystemExit) as stop:
        cli.main(["run", "--lang", "fr"])

    assert "outagebell hash-password" in stop.value.code


def test_unusable_database_path_is_explained(make_config, tmp_path):
    (tmp_path / "file").write_text("")

    with pytest.raises(SystemExit) as stop:
        create_app_or_exit(make_config(database_path=tmp_path / "file" / "test.db"), "en")

    assert "cannot be opened" in stop.value.code
