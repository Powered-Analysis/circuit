"""Hashes a reviewer's live system prompt so logs can pin the exact prompt text behind a result.

A git SHA alone doesn't localize which reviewer's prompt actually changed in a given commit — a shared
footer edit (_COMMON_STYLE_FOOTER, _LIMITATION_AWARE_FOOTER) touches all seven without any of their own
files changing. Hashing the fully-assembled prompt string catches that automatically, with no manual
version bump to remember.
"""
from __future__ import annotations

import hashlib


def hash_prompt(system_prompt: str) -> str:
    return hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()[:12]
