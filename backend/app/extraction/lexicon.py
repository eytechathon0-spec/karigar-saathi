from __future__ import annotations

from app.extraction.text import keyword_pattern

HANDMADE = keyword_pattern(
    [
        "haath",
        "hath",
        "हाथ",
        "handmade",
        "hand made",
        "hand-made",
        "haat se",
        "hat se",
        "हैंडमेड",
        "हैंड मेड",
        "handcrafted",
        "hand crafted",
        "by hand",
        "handwork",
        "hand work",
        "karigari",
        "कारीगरी",
    ]
)
MACHINE = keyword_pattern(["machine*", "मशीन*", "automatic", "cnc", "factory made", "factory-made", "power press"])
BOTH = keyword_pattern(["dono", "both", "दोनों", "mixed", "mix", "kuch haath kuch machine"])

GOODS_NOUNS = keyword_pattern(["maal", "saman", "samaan", "goods", "products", "माल", "सामान"])
GOODS = keyword_pattern(
    [
        "banata",
        "banate",
        "banati",
        "banaata",
        "banaate",
        "bechta",
        "bechte",
        "bechti",
        "bech*",
        "maal",
        "saman",
        "samaan",
        "product*",
        "manufactur*",
        "trader",
        "trading",
        "wholesale",
        "retail",
        "goods",
        "sell*",
        "make",
        "makes",
        "making",
        "बनाता",
        "बनाते",
        "बनाती",
        "बेचता",
        "बेचते",
        "बेचती",
        "माल",
        "सामान",
    ]
)
SERVICES = keyword_pattern(
    ["service", "services", "seva", "sewa", "सेवा", "सर्विस", "repair*", "consult*", "design service"]
)
JOB_WORK = keyword_pattern(
    [
        "job work",
        "jobwork",
        "job-work",
        "जॉब वर्क",
        "majdoori",
        "mazdoori",
        "मजदूरी",
        "मज़दूरी",
        "labour charge",
        "labor charge",
        "dusron ka maal",
        "doosron ka maal",
        "dusro ka maal",
        "दूसरों का माल",
    ]
)

ECOMMERCE_PLATFORMS: dict[str, str] = {
    "amazon": "Amazon",
    "अमेज़न": "Amazon",
    "अमेजन": "Amazon",
    "flipkart": "Flipkart",
    "फ्लिपकार्ट": "Flipkart",
    "meesho": "Meesho",
    "मीशो": "Meesho",
    "etsy": "Etsy",
    "myntra": "Myntra",
    "snapdeal": "Snapdeal",
    "jiomart": "JioMart",
    "ajio": "Ajio",
}
PLATFORM = keyword_pattern(ECOMMERCE_PLATFORMS)
ONLINE = keyword_pattern(
    ["online", "ऑनलाइन", "e-commerce", "ecommerce", "e commerce", "website", "marketplace", "ऑनलाइन बिक्री"]
)

INTER_STATE = keyword_pattern(
    [
        "dusre state*",
        "doosre state*",
        "dusre rajya",
        "doosre rajya",
        "dusre rajyon",
        "dusre pradesh",
        "दूसरे राज्य*",
        "अन्य राज्य*",
        "anya rajya",
        "other state*",
        "another state",
        "outside the state",
        "outside state",
        "outside my state",
        "state ke bahar",
        "state se bahar",
        "rajya ke bahar",
        "राज्य के बाहर",
        "राज्य से बाहर",
        "bahar ke state*",
        "poore india",
        "pure india",
        "poore bharat",
        "pure bharat",
        "poore desh",
        "pure desh",
        "पूरे भारत",
        "पूरे देश",
        "all over india",
        "across india",
        "pan india",
        "pan-india",
        "har state",
        "sabhi state*",
        "inter-state",
        "interstate",
        "inter state",
    ]
)
INTRA_ONLY = keyword_pattern(
    [
        "sirf local",
        "bas local",
        "local hi",
        "sirf apne state",
        "sirf apne rajya",
        "apne state mein hi",
        "state ke andar hi",
        "rajya ke andar hi",
        "only local",
        "only locally",
        "only within the state",
        "only within state",
        "within the state",
        "within my state",
        "within state",
        "within the state only",
        "sirf up",
        "sirf up mein",
        "केवल राज्य",
        "सिर्फ राज्य",
        "सिर्फ लोकल",
    ]
)
ONLY = keyword_pattern(["sirf", "bas", "only", "keval", "सिर्फ", "केवल", "hi"])

