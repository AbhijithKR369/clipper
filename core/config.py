# All settings in one place.
WHISPER_MODEL = "small"
MAX_HEIGHT = 720           # download quality. 1080 later for final quality

FONT = "Arial"
INDIC_FONT = "Nirmala UI"  # Windows font with Hindi, Tamil, Malayalam letters
INDIC_LANGS = {"hi", "ta", "ml", "te", "kn", "bn", "mr", "gu", "pa"}

FONT_SIZE = 88
WORDS_PER_GROUP = 3
CAPTION_MARGIN_V = 520     # bigger = captions higher

# Auto-fix repeat mishears. UPPERCASE wrong -> UPPERCASE right
WORD_FIXES = {
    "YOUT": "YACHT",
    "YOUTS": "YACHTS",
    "SUPER-YOUT": "SUPER-YACHT",
}