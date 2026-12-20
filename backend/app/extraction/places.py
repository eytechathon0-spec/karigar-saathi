from __future__ import annotations

import re
from dataclasses import dataclass

from app.engine.rulebook import Rulebook
from app.extraction.phonetic import sound_key, sound_similarity
from app.extraction.text import WORD_CHARS

HINDI_STATE_NAMES: dict[str, str] = {
    "उत्तर प्रदेश": "Uttar Pradesh",
    "यूपी": "Uttar Pradesh",
    "राजस्थान": "Rajasthan",
    "दिल्ली": "Delhi",
    "महाराष्ट्र": "Maharashtra",
    "गुजरात": "Gujarat",
    "बिहार": "Bihar",
    "पंजाब": "Punjab",
    "हरियाणा": "Haryana",
    "उत्तराखंड": "Uttarakhand",
    "मध्य प्रदेश": "Madhya Pradesh",
    "पश्चिम बंगाल": "West Bengal",
    "तमिलनाडु": "Tamil Nadu",
    "कर्नाटक": "Karnataka",
    "केरल": "Kerala",
    "तेलंगाना": "Telangana",
    "आंध्र प्रदेश": "Andhra Pradesh",
    "ओडिशा": "Odisha",
    "असम": "Assam",
    "झारखंड": "Jharkhand",
    "छत्तीसगढ़": "Chhattisgarh",
    "हिमाचल प्रदेश": "Himachal Pradesh",
    "गोवा": "Goa",
    "जम्मू और कश्मीर": "Jammu and Kashmir",
}

CITIES: dict[str, str] = {
    "moradabad": "Uttar Pradesh",
    "muradabad": "Uttar Pradesh",
    "moradabaad": "Uttar Pradesh",
    "मुरादाबाद": "Uttar Pradesh",
    "मोरादाबाद": "Uttar Pradesh",
    "sambhal": "Uttar Pradesh",
    "rampur": "Uttar Pradesh",
    "amroha": "Uttar Pradesh",
    "bareilly": "Uttar Pradesh",
    "lucknow": "Uttar Pradesh",
    "लखनऊ": "Uttar Pradesh",
    "kanpur": "Uttar Pradesh",
    "agra": "Uttar Pradesh",
    "आगरा": "Uttar Pradesh",
    "aligarh": "Uttar Pradesh",
    "meerut": "Uttar Pradesh",
    "noida": "Uttar Pradesh",
    "ghaziabad": "Uttar Pradesh",
    "varanasi": "Uttar Pradesh",
    "banaras": "Uttar Pradesh",
    "वाराणसी": "Uttar Pradesh",
    "prayagraj": "Uttar Pradesh",
    "allahabad": "Uttar Pradesh",
    "firozabad": "Uttar Pradesh",
    "saharanpur": "Uttar Pradesh",
    "jaipur": "Rajasthan",
    "जयपुर": "Rajasthan",
    "jodhpur": "Rajasthan",
    "udaipur": "Rajasthan",
    "mumbai": "Maharashtra",
    "bombay": "Maharashtra",
    "मुंबई": "Maharashtra",
    "pune": "Maharashtra",
    "nagpur": "Maharashtra",
    "kolkata": "West Bengal",
    "calcutta": "West Bengal",
    "कोलकाता": "West Bengal",
    "chennai": "Tamil Nadu",
    "madras": "Tamil Nadu",
    "bengaluru": "Karnataka",
    "bangalore": "Karnataka",
    "mysuru": "Karnataka",
    "hyderabad": "Telangana",
    "हैदराबाद": "Telangana",
    "ahmedabad": "Gujarat",
    "अहमदाबाद": "Gujarat",
    "surat": "Gujarat",
    "vadodara": "Gujarat",
    "gurgaon": "Haryana",
    "gurugram": "Haryana",
    "faridabad": "Haryana",
    "panipat": "Haryana",
    "ludhiana": "Punjab",
    "amritsar": "Punjab",
    "jalandhar": "Punjab",
    "dehradun": "Uttarakhand",
    "haridwar": "Uttarakhand",
    "rishikesh": "Uttarakhand",
    "patna": "Bihar",
    "पटना": "Bihar",
    "bhopal": "Madhya Pradesh",
    "indore": "Madhya Pradesh",
    "gwalior": "Madhya Pradesh",
    "kochi": "Kerala",
    "cochin": "Kerala",
    "thiruvananthapuram": "Kerala",
    "guwahati": "Assam",
    "bhubaneswar": "Odisha",
    "ranchi": "Jharkhand",
    "raipur": "Chhattisgarh",
    "shimla": "Himachal Pradesh",
    "srinagar": "Jammu and Kashmir",
    "panaji": "Goa",
    "visakhapatnam": "Andhra Pradesh",
    "vijayawada": "Andhra Pradesh",
    "gangtok": "Sikkim",
    "agartala": "Tripura",
    "imphal": "Manipur",
    "shillong": "Meghalaya",
}

CITY_NAMES_EN: dict[str, str] = {
    "muradabad": "Moradabad",
    "moradabaad": "Moradabad",
    "मुरादाबाद": "Moradabad",
    "मोरादाबाद": "Moradabad",
    "लखनऊ": "Lucknow",
    "आगरा": "Agra",
    "वाराणसी": "Varanasi",
    "जयपुर": "Jaipur",
    "मुंबई": "Mumbai",
    "कोलकाता": "Kolkata",
    "हैदराबाद": "Hyderabad",
    "अहमदाबाद": "Ahmedabad",
    "पटना": "Patna",
}

_LOCATIVE_AFTER = (
    "mein",
    "me",
    "mai",
    "se",
    "ke",
    "ka",
    "ki",
    "state",
    "में",
    "से",
    "के",
    "का",
    "की",
)


