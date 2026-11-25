"""Name normalization shared by team and player matching."""

import re
import unicodedata

# Letters that Unicode decomposition does not reduce to ASCII.
_SPECIAL = str.maketrans(
    {
        "ø": "o",
        "Ø": "o",
        "ł": "l",
        "Ł": "l",
        "ß": "ss",
        "đ": "d",
        "Đ": "d",
        "æ": "ae",
        "Æ": "ae",
        "œ": "oe",
        "Œ": "oe",
        "ı": "i",  # noqa: RUF001 - Turkish dotless i, mapped on purpose
        "ð": "d",
        "þ": "th",
    }
)
_NON_ALNUM = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")

# Club-name tokens that carry no identity ("FC Barcelona" vs "Barcelona").
CLUB_NOISE = frozenset(
    {
        "fc",
        "cf",
        "afc",
        "ac",
        "as",
        "ssc",
        "sc",
        "us",
        "ss",
        "rc",
        "rcd",
        "sd",
        "ud",
        "cd",
        "ca",
        "club",
        "de",
        "di",
        "calcio",
        "football",
        "futbol",
        "1",
        "04",
        "05",
        "1899",
        "1900",
        "1909",
        "1913",
        "vfb",
        "vfl",
        "tsg",
        "sv",
        "fsv",
        "bsc",
        "ogc",
        "stade",
        "olympique",
        "losc",
        "the",
        "and",
        "hove",
        "albion",
        "balompie",
        "sad",
    }
)


def normalize(text: str) -> str:
    """Lowercase ASCII with single spaces: "Vinícius Júnior" -> "vinicius junior"."""
    text = text.translate(_SPECIAL)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = _NON_ALNUM.sub(" ", text.replace("-", " ").replace("'", ""))
    return _SPACES.sub(" ", text).strip()


def club_key(name: str) -> str:
    """Normalized club name without generic tokens: "Arsenal FC" -> "arsenal"."""
    tokens = [t for t in normalize(name).split() if t not in CLUB_NOISE]
    return " ".join(tokens) or normalize(name)
