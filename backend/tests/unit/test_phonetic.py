from __future__ import annotations

import pytest

from app.extraction.phonetic import sound_key, sound_similarity, transliterate


@pytest.mark.parametrize(
    ("text", "latin"),
    [("असम", "asam"), ("आसाम", "aasaam"), ("बिहार", "bihaar"), ("আসাম", "aasaam"), ("ગુજરાત", "gujaraat")],
)
def test_indic_scripts_are_transliterated(text: str, latin: str) -> None:
    assert transliterate(text) == latin


def test_sound_keys_ignore_spelling_variation() -> None:
    assert sound_key("Aassam") == sound_key("आसाम") == sound_key("Asam")
    assert sound_key("Hariyana") == sound_key("Haryana")


@pytest.mark.parametrize(
    ("heard", "state"),
    [("वेस्ट बंगाल", "West Bengal"), ("Chattisgad", "Chhattisgarh"), ("Telengana", "Telangana"), ("Bahar", "Bihar")],
)
def test_close_sounds_score_high(heard: str, state: str) -> None:
    assert sound_similarity(heard, state) >= 0.82


@pytest.mark.parametrize(("heard", "state"), [("hello", "Kerala"), ("nahi", "Nagaland"), ("main", "Manipur")])
def test_different_words_score_low(heard: str, state: str) -> None:
    assert sound_similarity(heard, state) < 0.65
