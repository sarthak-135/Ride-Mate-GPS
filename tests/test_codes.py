"""Tests for app.utils.codes — join-code generation with collision retry."""

import random
import string

import pytest

from app.utils.codes import (
    JOIN_CODE_ALPHABET,
    JOIN_CODE_LENGTH,
    JoinCodeGenerationError,
    generate_join_code,
    generate_unique_join_code,
)


class TestJoinCodeAlphabet:
    def test_excludes_confusable_characters(self):
        for excluded in ("O", "0", "I", "1"):
            assert excluded not in JOIN_CODE_ALPHABET

    def test_is_32_characters(self):
        # 24 letters + 8 digits.
        assert len(JOIN_CODE_ALPHABET) == 32

    def test_is_uppercase_alphanumeric_only(self):
        assert all(c in string.ascii_uppercase + string.digits for c in JOIN_CODE_ALPHABET)

    def test_no_duplicates_in_alphabet(self):
        assert len(set(JOIN_CODE_ALPHABET)) == len(JOIN_CODE_ALPHABET)


class TestGenerateJoinCode:
    def test_correct_length(self):
        assert len(generate_join_code()) == JOIN_CODE_LENGTH

    def test_only_valid_characters(self):
        code = generate_join_code()
        assert all(c in JOIN_CODE_ALPHABET for c in code)

    def test_respectable_entropy(self):
        # 32^6 = 1,073,741,824 possible codes. Over 1000 draws we must see
        # more than a handful of distinct codes (collision chance is
        # negligible — this catches a constant-output bug).
        codes = {generate_join_code() for _ in range(1000)}
        assert len(codes) > 900

    def test_injectable_rng_is_deterministic(self):
        a = generate_join_code(rng=random.Random(42))
        b = generate_join_code(rng=random.Random(42))
        assert a == b


class TestGenerateUniqueJoinCode:
    def test_returns_free_code_immediately(self):
        code = generate_unique_join_code(is_taken=lambda _c: False)
        assert len(code) == JOIN_CODE_LENGTH

    def test_retries_until_free_code_found(self):
        # First two draws collide, third is free.
        rng = random.Random(7)
        seen = []

        def is_taken(code: str) -> bool:
            seen.append(code)
            return len(seen) <= 2

        code = generate_unique_join_code(is_taken=is_taken, rng=rng)
        assert len(seen) == 3
        assert code == seen[-1]

    def test_raises_after_max_attempts(self):
        with pytest.raises(JoinCodeGenerationError):
            generate_unique_join_code(
                is_taken=lambda _c: True, rng=random.Random(1), max_attempts=3
            )

    def test_max_attempts_is_respected(self):
        attempts = []

        def is_taken(code: str) -> bool:
            attempts.append(code)
            return True

        with pytest.raises(JoinCodeGenerationError):
            generate_unique_join_code(is_taken=is_taken, rng=random.Random(1), max_attempts=5)
        assert len(attempts) == 5
