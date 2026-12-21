import re
from string import Formatter

import pytest

from outagebell.translation import (
    detect_system_language,
    format_duration,
    format_percentage,
    load_messages,
    translate_count,
)


def placeholders(text):
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_both_languages_have_the_same_messages():
    english = load_messages("en")
    french = load_messages("fr")

    assert english.keys() == french.keys()
    for key, text in english.items():
        assert placeholders(text) == placeholders(french[key]), key


@pytest.mark.parametrize("language", ["en", "fr"])
def test_messages_do_not_use_dashes_as_punctuation(language):
    for text in load_messages(language).values():
        assert not re.search(r"[\u2013\u2014]|\s-\s", text)


@pytest.mark.parametrize(
    ("environment", "expected"),
    [({"LANG": "fr_FR.UTF-8"}, "fr"), ({"LANG": "de_DE"}, "en"), ({"LC_ALL": "C"}, "en")],
)
def test_system_language_detection(environment, expected):
    assert detect_system_language(environment) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(42, "42 s"), (125, "2 min 5 s"), (7500, "2 h 5 min"), (90000, "1 j 1 h")],
)
def test_durations_use_the_two_largest_units(seconds, expected):
    assert format_duration("fr", seconds) == expected


def test_percentages_are_never_rounded_up_to_perfect():
    assert format_percentage("en", 0.99999) == "99.99%"
    assert format_percentage("fr", 0.995) == "99,5\u202f%"
    assert format_percentage("en", 1) == "100%"


def test_zero_is_singular_in_french_only():
    assert translate_count("fr", "days_left", 0) == "0 jour restant"
    assert translate_count("en", "days_left", 0) == "0 days left"
