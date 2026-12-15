import pytest

from balance_bot import parsing


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("12500", 12500),
        ("12 500", 12500),
        ("12 500", 12500),
        ("12,500", 12500),
        ("+300", 300),
        ("-300", -300),
        ("abc", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_int_amount(raw, expected):
    assert parsing.parse_int_amount(raw) == expected


@pytest.mark.parametrize(
    "value, expected",
    [(12500, "12 500"), (999, "999"), (-1500, "-1 500"), (0, "0"), (None, "не установлен")],
)
def test_format_amount(value, expected):
    assert parsing.format_amount(value) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("получил 12500", 12500),
        ("Получила: 15 000", 15000),
        ("выдано - 20000", 20000),
        ("получил 15000 на проезд", 15000),
        ("привет", None),
        ("-500 такси", None),
    ],
)
def test_match_received(text, expected):
    assert parsing.match_received(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("-1000 пицца", (-1000, "пицца")),
        ("- 1000", (-1000, "")),
        ("-1 000 обед с командой", (-1000, "обед с командой")),
        ("потратил 3000", (-3000, "")),
        ("списала: 450 кофе", (-450, "кофе")),
        ("получил 500", None),
        ("привет", None),
    ],
)
def test_match_expense(text, expected):
    assert parsing.match_expense(text) == expected


@pytest.mark.parametrize(
    "text, remaining, name",
    [
        ("получил 12500", "получил 12500", "me"),
        ("-2000 такси", "-2000 такси", "me"),
        ("Баланс Анна получил 15000", "получил 15000", "Анна"),
        ("Баланс Анна -1500 обед", "-1500 обед", "Анна"),
        ("Баланс Анна", "", "Анна"),
        ("для Ивана выдано 20000", "выдано 20000", "Ивана"),
        ("для Ивана потратил 3000", "потратил 3000", "Ивана"),
        ("сколько у Ивана", "", "Ивана"),
        ("Анна потратил 500", "потратил 500", "Анна"),
        ("Анна: -500 такси", "-500 такси", "Анна"),
        ("баланс", "баланс", "me"),
    ],
)
def test_extract_target(text, remaining, name):
    assert parsing.extract_target(text, "me") == (remaining, name)


def test_extracted_text_still_parses():
    remaining, name = parsing.extract_target("Баланс Анна -1500 обед", "me")
    assert name == "Анна"
    assert parsing.match_expense(remaining) == (-1500, "обед")


def test_is_balance_query():
    assert parsing.is_balance_query("")
    assert parsing.is_balance_query("баланс")
    assert parsing.is_balance_query("сколько осталось")
    assert not parsing.is_balance_query("привет")


def test_extract_mentions():
    assert parsing.extract_mentions("@ann получил 100 @bob") == ["ann", "bob"]
