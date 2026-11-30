"""Join-code generation.

6-character codes from a 32-character alphabet that EXCLUDES O, 0, I and 1,
so riders can read a code aloud or copy it by hand without ambiguity.

Uniqueness is enforced by a UNIQUE constraint on rides.join_code; we generate
with retry on collision (the DB remains the source of truth — two hosts
generating concurrently can never both insert the same code).
"""

import random
import string

JOIN_CODE_LENGTH = 6

# 26 letters minus I and O = 24 letters, plus digits 2-9 = 8 -> 32 characters.
JOIN_CODE_ALPHABET = "".join(
    c for c in string.ascii_uppercase + string.digits if c not in {"O", "0", "I", "1"}
)

MAX_GENERATION_ATTEMPTS = 10


class JoinCodeGenerationError(Exception):
    """Raised when a unique join code could not be generated."""


def generate_join_code(rng: random.Random | None = None) -> str:
    """Generate one random 6-character join code."""
    source = rng if rng is not None else random.SystemRandom()
    return "".join(source.choice(JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))


def generate_unique_join_code(
    is_taken,
    rng: random.Random | None = None,
    max_attempts: int = MAX_GENERATION_ATTEMPTS,
) -> str:
    """Generate a join code that is not already in use.

    Args:
        is_taken: callable(str) -> bool, returns True if the code already
            exists in the DB (e.g. a SELECT against rides.join_code).
        rng: injectable random source for deterministic tests.
        max_attempts: give up after this many collisions.

    Raises:
        JoinCodeGenerationError: if every attempt collided (means the
            alphabet is nearly exhausted — in practice never happens with a
            32^6 space and retry-on-collision; the DB unique constraint is
            the final guarantee).
    """
    for _ in range(max_attempts):
        code = generate_join_code(rng)
        if not is_taken(code):
            return code
    raise JoinCodeGenerationError(
        f"could not generate a unique join code after {max_attempts} attempts"
    )