DESTINATION_CUES = keyword_pattern(
    [
        "bhej*",
        "भेज*",
        "supply*",
        "send*",
        "sent",
        "ship*",
        "deliver*",
        "dispatch*",
        "courier*",
        "parcel*",
        "order*",
        "grahak",
        "ग्राहक",
        "customer*",
        "client*",
        "buyer*",
        "jaata",
        "jata",
        "jaate",
        "jate",
        "जाता",
        "जाते",
    ]
)
LOCATION_CUES = keyword_pattern(
    [
        "rehta",
        "rehte",
        "rahta",
        "rahte",
        "रहता",
        "रहते",
        "based",
        "located",
        "workshop",
        "karkhana",
        "kaarkhana",
        "कारखाना",
        "dukaan",
        "dukan",
        "दुकान",
        "factory",
        "unit",
        "banata",
        "banate",
        "banati",
        "बनाता",
        "बनाते",
        "kaam karta",
        "kaam karte",
        "काम करता",
    ]
)
SELL_CUES = keyword_pattern(["bech*", "बेच*", "sell*", "sale", "bikta", "bikri", "बिक्री"])

STRONG_TURNOVER_CUES = keyword_pattern(
    [
        "turnover",
        "turn over",
        "टर्नओवर",
        "sales",
        "bikri",
        "बिक्री",
        "bikta",
        "salana",
        "saalana",
        "सालाना",
        "yearly",
        "annual*",
        "karobar",
        "कारोबार",
    ]
)
PURCHASE_CUES = keyword_pattern(
    [
        "li thi",
        "li hai",
        "liya",
        "lee",
        "kharid*",
        "खरीद*",
        "bought",
        "purchase*",
        "cost",
        "keemat",
        "kimat",
        "kimmat",
        "daam",
        "loan",
        "karza",
        "kiraya",
        "rent",
    ]
)
TURNOVER_CUES = keyword_pattern(
    [
        "turnover",
        "turn over",
        "टर्नओवर",
        "sales",
        "sale",
        "bikri",
        "बिक्री",
        "bikta",
        "salana",
        "saalana",
        "सालाना",
        "saal",
        "sal",
        "साल",
        "yearly",
        "annual*",
        "per year",
        "a year",
        "varshik",
        "वार्षिक",
        "karobar",
        "कारोबार",
        "business",
        "becha",
        "bechta",
        "bechte",
    ]
)
MONTHLY_CUES = keyword_pattern(
    ["mahina", "mahine", "mahinay", "maheena", "maheene", "महीना", "महीने", "month", "months", "monthly", "per month"]
)
TAX_CUES = keyword_pattern(["tax", "टैक्स", "output tax", "gst"])
B2B_CUES = keyword_pattern(["b2b", "business customers", "dukandaron", "dukaandaar*", "registered buyer*", "vyapari*"])

PAN = keyword_pattern(["pan card", "pan", "पैन", "पैन कार्ड"])
PAN_EXCLUDED = keyword_pattern(["pan masala", "pan shop", "paan"])
AADHAAR = keyword_pattern(["aadhaar*", "aadhar*", "adhaar*", "adhar*", "आधार"])
MOBILE_LINK = keyword_pattern(["link*", "jud*", "जुड़*", "जुड*", "connected", "registered mobile"])
MOBILE = keyword_pattern(["mobile", "phone", "number", "मोबाइल", "फोन", "नंबर"])
POSSESSION = keyword_pattern(
    [
        "hai",
        "he",
        "h",
        "hain",
        "है",
        "हैं",
        "have",
        "has",
        "got",
        "available",
        "mere paas",
        "mere pas",
        "मेरे पास",
        "bana hai",
        "bana hua",
        "le rakha",
        "liya",
        "already",
        "pehle se",
        "पहले से",
    ]
)
QUESTION_CUES = keyword_pattern(
    [
        "chahiye",
        "चाहिए",
        "kya",
        "क्या",
        "kaise",
        "कैसे",
        "how",
        "need",
        "needed",
        "required",
        "zaroori",
        "ज़रूरी",
        "should",
        "karna",
        "karwana",
        "karana",
        "banwana",
        "lena",
        "chahta",
        "chahte",
        "want",
        "apply",
        "करना",
        "लेना",
        "बनवाना",
    ]
)
GST_REGISTRATION = keyword_pattern(
    [
        "gstin",
        "gst number",
        "gst no",
        "gst registration",
        "gst registered",
        "registered under gst",
        "gst le rakha",
        "gst liya",
        "gst hai",
        "जीएसटी नंबर",
        "जीएसटी रजिस्ट्रेशन",
    ]
)

