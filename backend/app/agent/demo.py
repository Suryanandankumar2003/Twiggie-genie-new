"""Deterministic copy and intent helpers for the zero-cost demo agent."""

# User-facing multilingual templates are intentionally kept as complete lines.
# ruff: noqa: E501

import re
from typing import Any

from app.agent.text import Language, normalize, numbers

UNSUPPORTED = "unsupported"

_COPY: dict[str, dict[Language, str]] = {
    "unsupported": {
        "en": "This request is outside the demo's supported scenarios. Try one of the suggested requests, or register to experience the live AI assistant.",
        "hinglish": "Yeh request demo ke supported scenarios ke bahar hai. Suggested request try kijiye, ya live AI assistant ke liye register kijiye.",
        "hi": "यह अनुरोध डेमो के समर्थित उदाहरणों में नहीं है। सुझाया हुआ अनुरोध आज़माएँ या लाइव AI असिस्टेंट के लिए रजिस्टर करें।",
    },
    "intro": {
        "en": "You are exploring a simulated Genie experience using predefined responses. Register to experience our live AI assistant.",
        "hinglish": "Aap predefined responses wali simulated Genie experience dekh rahe hain. Live AI assistant ke liye register kijiye.",
        "hi": "आप predefined responses वाले simulated Genie अनुभव को देख रहे हैं। लाइव AI assistant के लिए रजिस्टर करें।",
    },
    "no_results": {
        "en": "I could not find a matching dish in the current menu while keeping your diet, allergen and budget rules.",
        "hinglish": "Aapke diet, allergen aur budget rules ke saath current menu mein matching dish nahi mili.",
        "hi": "आपके diet, allergen और budget नियमों के साथ मौजूदा मेन्यू में कोई मिलती हुई डिश नहीं मिली।",
    },
    "cart_empty": {
        "en": "Your cart is empty. Try a food search, then say “add the first one.”",
        "hinglish": "Aapka cart khaali hai. Food search kijiye, phir “add the first one” boliye.",
        "hi": "आपका कार्ट खाली है। पहले खाना खोजें, फिर “पहली वाली जोड़ो” कहें।",
    },
    "added": {
        "en": "Added {name} to your cart. You can say “make it two” or ask to see the cart.",
        "hinglish": "{name} cart mein add kar diya. “Make it two” ya cart dikhane ko bol sakte hain.",
        "hi": "{name} कार्ट में जोड़ दी गई है। “दो कर दो” या कार्ट दिखाने को कहें।",
    },
    "cart": {
        "en": "Here is your current cart.",
        "hinglish": "Yeh aapka current cart hai.",
        "hi": "यह आपका मौजूदा कार्ट है।",
    },
    "preview": {
        "en": "I prepared the real order preview from your cart. Please review it and confirm only if everything is correct.",
        "hinglish": "Maine aapke cart ka real order preview taiyaar kiya hai. Sab sahi ho tabhi confirm kijiye.",
        "hi": "मैंने आपके कार्ट का वास्तविक ऑर्डर प्रीव्यू तैयार किया है। सब सही होने पर ही पुष्टि करें।",
    },
    "ambiguous": {
        "en": "What would you like to do? Try searching for food, adding the first result, showing the cart, or previewing the order.",
        "hinglish": "Aap kya karna chahte hain? Food search, first result add, cart dikhana, ya order preview try kijiye.",
        "hi": "आप क्या करना चाहते हैं? खाना खोजें, पहला परिणाम जोड़ें, कार्ट दिखाएँ या ऑर्डर प्रीव्यू आज़माएँ।",
    },
    "results": {
        "en": "Here are real matching options from the current menu:\n{lines}",
        "hinglish": "Current menu se real matching options yeh hain:\n{lines}",
        "hi": "मौजूदा मेन्यू से वास्तविक मिलते-जुलते विकल्प ये हैं:\n{lines}",
    },
    "operation": {
        "en": "Done: {detail}",
        "hinglish": "Ho gaya: {detail}",
        "hi": "हो गया: {detail}",
    },
}


def say(key: str, language: Language, **values: Any) -> str:
    return _COPY[key][language].format(**values)


def clean_query(message: str) -> str | None:
    """Extract a short catalog query from a natural demo request."""
    value = normalize(message)
    value = re.sub(
        r"\b(find|search|show|recommend|suggest|give|want|need|order|food|dish|meal|menu|"
        r"please|something|spicy|vegetarian|veg|jain|non vegetarian|nonveg|under|below|"
        r"within|minutes?|no|without|peanuts?|shellfish|less spicy|arriving|arrive)\b",
        " ",
        value,
    )
    value = re.sub(r"\b\d+(?:\.\d+)?\b", " ", value)
    value = " ".join(value.split())
    return value or None


def budget(message: str) -> float | None:
    values = numbers(message)
    return (
        max(values)
        if values and any(word in normalize(message) for word in ("under", "below", "budget", "₹"))
        else None
    )


def eta(message: str) -> int | None:
    values = numbers(message)
    return (
        int(max(values))
        if values
        and any(word in normalize(message) for word in ("within", "arrive", "time", "minute"))
        else None
    )
