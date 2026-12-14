"""Per-device ingest tokens: generate once, store a digest, verify by lookup.

Replaces ``utils/token_encryption.py`` (PBKDF2 + Fernet behind a
``DEVICE_TOKEN_KEY``), which was written, never wired to anything, and would
have made the device feature depend on a new required secret. An operator may
not be able to add env vars on upgrade, so a release that needs a new
environment variable to start cannot be deployed -- and encryption would have
bought the ability to read a token back, which nothing wants.

**The design, in one paragraph.** A token is 32 random bytes, URL-safe base64
encoded, shown to the brewer exactly once, and stored only as its SHA-256 hex
digest. Verification is a single indexed lookup by digest, because the ingest
request identifies the device *by the token it presents*: the ``name`` and
``ID`` fields an iSpindel sends are device-side configuration that anyone
holding the device can change, and must not be part of the auth path.

**Why SHA-256 and not bcrypt**, given that user passwords here are bcrypt: a
slow KDF exists to make offline brute force of a *low-entropy human* secret
expensive. This secret has 256 bits of entropy from ``secrets``, so there is
nothing to brute force, and bcrypt's per-row salt would make lookup-by-token
impossible -- forcing a lookup by device name instead, which is the thing we are
avoiding. Storing a plain digest of a high-entropy API token is the standard
treatment (the same reason GitHub personal access tokens and DRF tokens are
stored as digests).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

# 32 bytes -> 43 URL-safe base64 characters, no padding. Long enough that
# guessing is not a threat model, short enough to retype from a phone screen
# into the iSpindel's configuration page.
_TOKEN_BYTES = 32


def generate_token() -> str:
    """A new random device token. The only place plaintext ever comes from."""
    return secrets.token_urlsafe(_TOKEN_BYTES)


def hash_token(token: str) -> str:
    """The stored form of a token: 64 lower-case hex characters."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(token: str, stored_hash: str) -> bool:
    """Constant-time comparison of a presented token against a stored digest.

    The lookup is by digest, so this is belt and braces rather than the primary
    check -- but it is what makes "found the row, now confirm it" free of a
    byte-by-byte early exit.
    """
    if not token or not stored_hash:
        return False
    return hmac.compare_digest(hash_token(token), stored_hash)
