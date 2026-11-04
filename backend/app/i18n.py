"""Alert wording in the farmer's language. Colour + short text + (browser-spoken) voice note."""

LANGUAGES = {"en": "English", "hi": "हिन्दी", "kn": "ಕನ್ನಡ", "mr": "मराठी"}
VOICE_LOCALE = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN", "mr": "mr-IN"}

SPECIES = {
    "bear": {"en": "Bear", "hi": "भालू", "kn": "ಕರಡಿ", "mr": "अस्वल"},
    "big_cat": {"en": "Tiger/Leopard", "hi": "बाघ/तेंदुआ", "kn": "ಹುಲಿ/ಚಿರತೆ", "mr": "वाघ/बिबट्या"},
    "bird": {"en": "Bird", "hi": "पक्षी", "kn": "ಹಕ್ಕಿ", "mr": "पक्षी"},
    "bison": {"en": "Bison", "hi": "जंगली भैंसा (गौर)", "kn": "ಕಾಡೆಮ್ಮೆ", "mr": "गवा"},
    "boar_pig": {"en": "Wild boar", "hi": "जंगली सूअर", "kn": "ಕಾಡು ಹಂದಿ", "mr": "रानडुक्कर"},
    "deer": {"en": "Deer", "hi": "हिरण", "kn": "ಜಿಂಕೆ", "mr": "हरीण"},
    "dog": {"en": "Dog", "hi": "कुत्ता", "kn": "ನಾಯಿ", "mr": "कुत्रा"},
    "elephant": {"en": "Elephant", "hi": "हाथी", "kn": "ಆನೆ", "mr": "हत्ती"},
    "fox_wolf": {"en": "Fox/Wolf", "hi": "लोमड़ी/भेड़िया", "kn": "ನರಿ/ತೋಳ", "mr": "कोल्हा/लांडगा"},
    "hare": {"en": "Hare", "hi": "खरगोश", "kn": "ಮೊಲ", "mr": "ससा"},
    "house_cat": {"en": "Cat", "hi": "बिल्ली", "kn": "ಬೆಕ್ಕು", "mr": "मांजर"},
    "livestock": {"en": "Cow/livestock", "hi": "गाय/पशु", "kn": "ಹಸು/ಜಾನುವಾರು", "mr": "गाय/गुरे"},
    "nothing": {"en": "Nothing", "hi": "कुछ नहीं", "kn": "ಏನೂ ಇಲ್ಲ", "mr": "काही नाही"},
    "person": {"en": "Person", "hi": "व्यक्ति", "kn": "ವ್ಯಕ್ತಿ", "mr": "व्यक्ती"},
    "porcupine": {"en": "Porcupine", "hi": "साही", "kn": "ಮುಳ್ಳುಹಂದಿ", "mr": "साळिंदर"},
    "rodent": {"en": "Rodent/Squirrel", "hi": "चूहा/गिलहरी", "kn": "ಇಲಿ/ಅಳಿಲು", "mr": "उंदीर/खार"},
    "snake": {"en": "Snake", "hi": "साँप", "kn": "ಹಾವು", "mr": "साप"},
}

TEMPLATES = {
    "RED": {
        "en": "DANGER: {sp} nearby. Stay indoors or move away safely. Do not go out.",
        "hi": "खतरा: पास में {sp}। घर के अंदर रहें, बाहर न जाएँ।",
        "kn": "ಅಪಾಯ: ಹತ್ತಿರದಲ್ಲಿ {sp}. ಮನೆಯೊಳಗೆ ಇರಿ, ಹೊರಗೆ ಹೋಗಬೇಡಿ.",
        "mr": "धोका: जवळ {sp}. घरातच रहा, बाहेर जाऊ नका.",
    },
    "ORANGE": {
        "en": "{sp} near the farm. Move animals into the shed.",
        "hi": "खेत के पास {sp}। पशुओं को बाड़े में बंद करें।",
        "kn": "ಹೊಲದ ಹತ್ತಿರ {sp}. ಜಾನುವಾರುಗಳನ್ನು ಕೊಟ್ಟಿಗೆಯೊಳಗೆ ಕಟ್ಟಿ.",
        "mr": "शेताजवळ {sp}. जनावरांना गोठ्यात बांधा.",
    },
    "YELLOW": {
        "en": "{sp} in the field. Deterrent light switched on.",
        "hi": "खेत में {sp}। बचाव की रोशनी चालू की गई।",
        "kn": "ಹೊಲದಲ್ಲಿ {sp}. ತಡೆ ದೀಪ ಆನ್ ಮಾಡಲಾಗಿದೆ.",
        "mr": "शेतात {sp}. प्रतिबंधक दिवा सुरू केला.",
    },
    "CIRCLE": {
        "en": "Village alert from {farm}: {sp} seen. Stay careful.",
        "hi": "गाँव की चेतावनी ({farm}): {sp} देखा गया। सावधान रहें।",
        "kn": "ಊರಿನ ಎಚ್ಚರಿಕೆ ({farm}): {sp} ಕಂಡುಬಂದಿದೆ. ಜಾಗರೂಕರಾಗಿರಿ.",
        "mr": "गावाचा इशारा ({farm}): {sp} दिसला. सावध रहा.",
    },
}

RESPONSE_EN = {
    "RED": "Loud alarm + voice call; stay indoors; whole Village Circle alerted",
    "ORANGE": "Secure animals in the shed; deterrent on; warn neighbours",
    "YELLOW": "Low urgency; deterrent light/sound; logged for hotspot map",
    "GREEN": "No message; keep monitoring",
}


def species_name(cls: str, lang: str) -> str:
    return SPECIES[cls].get(lang, SPECIES[cls]["en"])


def alert_text(colour: str, cls: str, lang: str, farm: str = "") -> str:
    key = "CIRCLE" if colour == "CIRCLE" else colour
    t = TEMPLATES[key].get(lang, TEMPLATES[key]["en"])
    return t.format(sp=species_name(cls, lang), farm=farm)
