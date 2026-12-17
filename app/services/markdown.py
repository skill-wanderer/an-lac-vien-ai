"""
Cleans the model's Markdown before it goes to a web page.

The widget sanitizes what it shows. This is a second line of defence for every client: a page in
the collection could ask the model for HTML, a script link or a link to another site. It also drops
addresses the model made up, so a link always leads to a page that was found.
"""

import re
from collections.abc import Iterable

_URL = r"(?:[^()\s<>]|\([^()\s]*\))+"
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(rf"\[([^\[\]]+)\]\(\s*<?({_URL})>?(?:\s+[^)]*)?\)")
_REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:[ \t]*(\S+).*$", re.MULTILINE)
_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
_TAG = re.compile(r"<!--.*?-->|</?[a-zA-Z][^<>]*>", re.DOTALL)
_BARE_URL = re.compile(r"(?<![\w(\[/])(?:https?://|www\.)[^\s<>()\[\]]+")


def _key(url: str) -> str:
    return url.strip("<>").split("#")[0].split("?")[0].rstrip("/.,;:!*_").lower()


def clean_answer(text: str, known_urls: Iterable[str]) -> str:
    """Plain Markdown without HTML or images, linking only to `known_urls`."""
    known = {_key(url) for url in known_urls}

    def if_known(match: re.Match, otherwise: str) -> str:
        return match.group() if _key(match[match.lastindex or 0]) in known else otherwise

    text = _IMAGE.sub(r"\1", text)
    text = _LINK.sub(lambda m: if_known(m, m[1]), text)
    text = _REFERENCE.sub(lambda m: if_known(m, ""), text)
    text = _AUTOLINK.sub(r"\1", text)
    text = _TAG.sub(" ", text)
    # Without its scheme an address stays readable but is no longer a link.
    text = _BARE_URL.sub(lambda m: if_known(m, re.sub(r"^(?:https?://)?(?:www\.)?", "", m.group())), text)
    # Anything that could still open a tag is shown as text.
    return re.sub(r"<(?=[a-zA-Z/!?])", "&lt;", text).strip()
