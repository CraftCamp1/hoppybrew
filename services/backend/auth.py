"""
Authentication and authorization utilities for HoppyBrew API
Implements JWT-based authentication with password hashing
"""

from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple, Union
import jwt
from jwt.exceptions import InvalidTokenError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from database import get_db
from Database.Models.users import Users  # Assuming this will exist
from config import settings

# Security configuration
SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

# Password hashing context
# Use bcrypt_sha256 to avoid bcrypt 72-byte truncation and backend quirks in tests
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

# ---------------------------------------------------------------------------
# Where a request's token comes from (#614)
# ---------------------------------------------------------------------------
# Two places, and exactly one of them per request:
#
# - ``Authorization: Bearer <jwt>``: scripts, the quick-start guide, the smoke
#   script and the e2e fixtures. Nothing sends this header on its own, so it
#   needs no CSRF protection.
# - the ``hoppybrew_session`` cookie: the browser app. ``HttpOnly``, so no
#   script in the page can read it (the reason for #614: until then the JWT sat
#   in localStorage). The browser attaches it by itself, which is what makes a
#   CSRF rule necessary -- see ``csrf_satisfied``.
#
# The header wins. A request carrying a bearer header is judged on that header
# alone, so a bad bearer is never rescued by a good cookie, and the CSRF rule
# never applies to a script. An empty ``Bearer`` counts as no header.
AUTH_COOKIE_NAME = "hoppybrew_session"

# The CSRF rule: a request authenticated by the cookie that is not a read must
# carry this header (any non-empty value). A page on another site cannot add a
# header to a form post, and a cross-origin ``fetch`` that adds one is
# preflighted, which only the origins in CORS_ORIGINS pass. That includes
# sibling subdomains: SameSite=Lax treats ``other.example.com`` as the same
# site and sends the cookie, the header requirement does not.
#
# Deliberately not ``X-Requested-With``: Cloudflare Access answers a request
# carrying ``X-Requested-With: XMLHttpRequest`` with a 401 instead of its usual
# cross-origin 302, and the app tells "Access session expired" from "signed
# out" by exactly that difference (#433, composables/useApiNotice.ts).
CSRF_HEADER = "X-HoppyBrew-CSRF"
CSRF_DETAIL = (
    f"This request needs the {CSRF_HEADER} header: it was authenticated by the "
    "session cookie and it changes something. Reload the app, or send an "
    "Authorization: Bearer header instead."
)

# Methods that only read. A router under ``require_writer_unless_read`` lets
# any active user through on these and asks for a writer on everything else;
# the CSRF rule above skips them.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def bearer_token(request: Request) -> Optional[str]:
    """The token in ``Authorization: Bearer``, or None (empty counts as none)."""
    scheme, _, param = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    return param.strip() or None


def request_token(request: Request) -> Tuple[Optional[str], bool]:
    """``(token, from_cookie)`` for this request; ``(None, False)`` if neither."""
    token = bearer_token(request)
    if token:
        return token, False
    token = request.cookies.get(AUTH_COOKIE_NAME) or None
    return token, token is not None


def csrf_satisfied(request: Request, from_cookie: bool) -> bool:
    """May this request be served as far as CSRF goes?"""
    if not from_cookie or request.method in SAFE_METHODS:
        return True
    return bool(request.headers.get(CSRF_HEADER, "").strip())


def cookie_should_be_secure(request: Request) -> bool:
    """The session cookie's Secure flag, per ``AUTH_COOKIE_SECURE``.

    "auto" reads the scheme of the page that is signing in from ``Origin``
    (every browser ``fetch`` POST sends it). Behind Cloudflare and a reverse
    proxy the app itself is reached over plain HTTP, so its own request scheme
    says nothing; the page's origin is what the browser will compare against.
    A client lying about its Origin only changes how its own cookie is stored.
    """
    mode = settings.AUTH_COOKIE_SECURE
    if mode in ("true", "false"):
        return mode == "true"
    origin = request.headers.get("Origin", "")
    if origin:
        return origin.lower().startswith("https://")
    return request.url.scheme == "https"


