import pytest
from app.services.hygiene import (
    compute_content_hash,
    hash_user_id,
    is_noise,
    scrub_pii,
)


def test_pii_email_scrubbing():
    text = "Please reach out to support at alice.smith@enterprise.com for assistance."
    cleaned, had_pii = scrub_pii(text)
    assert had_pii is True
    assert "[EMAIL]" in cleaned
    assert "alice.smith@enterprise.com" not in cleaned


def test_pii_phone_scrubbing():
    text = "Call customer at +1 555-123-4567 or 555 987 6543 immediately."
    cleaned, had_pii = scrub_pii(text)
    assert had_pii is True
    assert "[PHONE]" in cleaned
    assert "555-123-4567" not in cleaned


def test_pii_api_key_scrubbing():
    text = "User leaked secret sk-1234567890abcdef1234567890 in the issue report."
    cleaned, had_pii = scrub_pii(text)
    assert had_pii is True
    assert "[REDACTED]" in cleaned
    assert "sk-1234567890abcdef1234567890" not in cleaned


def test_clean_text_no_pii():
    text = "The table export button crashes on page 2 with timeout."
    cleaned, had_pii = scrub_pii(text)
    assert had_pii is False
    assert cleaned == text


def test_user_id_hashing():
    user1 = "alice@corp.com"
    user2 = "alice@corp.com"
    user3 = "bob@corp.com"

    hash1 = hash_user_id(user1)
    hash2 = hash_user_id(user2)
    hash3 = hash_user_id(user3)

    assert len(hash1) == 64
    assert hash1 == hash2
    assert hash1 != hash3


def test_noise_filtering():
    assert is_noise("broken") is True
    assert is_noise("fix this pls") is True
    assert is_noise("   bad app  ") is True
    assert is_noise("This is four words") is False
    assert is_noise("Export to CSV crashes consistently when exporting 10000 rows.") is False


def test_content_hash_consistency():
    text1 = "CSV export fails on large tables."
    text2 = "  csv export fails on large tables.  "
    text3 = "Different problem statement altogether."

    hash1 = compute_content_hash(text1)
    hash2 = compute_content_hash(text2)
    hash3 = compute_content_hash(text3)

    assert hash1 == hash2
    assert hash1 != hash3
