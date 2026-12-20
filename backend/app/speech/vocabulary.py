from __future__ import annotations

WHISPER_LANGUAGES: dict[str, str | None] = {
    "en": "en",
    "hi": "hi",
    "hi-Latn": None,
    "ur": "ur",
    "bn": "bn",
    "mr": "mr",
    "gu": "gu",
    "ta": "ta",
    "te": "te",
}

_ROMAN_PROMPT = (
    "Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur aur Delhi bhi bhejta hoon. "
    "Saal ka turnover 15 lakh hai. Amazon, Flipkart, Meesho pe nahi bechta. "
    "PAN card hai, Aadhaar hai. HSN code 741980. GST registration, e-way bill."
)
_DEVANAGARI_PROMPT = (
    "मैं मुरादाबाद में पीतल का सामान हाथ से बनाता हूँ। जयपुर और दिल्ली भी भेजता हूँ। "
    "सालाना टर्नओवर 15 लाख है। Amazon, Flipkart, Meesho पर नहीं बेचता। "
    "PAN कार्ड है, आधार है। HSN कोड 741980। GST रजिस्ट्रेशन, ई-वे बिल।"
)
_GENERAL_PROMPT = (
    "Moradabad, brass artware, peetal, handicraft, handmade, machine, turnover, lakh, crore, "
    "Jaipur, Delhi, Amazon, Flipkart, Meesho, PAN, Aadhaar, HSN 741980, GST registration, e-way bill."
)

HALLUCINATIONS = frozenset(
    {
        "thank you",
        "thank you.",
        "thanks for watching",
        "thanks for watching!",
        "thank you for watching",
        "thank you for watching.",
        "please subscribe",
        "subscribe to my channel",
        "you",
        "धन्यवाद",
        "धन्यवाद।",
        "शुक्रिया",
        "शुक्रिया।",
        "सब्सक्राइब करें",
    }
)


def whisper_language(ui_language: str) -> str | None:
    return WHISPER_LANGUAGES.get(ui_language)


def domain_prompt(ui_language: str) -> str:
    if ui_language in ("en", "hi-Latn"):
        return _ROMAN_PROMPT
    if ui_language in ("hi", "mr"):
        return _DEVANAGARI_PROMPT
    return _GENERAL_PROMPT


def is_hallucination(text: str) -> bool:
    return " ".join(text.casefold().split()) in HALLUCINATIONS
