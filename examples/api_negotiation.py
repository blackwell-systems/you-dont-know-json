"""Deliberately narrow HTTP negotiation profiles, not general header parsers."""
import re

from wire_formats import response_variant

JSON = "application/json"
MSGPACK = "application/vnd.msgpack"
MEDIA = (JSON, MSGPACK)
TOKEN = r"[!#$%&'*+.^_`|~0-9A-Za-z-]+"
QVALUE = r"(?:0(?:\.[0-9]{0,3})?|1(?:\.0{0,3})?)"


class HeaderError(ValueError):
    pass


def weighted(header, media=False):
    """Unparameterized ranges and optional q only; reject other syntax."""
    if header is None:
        return None
    if header == "" and not media:
        return {}
    if len(header) > 1024:
        raise HeaderError("field too long")
    choices = {}
    prefix = rf"(?:{TOKEN}/{TOKEN})" if media else TOKEN
    for item in header.split(","):
        m = re.fullmatch(rf"\s*({prefix})\s*(?:;\s*q=({QVALUE})\s*)?",
                         item, re.IGNORECASE | re.ASCII)
        if not m:
            raise HeaderError("unsupported preference syntax")
        name, q = m.group(1).lower(), m.group(2) or "1"
        if media and (name.startswith("*/") and name != "*/*"):
            raise HeaderError("unsupported media range")
        if name in choices:
            raise HeaderError("repeated preference")
        whole, _, frac = q.partition(".")
        choices[name] = int(whole) * 1000 + int((frac + "000")[:3])
    return choices


# tag::media-selection[]
def choose_media(header, offered=MEDIA):
    choices = weighted(header, media=True)
    if choices is None:
        return offered[0]

    def quality(media):
        family = media.split("/")[0] + "/*"
        for match in (media, family, "*/*"):
            if match in choices:
                return choices[match]
        return 0

    selected = max(offered, key=quality)
    return selected if quality(selected) else None
# end::media-selection[]


# tag::coding-selection[]
def choose_coding(header, offered=("gzip", "identity")):
    choices = weighted(header)
    if choices is None:
        return "identity"

    def quality(coding):
        if coding in choices:
            return choices[coding]
        if coding == "identity":
            return 0 if choices.get("*") == 0 else 1000
        return choices.get("*", 0)

    selected = max(offered, key=quality)
    return selected if quality(selected) else None
# end::coding-selection[]


def negotiated(value, accept, encoding, media=MEDIA,
               codings=("gzip", "identity")):
    selected = choose_media(accept, media)
    coding = choose_coding(encoding, codings)
    if selected is None or coding is None:
        return None
    return response_variant(value, selected, coding)
