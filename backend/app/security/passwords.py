from passlib.context import CryptContext

_pwd_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    deprecated="auto",
)


def hash_password(plain_password: str) -> str:
    """Hash a user password using Argon2id (with bcrypt fallback)."""

    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored hash."""

    return _pwd_context.verify(plain_password, password_hash)