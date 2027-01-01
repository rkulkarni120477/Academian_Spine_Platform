"""Password hashing for database identity (scrypt). No database needed."""

import pytest

from spine_platform.auth.local import hash_password, verify_password


def test_password_hash_verifies_only_the_right_password():
    stored = hash_password("academian-pass-1")
    assert verify_password("academian-pass-1", stored)
    assert not verify_password("academian-pass-2", stored)


def test_password_hash_is_salted():
    assert hash_password("same-password") != hash_password("same-password")


@pytest.mark.parametrize("stored", ["", "scrypt$x$y$z$!!$!!", "bcrypt$1$1$1$AA$AA", "not-a-hash"])
def test_malformed_stored_hash_never_verifies(stored):
    assert not verify_password("anything", stored)