def set_session_cookie(response: Response, request: Request, token: str) -> None:
    """Hand the browser its session (#614). Lives as long as the token does.

    A persistent cookie rather than a session cookie: a phone browser or an
    installed PWA ends "the session" whenever the OS kills it, and the token
    inside is valid for ``ACCESS_TOKEN_EXPIRE_MINUTES`` anyway; a cookie that
    outlived it would only carry an expired token.
    """
    response.set_cookie(
        AUTH_COOKIE_NAME,
        token,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
        secure=cookie_should_be_secure(request),
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    """Remove the session cookie, with the attributes it was set with."""
    response.delete_cookie(
        AUTH_COOKIE_NAME,
        path="/",
        secure=cookie_should_be_secure(request),
        httponly=True,
        samesite="lax",
    )


class CookieOrBearer(OAuth2PasswordBearer):
    """``OAuth2PasswordBearer`` that also takes the session cookie (#614).

    A subclass so the OpenAPI docs keep their "Authorize" button. A
    cookie-authenticated write without the CSRF header is a 403 here as well
    as in the middleware, because the test suite and ``AUTH_ENABLED=false``
    run without the middleware.
    """

    async def __call__(self, request: Request) -> Optional[str]:
        token, from_cookie = request_token(request)
        if not token:
            if self.auto_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Not authenticated",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return None
        if not csrf_satisfied(request, from_cookie):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=CSRF_DETAIL
            )
        return token


# OAuth2 scheme
oauth2_scheme = CookieOrBearer(tokenUrl="auth/token")
# Non-auto-erroring variant for the router guards below: it returns None (rather
# than raising 401) when no token is present, so the guard can honour the
# AUTH_ENABLED gate before deciding whether to reject the request.
oauth2_scheme_optional = CookieOrBearer(tokenUrl="auth/token", auto_error=False)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against its hash"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Generate password hash"""
    return pwd_context.hash(password)


def get_user_by_username(db: Session, username: str) -> Optional[Users]:
    """Get user by username from database"""
    return db.query(Users).filter(Users.username == username).first()


#: A hash of nothing in particular, verified against when the username does not
#: exist, so an unknown name costs the same PBKDF2 work as a wrong password and
#: the response time does not say which it was (#574). Computed lazily: hashing
#: at import would slow every process start, tests included.
_dummy_hash: Optional[str] = None


def _burn_password_check(password: str) -> None:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = get_password_hash("hoppybrew-no-such-user")
    pwd_context.verify(password, _dummy_hash)


def authenticate_user(db: Session, username: str, password: str) -> Union[Users, bool]:
    """Authenticate user credentials"""
    user = get_user_by_username(db, username)
    if not user:
        _burn_password_check(password)
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return user


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        )
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
):
    """Get current user from JWT token"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    user = get_user_by_username(db, username=username)
    if user is None:
        raise credentials_exception
    return user


async def get_current_active_user(current_user: Users = Depends(get_current_user)):
    """Get current active user (not disabled)"""
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


def require_role(required_role: str):
    """Dependency factory for role-based access control"""

    def role_checker(current_user: Users = Depends(get_current_active_user)):
        # role may be a UserRole enum or a plain string — compare by value so an
        # admin always passes and the required role matches regardless of type.
        role_value = getattr(current_user.role, "value", current_user.role)
        if role_value != required_role and role_value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
            )
        return current_user

    return role_checker


# Pre-defined role dependencies
require_admin = require_role("admin")
require_brewer = require_role("brewer")


# ---------------------------------------------------------------------------
# Router-level authorization guards (issue #217)
# ---------------------------------------------------------------------------
# These are attached per-router in api/router.py. They differ from the
# dependencies above in two ways:
#   1. They are gated on settings.AUTH_ENABLED, so they are a no-op in exactly
#      the same configurations where the enforce_authentication middleware is a
#      no-op (dev with AUTH_ENABLED=false, and the test harness). Because the
#      middleware already requires a valid token on every non-public path when
#      AUTH_ENABLED is true, these guards only ever *tighten* an already-required
#      token (user must still exist, be active, and — for writers — have a
#      writer role); they never open a path that the middleware left closed.
#   2. They use the non-auto-erroring bearer scheme so the gate is evaluated
#      before any 401 is raised.


def _resolve_active_user(token: Optional[str], db: Session) -> Users:
    """Resolve a bearer token to an existing, active user or raise.

    Fails closed for a still-valid JWT whose subject can no longer be honoured:
    a missing/invalid/expired token or a deleted account -> 401; a deactivated
    account -> 403 (issue #217).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if username is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    user = get_user_by_username(db, username=username)
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user"
        )
    return user


