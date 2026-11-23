import hashlib
import re
from typing import Tuple

# Regex patterns for deterministic Pre-LLM PII scrubbing
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", re.IGNORECASE)
API_KEY_REGEX = re.compile(
    r"\b(?:sk-[a-zA-Z0-9]{20,}|ghp_[a-zA-Z0-9]{20,}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\b"
)
SSN_REGEX = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD_REGEX = re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b")
PHONE_REGEX = re.compile(
    r"(?<![a-zA-Z0-9])(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?![a-zA-Z0-9])"
)

DEFAULT_USER_SALT = "veritas_privacy_salt_2026"


def scrub_pii(text: str) -> Tuple[str, bool]:
    """Scrub PII (emails, phones, keys, SSNs) and return (cleaned_text, had_pii)."""
    original_text = text
    cleaned = EMAIL_REGEX.sub("[EMAIL]", text)
    cleaned = API_KEY_REGEX.sub("[REDACTED]", cleaned)
    cleaned = SSN_REGEX.sub("[REDACTED]", cleaned)
    cleaned = CARD_REGEX.sub("[REDACTED]", cleaned)
    cleaned = PHONE_REGEX.sub("[PHONE]", cleaned)

    had_pii = cleaned != original_text
    return cleaned, had_pii


def hash_user_id(user_identifier: str, salt: str = DEFAULT_USER_SALT) -> str:
    """Generate salted SHA-256 pseudonymized hash for unique user breadth tracking."""
    normalized_identifier = user_identifier.strip().lower()
    return hashlib.sha256(f"{normalized_identifier}:{salt}".encode("utf-8")).hexdigest()


def compute_content_hash(text: str) -> str:
    """Compute deterministic SHA-256 hash of cleaned text for exact deduplication."""
    normalized_text = text.strip().lower()
    return hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()


def is_noise(text: str, min_word_count: int = 4) -> bool:
    """Flag feedback as noise if it contains fewer than min_word_count words."""
    words = [w for w in text.strip().split() if w]
    return len(words) < min_word_count
