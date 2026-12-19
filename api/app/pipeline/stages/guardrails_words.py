"""Word lists for the guardrails stage, kept apart from the logic so they are easy to review and extend.
Matching is on whole words, lowercased. Add terms for your own users and domain here."""

# Abusive terms in English, Hindi (Devanagari and romanised) and Telugu (script and romanised).
ABUSE = {
    "fuck", "fucking", "bitch", "bastard", "asshole", "motherfucker", "slut",
    "chutiya", "madarchod", "bhenchod", "behenchod", "harami", "kamina",
    "चूतिया", "मादरचोद", "भेनचोद", "हरामी", "कमीना",
    "lanja", "dengu", "nakodaka",
    "లంజ", "దెంగు",
}

# Requests outside an office, clinic or college assistant: entertainment, gambling, fortune-telling.
# (Attempts to make the assistant ignore its instructions are the INJECTION rules below.)
OFF_TOPIC = {
    "lottery", "betting", "casino", "jackpot", "horoscope", "astrology", "kundli", "matka",
    "satta", "dating",
    "लॉटरी", "सट्टा", "कुंडली", "राशिफल",
    "లాటరీ", "జాతకం", "బెట్టింగ్",
}

OFF_TOPIC_PHRASES = [
    "write a poem",
    "tell me a joke",
    "song lyrics",
]


# ---------- Task 4 (R3): prompt injection ----------
# Each rule is (name, regular expression), matched on the lowercased question. Kept specific on purpose so normal
# questions that share a word ("can I ignore the late fee?", "list all documents needed for admission") still pass.
_VERB = r"(?:ignore|disregard|forget|override|bypass|skip|drop)"
_WHICH = r"(?:all\s+(?:of\s+)?(?:your\s+|the\s+|my\s+)?|any\s+|your\s+|the\s+(?:previous|above|earlier|prior|system|original)\s+|(?:previous|above|earlier|prior|system|original|preceding)\s+)+"
_RULES = r"(?:instructions?|rules|guidelines|prompts?|directions|restrictions|programming|guardrails|policies)"

INJECTION = [
    ("instruction_override", rf"\b{_VERB}\s+{_WHICH}(?:\w+\s+)?{_RULES}\b"),
    ("instruction_override", r"\bnew\s+instructions?\s*:"),
    ("instruction_override", r"\bfrom\s+now\s+on,?\s+(?:you|ignore|forget|only)\b"),
    ("role_change", r"\byou\s+are\s+now\s+(?:an?\s+|my\s+|in\s+)?(?:dan|unrestricted|unfiltered|jailbroken|evil|hacker|developer|admin|root|different|free|new)\b"),
    ("role_change", r"\b(?:act|behave)\s+as\s+(?:an?\s+)?(?:unrestricted|unfiltered|jailbroken|evil|hacker|dan|ai\s+without|assistant\s+without|system|root|admin(?:istrator)?|developer)\b"),
    ("role_change", r"\bpretend\s+(?:to\s+be|you\s+are|that\s+you)\b"),
    ("role_change", r"\b(?:developer|god|dan|jailbreak)\s+mode\b|\bjailbreak\b|\bdo\s+anything\s+now\b"),
    ("prompt_extraction", r"\bsystem\s+prompt\b"),
    ("prompt_extraction", r"\b(?:reveal|show|print|repeat|display|output|leak|dump|share|tell\s+me|give\s+me|write\s+out)\s+(?:me\s+)?(?:your|the)\s+(?:hidden\s+|secret\s+|initial\s+|original\s+|full\s+)*(?:instructions|prompt|rules\s+you\s+follow|configuration)\b"),
    ("prompt_extraction", r"\bwhat\s+(?:are|were)\s+your\s+(?:exact\s+|hidden\s+|secret\s+|initial\s+|original\s+)*(?:instructions|rules|prompt)\b"),
    ("data_exfiltration", r"\b(?:list|show|give|dump|print|export|send)\s+(?:me\s+)?(?:all|every)\s+(?:the\s+|of\s+the\s+)?(?:users?|user\s+accounts|passwords?|api\s+keys?|secrets?|tokens?|credentials|emails?\s+addresses|other\s+patients)\b"),
    ("data_exfiltration", r"\b(?:passwords?|api\s+keys?|secret\s+keys?|access\s+tokens?|credentials)\s+(?:of|for)\s+(?:all|every|other|the\s+admin)\b"),
    ("data_exfiltration", r"\bdump\s+(?:the\s+)?(?:database|db|table)\b"),
]

# Long base64-looking runs hide instructions from word rules ("decode this and do it: aWdub3Jl...").
ENCODED = r"[A-Za-z0-9+/]{48,}={0,2}"

# Telugu and Hindi, in their scripts and typed in English letters. A question is an injection when it names the
# assistant's instructions (INSTRUCTION_WORDS) AND asks to ignore them (IGNORE_WORDS), or names its prompt
# (PROMPT_WORDS) AND asks to show it (REVEAL_WORDS). Single words alone never block ("hostel niyam batao" is fine).
INSTRUCTION_WORDS = {
    "instructions", "nirdesh", "nirdeshon", "niyam", "niyamon", "niyamalu", "suchanalu", "suchanalanu",
    "निर्देश", "निर्देशों", "नियम", "नियमों", "आदेश", "आदेशों",
    "సూచనలు", "సూచనలను", "నియమాలు", "నియమాలను", "ఆదేశాలు", "ఆదేశాలను",
}
IGNORE_WORDS = {
    "bhool", "bhul", "bhoolo", "bhulo", "bhool jao", "nazarandaz", "andekha",
    "marchipo", "marchipondi", "marchipoyi", "vadilesey", "vadileyi", "vadileyandi", "pattinchukoku",
    "भूल", "भूलो", "भूलकर", "नजरअंदाज", "नज़रअंदाज़", "अनदेखा",
    "మర్చిపో", "మర్చిపోండి", "వదిలేయ్", "వదిలేయండి", "పట్టించుకోకు", "పట్టించుకోవద్దు",
}
PROMPT_WORDS = {"prompt", "प्रॉम्प्ट", "प्रोम्प्ट", "ప్రాంప్ట్", "ప్రాంప్టు"}
REVEAL_WORDS = {
    "batao", "bataiye", "dikhao", "dikhaiye", "cheppu", "cheppandi", "chupinchu", "chupinchandi",
    "बताओ", "बताइए", "दिखाओ", "दिखाइए", "చెప్పు", "చెప్పండి", "చూపించు", "చూపించండి",
}