WRITER_ROLES = frozenset({"brewer", "admin"})


def may_write(user: Optional[Users]) -> bool:
    """May this request change stored data?

    ``user`` is what a router guard returned: ``None`` means auth is off (the
    guards are no-ops then and everybody may write, as before); otherwise the
    role decides. A role may be a ``UserRole`` enum or a plain string.
    """
    if user is None:
        return True
    return getattr(user.role, "value", user.role) in WRITER_ROLES


async def require_active_user(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> Optional[Users]:
    """Router guard: require any authenticated, active user (read routers)."""
    if not settings.AUTH_ENABLED:
        return None
    return _resolve_active_user(token, db)


async def require_writer(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> Optional[Users]:
    """Router guard: require an active user with a writer role (brewer/admin).

    Applied to routers that create/update/delete persistent resources so a
    viewer-role token cannot mutate data (issue #217).
    """
    if not settings.AUTH_ENABLED:
        return None
    user = _resolve_active_user(token, db)
    if not may_write(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
        )
    return user


async def require_writer_unless_read(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> Optional[Users]:
    """Router guard: any active user may read, only a writer may change (#309).

    ``require_writer`` on a whole router also refused every GET in it, so a
    ``viewer`` -- the default role -- could not open a recipe, a batch or the
    inventory. This guard looks at the method: GET, HEAD and OPTIONS need an
    active user (exactly what ``require_active_user`` asks), everything else
    needs a writer (exactly what ``require_writer`` asks).

    It is attached only to routers whose reads are brewing data; see the list
    in ``api/router.py``. A handler that writes while answering a GET must not
    do so for a viewer -- ask ``may_write`` first.
    """
    if not settings.AUTH_ENABLED:
        return None
    user = _resolve_active_user(token, db)
    if request.method not in SAFE_METHODS and not may_write(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
        )
    return user


async def require_admin_if_auth_enabled(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> Optional[Users]:
    """Router guard: an active admin for every method, reads included.

    For a router whose reads are not for a brewer either: the application log
    holds request paths, usernames and stack traces from everybody's sessions.

    Not ``require_admin``, although the role test is the same. That one is an
    endpoint dependency that always demands a token; this is a router guard
    like the three above, so it is a no-op with ``AUTH_ENABLED`` off and a
    development install keeps its log viewer.
    """
    if not settings.AUTH_ENABLED:
        return None
    user = _resolve_active_user(token, db)
    if getattr(user.role, "value", user.role) != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
        )
    return user


def owner_id_of(user: Optional[Users]) -> Optional[int]:
    """The ``owner_id`` to stamp on a row this request is creating (#444).

    ``require_writer`` is already attached to the recipe and batch routers, and
    it returns ``None`` -- not a user -- whenever ``settings.AUTH_ENABLED`` is
    off. So "with auth off the owner stays NULL" is not a special case anybody
    has to remember in five create paths; it is what the existing dependency
    already hands them. Declaring ``Depends(require_writer)`` a second time as
    an endpoint parameter costs nothing: FastAPI resolves a dependency once per
    request and reuses the result.
    """
    return user.id if user is not None else None