PREMISES = keyword_pattern(
    [
        "dukaan",
        "dukan",
        "दुकान",
        "shop",
        "workshop",
        "karkhana",
        "कारखाना",
        "ghar",
        "घर",
        "makaan",
        "makan",
        "मकान",
        "jagah",
        "जगह",
        "premises",
        "office",
        "godown",
        "गोदाम",
    ]
)
OWNED = keyword_pattern(["apni", "apna", "khud ki", "khud ka", "own", "owned", "अपनी", "अपना", "खुद"])
RENTED = keyword_pattern(["kiraye*", "kiraya", "किराए*", "किराये*", "किराया", "rent*", "lease*"])

YES_STRICT = keyword_pattern(
    [
        "haan",
        "haa",
        "han",
        "hanji",
        "haanji",
        "yes",
        "yeah",
        "yep",
        "bilkul",
        "हाँ",
        "हां",
        "बिल्कुल",
    ]
)
YES = keyword_pattern(
    [
        "haan",
        "haa",
        "ha",
        "han",
        "hanji",
        "haanji",
        "ji",
        "jee",
        "yes",
        "yeah",
        "yep",
        "bilkul",
        "sahi",
        "correct",
        "हाँ",
        "हां",
        "जी",
        "बिल्कुल",
    ]
)
NO = keyword_pattern(
    [
        "nahi",
        "nahin",
        "nai",
        "nhi",
        "no",
        "nope",
        "na",
        "नहीं",
        "नही",
        "ना",
        "never",
    ]
)
UNKNOWN = keyword_pattern(
    [
        "pata nahi",
        "nahi pata",
        "pata nahin",
        "nahin pata",
        "maloom nahi",
        "malum nahi",
        "nahi maloom",
        "don't know",
        "dont know",
        "do not know",
        "not sure",
        "no idea",
        "पता नहीं",
        "नहीं पता",
        "मालूम नहीं",
    ]
)
ZERO = keyword_pattern(["koi nahi", "koi bhi nahi", "none", "zero", "ek bhi nahi", "कोई नहीं"])
ONE = keyword_pattern(["ek", "one", "एक"])
TWO = keyword_pattern(["do", "two", "दो"])

CHOICE_SYNONYMS: dict[str, dict[str, list[str]]] = {
    "supply_category": {
        "job_work": ["job work", "jobwork", "majdoori", "mazdoori", "मजदूरी", "जॉब वर्क"],
        "mixed": ["dono", "both", "mixed", "दोनों"],
        "services": ["service", "services", "seva", "sewa", "सेवा", "सर्विस"],
        "goods": ["goods", "maal", "saman", "samaan", "product", "products", "माल", "सामान"],
    },
    "manufacturing_method": {
        "mixed": ["dono", "both", "mixed", "mix", "दोनों", "kuch"],
        "handmade": ["haath", "hath", "hand", "handmade", "हाथ"],
        "machine": ["machine", "मशीन"],
    },
    "premises_status": {
        "rented": ["kiraye", "kiraya", "rent", "rented", "किराए", "किराये"],
        "owned": ["apna", "apni", "own", "owned", "khud", "अपना", "अपनी"],
        "shared": ["shared", "share", "saajha", "साझा"],
        "consent": ["consent", "ijazat", "permission", "family", "parivar", "papa", "परिवार"],
    },
}

GENERAL_PRODUCTS: dict[str, str] = {
    "पीतल": "peetal brass artware",
    "पितल": "pital brass artware",
    "brass": "brass items",
    "lakdi": "wooden items",
    "lakdi ka": "wooden items",
    "wooden": "wooden items",
    "wood": "wooden items",
    "लकड़ी": "wooden items",
    "glass": "glass items",
    "kaanch": "glass items",
    "kanch": "glass items",
    "कांच": "glass items",
    "kapda": "textiles",
    "kapde": "textiles",
    "कपड़ा": "textiles",
    "textile": "textiles",
    "furniture": "furniture",
    "jewellery": "jewellery",
    "jewelry": "jewellery",
    "zevar": "jewellery",
    "carpet": "carpets",
    "kaleen": "carpets",
    "durrie": "carpets",
    "pottery": "pottery",
    "mitti ke bartan": "pottery",
    "copper": "copper items",
    "tamba": "copper items",
    "तांबा": "copper items",
    "iron": "iron items",
    "lohe": "iron items",
    "aluminium": "aluminium items",
    "aluminum": "aluminium items",
    "candle": "candles",
    "mombatti": "candles",
}
GENERAL_PRODUCT = keyword_pattern(GENERAL_PRODUCTS)
