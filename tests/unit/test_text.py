import pytest

from tactiq.ingest.text import club_key, normalize


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Vinícius Júnior", "vinicius junior"),
        ("Martin Ødegaard", "martin odegaard"),
        ("Jan-Niklas Beste", "jan niklas beste"),
        ("N'Golo Kanté", "ngolo kante"),
        ("  Luka   Modrić ", "luka modric"),
    ],
)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Arsenal FC", "arsenal"),
        ("FC Barcelona", "barcelona"),
        ("Real Madrid", "real madrid"),  # "real" is kept so the Madrid clubs stay distinct
        ("Brighton & Hove Albion", "brighton"),
    ],
)
def test_club_key(raw: str, expected: str) -> None:
    assert club_key(raw) == expected
