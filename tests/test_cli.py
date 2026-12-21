import pytest
from werkzeug.security import check_password_hash

from outagebell import __version__, cli


def answer_prompts(monkeypatch, *answers):
    remaining = iter(answers)
    monkeypatch.setattr(cli, "getpass", lambda prompt: next(remaining))


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])

    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"outagebell {__version__}"


@pytest.mark.parametrize("arguments", [["--lang", "fr", "--help"], ["--help", "--lang", "fr"]])
def test_help_follows_the_language_option(arguments, capsys):
    with pytest.raises(SystemExit):
        cli.main(arguments)

    assert "Surveille des sites web" in capsys.readouterr().out


def test_hash_matches_the_password(monkeypatch, capsys):
    answer_prompts(monkeypatch, "long enough password", "long enough password")

    assert cli.main(["hash-password"]) == 0
    assert check_password_hash(capsys.readouterr().out.strip(), "long enough password")


@pytest.mark.parametrize("answers", [("short",), ("long enough password", "another password")])
def test_unusable_passwords_are_refused(answers, monkeypatch, capsys):
    answer_prompts(monkeypatch, *answers)

    assert cli.main(["hash-password"]) == 2
    assert capsys.readouterr().out == ""
