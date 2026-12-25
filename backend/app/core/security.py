import logging
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Optional, Union

import bcrypt
import jwt
from jwt import PyJWKClient

from app.core.config import settings

logger = logging.getLogger("taskflow.security")

_SUPABASE_ASYMMETRIC_ALGS = ["ES256", "RS256", "EdDSA"]

@lru_cache(maxsize=4)
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    """
    Caches the Supabase JWKS client per URL with a 5-minute JWK set TTL
    so ECC (P-256 / ES256) and RSA key rotations are handled automatically.
    """
    return PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=300)

def get_password_hash(password: str) -> str:
    pwd_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False

def generate_random_password(length: int = 32) -> str:
    return secrets.token_urlsafe(length)

def create_access_token(
    subject: Union[str, Any],
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[dict] = None,
) -> str:
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode: dict = {
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "sub": str(subject),
        "iss": "taskflow-api",
    }
    if extra_claims:
        to_encode.update(extra_claims)
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

def _decode_supabase_jwks_token(token: str) -> Optional[dict]:
    jwks_url = settings.supabase_jwks_url
    if not jwks_url:
        return None
    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = unverified_header.get("alg")
        if alg not in _SUPABASE_ASYMMETRIC_ALGS:
            return None

        jwk_client = _get_jwk_client(jwks_url)
        signing_key = jwk_client.get_signing_key_from_jwt(token)

        decode_kwargs: dict[str, Any] = {
            "algorithms": _SUPABASE_ASYMMETRIC_ALGS,
            "audience": "authenticated",
        }
        if settings.supabase_jwt_issuer:
            decode_kwargs["issuer"] = settings.supabase_jwt_issuer

        decoded = jwt.decode(token, signing_key.key, **decode_kwargs)
        decoded["_auth_source"] = "supabase"
        return decoded
    except jwt.PyJWKClientError as exc:
        logger.warning("Failed to fetch Supabase JWKS signing key: %s", exc)
        return None
    except jwt.PyJWTError:
        return None

def decode_access_token(token: str) -> Optional[dict]:
    """
    Validates a JWT token in order:
    1. Supabase Auth asymmetric JWT via public JWKS (ECC P-256 / ES256, RS256, EdDSA)
       with automatic key caching & rotation.
    2. TaskFlow-issued HS256 JWT (for local dev / demo / legacy sessions).
    3. Legacy Supabase HS256 JWT when SUPABASE_JWT_SECRET is explicitly configured.
    """
    # 1. Supabase Auth via public JWKS endpoint (handles ECC P-256 & key rotation)
    supabase_payload = _decode_supabase_jwks_token(token)
    if supabase_payload is not None:
        return supabase_payload

    # 2. TaskFlow-issued token
    try:
        decoded = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        decoded.setdefault("_auth_source", "taskflow")
        return decoded
    except jwt.PyJWTError:
        pass

    # 3. Legacy Supabase HS256 fallback (optional)
    if settings.SUPABASE_JWT_SECRET:
        try:
            decoded = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
            )
            decoded["_auth_source"] = "supabase"
            return decoded
        except jwt.PyJWTError:
            pass

    return None
