from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_DEVANAGARI_START = 0x0900
_BLOCK_STARTS = (0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0B80, 0x0C00, 0x0C80, 0x0D00)
_BLOCK_SIZE = 0x80

_CONSONANTS = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "n",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "n",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "ऩ": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ऱ": "r",
    "ल": "l",
    "ळ": "l",
    "ऴ": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
    "क़": "k",
    "ख़": "kh",
    "ग़": "g",
    "ज़": "z",
    "ड़": "r",
    "ढ़": "rh",
    "फ़": "f",
    "य़": "y",
}
_VOWELS = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "ऎ": "e",
    "ऒ": "o",
    "ऑ": "o",
    "ॲ": "e",
}
_SIGNS = {
    "ा": "aa",
    "ि": "i",
    "ी": "ee",
    "ु": "u",
    "ू": "oo",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ॆ": "e",
    "ॊ": "o",
    "ॉ": "o",
    "ॅ": "e",
}
_NASALS = {"ं": "n", "ँ": "n", "ः": "h"}
_VIRAMA = "्"
_NUKTA = "़"

_DIGRAPHS = (
    ("chh", "c"),
    ("ph", "f"),
    ("bh", "b"),
    ("dh", "d"),
    ("th", "t"),
    ("kh", "k"),
    ("gh", "g"),
    ("jh", "j"),
    ("sh", "s"),
    ("ch", "c"),
    ("ck", "k"),
    ("w", "v"),
    ("z", "j"),
    ("q", "k"),
    ("x", "ks"),
    ("ee", "i"),
    ("oo", "u"),
    ("ou", "u"),
    ("aa", "a"),
    ("y", "i"),
)


def to_devanagari(text: str) -> str:
    out = []
    for char in text:
        code = ord(char)
        for start in _BLOCK_STARTS:
            if start <= code < start + _BLOCK_SIZE:
                char = chr(_DEVANAGARI_START + code - start)
                break
        out.append(char)
    return "".join(out)


def transliterate(text: str) -> str:
    text = unicodedata.normalize("NFC", to_devanagari(text))
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        following = text[index + 1] if index + 1 < len(text) else ""
        if following == _NUKTA and char + _NUKTA in _CONSONANTS:
            char, following = char + _NUKTA, text[index + 2] if index + 2 < len(text) else ""
            index += 1
        if char in _CONSONANTS:
            out.append(_CONSONANTS[char])
            if following in _SIGNS:
                out.append(_SIGNS[following])
                index += 1
            elif following == _VIRAMA:
                index += 1
            elif following and (following in _CONSONANTS or following in _NASALS or not following.isascii()):
                out.append("a")
        elif char in _VOWELS:
            out.append(_VOWELS[char])
        elif char in _NASALS:
            out.append(_NASALS[char])
        elif char in _SIGNS or char in (_VIRAMA, _NUKTA):
            pass
        else:
            out.append(char)
        index += 1
    return "".join(out)


def sound_key(text: str) -> str:
    key = transliterate(text).casefold()
    key = re.sub(r"[^a-z]", "", key)
    for source, target in _DIGRAPHS:
        key = key.replace(source, target)
    key = re.sub(r"(.)\1+", r"\1", key)
    return key


def skeleton(key: str) -> str:
    return key[:1] + re.sub(r"[aeiou]", "", key[1:])


def sound_similarity(left: str, right: str) -> float:
    a, b = sound_key(left), sound_key(right)
    if not a or not b:
        return 0.0
    full = SequenceMatcher(None, a, b).ratio()
    bones_a, bones_b = skeleton(a), skeleton(b)
    bones = SequenceMatcher(None, bones_a, bones_b).ratio() if min(len(bones_a), len(bones_b)) >= 2 else 0.0
    return round(max(full, 0.92 * bones), 3)
