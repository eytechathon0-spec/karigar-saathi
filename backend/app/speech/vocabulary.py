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


_STATES_ROMAN = (
    "Uttar Pradesh. Rajasthan. Delhi. Assam. West Bengal. Bihar. Maharashtra. Gujarat. Punjab. Haryana. "
    "Madhya Pradesh. Uttarakhand. Odisha. Jharkhand. Tamil Nadu. Karnataka. Kerala. Telangana. Andhra Pradesh."
)
_STATES_DEVANAGARI = (
    "उत्तर प्रदेश। राजस्थान। दिल्ली। असम। पश्चिम बंगाल। बिहार। महाराष्ट्र। गुजरात। पंजाब। हरियाणा। "
    "मध्य प्रदेश। उत्तराखंड। ओडिशा। झारखंड। तमिलनाडु। कर्नाटक। केरल। तेलंगाना। आंध्र प्रदेश।"
)
_MONEY_ROMAN = "15 lakh. 25 lakh. 40 lakh. 1 crore. 1.5 crore. 8 lakh rupaye. Saal ka turnover 18 lakh hai."
_MONEY_DEVANAGARI = "15 लाख। 25 लाख। 40 लाख। 1 करोड़। डेढ़ करोड़। 8 लाख रुपये। सालाना टर्नओवर 18 लाख है।"
_YES_NO_ROMAN = "Haan. Nahi. Haan, hai. Nahi, nahi hai. Yes. No."
_YES_NO_DEVANAGARI = "हाँ। नहीं। हाँ, है। नहीं, नहीं है।"

_PLACE_FACTS = frozenset({"state", "inter_state_destinations", "district"})
_MONEY_FACTS = frozenset({"annual_turnover", "b2b_monthly_output_tax"})
_YES_NO_FACTS = frozenset(
    {
        "inter_state_sales",
        "intra_state_sales",
        "ecommerce_sales",
        "pan_available",
        "aadhaar_available",
        "aadhaar_mobile_linked",
    }
)


def whisper_language(ui_language: str) -> str | None:
    return WHISPER_LANGUAGES.get(ui_language)


def domain_prompt(ui_language: str, expected: str | None = None) -> str:
    devanagari = ui_language in ("hi", "mr")
    roman = ui_language in ("en", "hi-Latn")
    if expected in _PLACE_FACTS:
        return _STATES_DEVANAGARI if devanagari else _STATES_ROMAN
    if expected in _MONEY_FACTS:
        return _MONEY_DEVANAGARI if devanagari else _MONEY_ROMAN
    if expected in _YES_NO_FACTS and (devanagari or roman):
        return _YES_NO_DEVANAGARI if devanagari else _YES_NO_ROMAN
    if roman:
        return _ROMAN_PROMPT
    if devanagari:
        return _DEVANAGARI_PROMPT
    return _GENERAL_PROMPT


def is_hallucination(text: str) -> bool:
    return " ".join(text.casefold().split()) in HALLUCINATIONS


_FIELD_PROMPTS = {
    "pan": "PAN: A B C P K 1 2 3 4 F. ABCPK1234F.",
    "ifsc": "IFSC: S B I N 0 0 0 1 2 3 4. SBIN0001234.",
    "email": "ramesh.kumar@gmail.com, sunita123@yahoo.in, at the rate, dot com.",
    "mobile": "9 8 7 6 5 4 3 2 1 0. 98765 43210.",
    "pin": "2 4 4 0 0 1. 244001.",
    "aadhaar_last4": "4 3 2 1.",
    "account_last4": "5 6 7 8.",
    "landline": "0591 2412345.",
    "hsn": "7418, 741810, 9403.",
    "hsn_list": "7418, 9403, 6913.",
    "sac": "9988, 998898.",
    "date": "15 August 2019, 01/04/2024.",
    "birth_date": "12 March 1985, 05/11/1990.",
    "name": "Ramesh Kumar Agarwal, Mohammad Arif, Sunita Devi.",
    "text": "House No. 12, Civil Lines, Moradabad, Peetal Nagri, Gali No. 3.",
}


def field_prompt(kind: str) -> str | None:
    return _FIELD_PROMPTS.get(kind)
