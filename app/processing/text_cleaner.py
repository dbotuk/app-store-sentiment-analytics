import re

_URL_PATTERN = re.compile(r"https?://\S+|www\.\S+")
_WHITESPACE_PATTERN = re.compile(r"\s+")


def clean_text(text: str) -> str:
    without_urls = _URL_PATTERN.sub(" ", text)
    normalized_whitespace = _WHITESPACE_PATTERN.sub(" ", without_urls)
    return normalized_whitespace.strip().lower()
