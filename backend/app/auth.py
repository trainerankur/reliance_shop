import base64
import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import dataclass


_PASSWORD_HASH_ALGORITHM = "pbkdf2_sha256"
_MIN_PASSWORD_HASH_ITERATIONS = 100_000
_MAX_PASSWORD_HASH_ITERATIONS = 2_000_000
_ACCESS_TOKEN_LIFETIME_SECONDS = 1800
_TOKEN_HEADER = {"alg": "HS256", "typ": "JWT"}
_B64URL_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


class AuthenticationConfigurationError(RuntimeError):
    """Raised when required server-side authentication settings are invalid."""


@dataclass(frozen=True)
class AuthSettings:
    username: str
    password_salt: bytes
    password_digest: bytes
    password_iterations: int
    token_secret: bytes


def _decode_password_hash(encoded: str) -> tuple[bytes, bytes, int]:
    if len(encoded) > 256:
        raise AuthenticationConfigurationError("Password hash is too long.")
    parts = encoded.split("$")
    if len(parts) != 4 or parts[0] != _PASSWORD_HASH_ALGORITHM:
        raise AuthenticationConfigurationError("Invalid password hash format.")

    if len(parts[1]) > 7 or not re.fullmatch(r"[0-9]+", parts[1]):
        raise AuthenticationConfigurationError("Invalid password hash iterations.")
    iterations = int(parts[1])
    if not _MIN_PASSWORD_HASH_ITERATIONS <= iterations <= _MAX_PASSWORD_HASH_ITERATIONS:
        raise AuthenticationConfigurationError("Password hash iterations are unsafe.")

    try:
        salt = base64.b64decode(parts[2], validate=True)
        digest = base64.b64decode(parts[3], validate=True)
    except (ValueError, base64.binascii.Error) as error:
        raise AuthenticationConfigurationError(
            "Invalid password hash encoding."
        ) from error

    if (
        len(salt) < 16
        or len(digest) != hashlib.sha256().digest_size
        or base64.b64encode(salt).decode("ascii") != parts[2]
        or base64.b64encode(digest).decode("ascii") != parts[3]
    ):
        raise AuthenticationConfigurationError("Invalid password hash values.")
    return salt, digest, iterations


def get_auth_settings() -> AuthSettings:
    username = os.environ.get("API_USERNAME")
    encoded_password_hash = os.environ.get("API_PASSWORD_HASH")
    token_secret = os.environ.get("API_TOKEN_SECRET")
    if not username or len(username) > 256:
        raise AuthenticationConfigurationError("API_USERNAME is missing or invalid.")
    if not encoded_password_hash:
        raise AuthenticationConfigurationError("API_PASSWORD_HASH is missing.")
    if not token_secret:
        raise AuthenticationConfigurationError("API_TOKEN_SECRET is missing.")
    try:
        secret_bytes = token_secret.encode("utf-8")
    except UnicodeEncodeError as error:
        raise AuthenticationConfigurationError(
            "API_TOKEN_SECRET is invalid."
        ) from error
    if len(secret_bytes) < 32:
        raise AuthenticationConfigurationError(
            "API_TOKEN_SECRET must contain at least 32 bytes."
        )

    salt, digest, iterations = _decode_password_hash(encoded_password_hash)
    return AuthSettings(
        username=username,
        password_salt=salt,
        password_digest=digest,
        password_iterations=iterations,
        token_secret=secret_bytes,
    )


def verify_login(username: str, password: str, settings: AuthSettings) -> bool:
    try:
        password_bytes = password.encode("utf-8")
        username_bytes = username.encode("utf-8")
    except UnicodeEncodeError:
        return False
    supplied_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password_bytes,
        settings.password_salt,
        settings.password_iterations,
    )
    username_matches = hmac.compare_digest(
        username_bytes, settings.username.encode("utf-8")
    )
    password_matches = hmac.compare_digest(supplied_digest, settings.password_digest)
    return username_matches and password_matches


def _base64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _base64url_decode(value: str) -> bytes:
    if not _B64URL_PATTERN.fullmatch(value):
        raise ValueError("Invalid base64url segment.")
    decoded = base64.b64decode(
        value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
    )
    if _base64url_encode(decoded) != value:
        raise ValueError("Non-canonical base64url segment.")
    return decoded


def create_access_token(settings: AuthSettings) -> str:
    issued_at = int(time.time())
    header = _base64url_encode(
        json.dumps(_TOKEN_HEADER, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
    )
    payload = _base64url_encode(
        json.dumps(
            {
                "sub": settings.username,
                "iat": issued_at,
                "exp": issued_at + _ACCESS_TOKEN_LIFETIME_SECONDS,
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = hmac.new(settings.token_secret, signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_base64url_encode(signature)}"


def verify_access_token(token: str, settings: AuthSettings) -> bool:
    try:
        if len(token) > 8192:
            return False
        header_segment, payload_segment, signature_segment = token.split(".")
        signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
        signature = _base64url_decode(signature_segment)
        expected_signature = hmac.new(
            settings.token_secret, signing_input, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(signature, expected_signature):
            return False

        header = json.loads(_base64url_decode(header_segment))
        payload = json.loads(_base64url_decode(payload_segment))
        if header != _TOKEN_HEADER or not isinstance(payload, dict):
            return False

        subject = payload.get("sub")
        issued_at = payload.get("iat")
        expires_at = payload.get("exp")
        if (
            not isinstance(subject, str)
            or not hmac.compare_digest(
                subject.encode("utf-8"), settings.username.encode("utf-8")
            )
            or type(issued_at) is not int
            or type(expires_at) is not int
        ):
            return False

        now = int(time.time())
        return (
            issued_at <= now
            and expires_at == issued_at + _ACCESS_TOKEN_LIFETIME_SECONDS
            and expires_at > now
        )
    except (ValueError, UnicodeError, TypeError, json.JSONDecodeError):
        return False
