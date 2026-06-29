import os

GROQ_MODEL = "llama-3.3-70b-versatile"
DATABASE_PATH = os.environ.get("DATABASE_PATH", "provenance_guard.db")

# Confidence thresholds
THRESHOLD_LIKELY_AI = 0.75
THRESHOLD_LIKELY_HUMAN = 0.40

# Ensemble weights (text mode)
WEIGHT_LLM = 0.60
WEIGHT_STYLOMETRIC = 0.28
WEIGHT_BURSTINESS = 0.12

# Ensemble weights (metadata mode)
WEIGHT_LLM_META = 0.40
WEIGHT_STYLO_META = 0.35
WEIGHT_METADATA = 0.25

# False-positive protection
DISAGREEMENT_STRUCTURAL_THRESHOLD = 0.35
DISAGREEMENT_LLM_THRESHOLD = 0.70
DISAGREEMENT_CONFIDENCE_CAP = 0.72

# Short text guard (only dampen when very short and LLM not strongly confident)
SHORT_TEXT_WORD_LIMIT = 30
SHORT_TEXT_DAMPING = 0.75
SHORT_TEXT_LLM_EXEMPT = 0.80

# Verification threshold
VERIFY_CONFIDENCE_THRESHOLD = 0.35

# Rate limits
RATE_LIMIT_SUBMIT = "10 per minute;100 per day"