@dataclass(frozen=True)
class PlaceMention:
    state: str
    district: str | None
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class _Entry:
    phrase: str
    state: str
    district: str | None
    short: bool


SPOKEN_VARIANTS: dict[str, str] = {
    "asom": "Assam",
    "asam": "Assam",
    "aasam": "Assam",
    "assaam": "Assam",
    "আসাম": "Assam",
    "অসম": "Assam",
    "bengal": "West Bengal",
    "west bangal": "West Bengal",
    "vest bengal": "West Bengal",
    "paschim banga": "West Bengal",
    "paschim bangal": "West Bengal",
    "pashchim bangal": "West Bengal",
    "paschimbanga": "West Bengal",
    "পশ্চিমবঙ্গ": "West Bengal",
    "পশ্চিম বঙ্গ": "West Bengal",
    "bengol": "West Bengal",
    "odisa": "Odisha",
    "orisa": "Odisha",
    "rajastan": "Rajasthan",
    "maharastra": "Maharashtra",
    "tamilnadu": "Tamil Nadu",
    "karnatak": "Karnataka",
    "telengana": "Telangana",
    "jharkand": "Jharkhand",
    "chattisgarh": "Chhattisgarh",
    "chhatisgarh": "Chhattisgarh",
    "uttarpradesh": "Uttar Pradesh",
    "madhyapradesh": "Madhya Pradesh",
    "himachal": "Himachal Pradesh",
    "arunachal": "Arunachal Pradesh",
    "andhra": "Andhra Pradesh",
    "kashmir": "Jammu and Kashmir",
    "jammu": "Jammu and Kashmir",
    "dilli": "Delhi",
    "udisa": "Odisha",
    "odissa": "Odisha",
    "pondichery": "Puducherry",
    "puduchery": "Puducherry",
    "बंगाल": "West Bengal",
    "वेस्ट बंगाल": "West Bengal",
    "आसाम": "Assam",
    "उड़ीसा": "Odisha",
    "झारखण्ड": "Jharkhand",
    "उत्तराखण्ड": "Uttarakhand",
    "तमिल नाडु": "Tamil Nadu",
    "अरुणाचल प्रदेश": "Arunachal Pradesh",
    "मणिपुर": "Manipur",
    "मेघालय": "Meghalaya",
    "मिज़ोरम": "Mizoram",
    "मिजोरम": "Mizoram",
    "नागालैंड": "Nagaland",
    "सिक्किम": "Sikkim",
    "त्रिपुरा": "Tripura",
    "लद्दाख": "Ladakh",
    "चंडीगढ़": "Chandigarh",
    "पुडुचेरी": "Puducherry",
    "लक्षद्वीप": "Lakshadweep",
}
FUZZY_MAX_WORDS = 6


class Gazetteer:
    def __init__(self, rulebook: Rulebook) -> None:
        entries: dict[str, _Entry] = {}
        for state in rulebook.states.canonical:
            entries[state.casefold()] = _Entry(state.casefold(), state, None, False)
        for alias, state in rulebook.states.aliases.items():
            phrase = alias.casefold()
            short = len(phrase.replace(".", "").replace(" ", "")) <= 3
            entries.setdefault(phrase, _Entry(phrase, state, None, short))
        for phrase, state in HINDI_STATE_NAMES.items():
            entries.setdefault(phrase, _Entry(phrase, state, None, False))
        for phrase, state in SPOKEN_VARIANTS.items():
            entries.setdefault(phrase, _Entry(phrase, state, None, False))
        for phrase, state in CITIES.items():
            district = CITY_NAMES_EN.get(phrase) or (phrase.title() if phrase.isascii() else None)
            entries.setdefault(phrase, _Entry(phrase, state, district, False))
        self._entries = entries
        self._known_states = set(rulebook.states.canonical)
        self._spoken_names = [
            (phrase, entry.state)
            for phrase, entry in entries.items()
            if entry.district is None and not entry.short and entry.state in self._known_states
        ]
        alternatives = "|".join(
            re.escape(phrase).replace(r"\ ", r"\s+") for phrase in sorted(entries, key=len, reverse=True)
        )
        self._pattern = re.compile(rf"(?<![{WORD_CHARS}])(?:{alternatives})(?![{WORD_CHARS}])")

    def find(self, text: str, original: str) -> list[PlaceMention]:
        mentions = []
        for match in self._pattern.finditer(text):
            phrase = " ".join(match.group(0).split())
            entry = self._entries.get(phrase)
            if entry is None or entry.state not in self._known_states:
                continue
            if entry.short and not self._short_alias_confirmed(text, match.end(), phrase, original):
                continue
            mentions.append(PlaceMention(entry.state, entry.district, match.start(), match.end(), match.group(0)))
        return mentions

    def rank_states(self, text: str) -> list[tuple[str, float]]:
        words = re.findall(rf"[{WORD_CHARS}\u0980-\u0D7F]+", text.casefold())
        if not words or len(words) > FUZZY_MAX_WORDS:
            return []
        phrases = {" ".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(len(words), i + 3) + 1)}
        best: dict[str, float] = {}
        for phrase in phrases:
            if len(sound_key(phrase)) < 3:
                continue
            for key, entry in self._spoken_names:
                score = sound_similarity(phrase, key)
                if score > best.get(entry, 0.0):
                    best[entry] = score
        return sorted(best.items(), key=lambda item: item[1], reverse=True)

    @staticmethod
    def _short_alias_confirmed(text: str, end: int, phrase: str, original: str) -> bool:
        upper = re.escape(phrase.upper()).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![A-Za-z]){upper}(?![A-Za-z])", original):
            return True
        following = text[end:].split()
        return bool(following) and following[0] in _LOCATIVE_AFTER
