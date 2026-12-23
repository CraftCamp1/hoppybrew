from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from logger_config import get_logger
from typing import Annotated, List
from sqlalchemy.orm import Session
from config import settings
from rate_limit import limiter
from modules.login_throttle import login_throttle, too_many_attempts_detail
from utils.client_ip import client_ip
from database import get_db
from modules.pagination import PaginationParams, paginate
from Database.Models.users import Users, UserRole
from Database.Schemas.auth import (
    AdoptUnownedProfilesResponse,
    AdoptUnownedResponse,
    UserCreate,
    UserResponse,
    UserUpdate,
    Token,
)
from auth import (
    CSRF_DETAIL,
    CSRF_HEADER,
    clear_session_cookie,
    set_session_cookie,
    get_password_hash,
    verify_password,
    authenticate_user,
    create_access_token,
    get_current_active_user,
    require_admin,
    require_brewer,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)
from modules import journal_photos, journal_service
from modules.admin_account import another_active_admin_exists
from modules.ownership import (
    adopt_unowned,
    adopt_unowned_profiles,
    describe_owned,
    owned_counts,
)
from datetime import timedelta

router = APIRouter()

logger = get_logger(__name__)

# Use dependency injection instead of module-level database session
db_dependency = Annotated[Session, Depends(get_db)]

# ---------------------------------------------------------------------------
# Who may change what (#436)
# ---------------------------------------------------------------------------
# ``UserUpdate`` carries the whole row, and the only check this endpoint used to
# make was "self or admin". So any authenticated non-admin could send
# ``PUT /users/<own id> {"role": "admin"}`` and be an admin. That was harmless
# for as long as live had exactly one user, and stopped being harmless on
# 2026-10-25, when a second account with the ``brewer`` role was created.
#
# These three are therefore admin-only on *every* account, including the
# caller's own:
#
# - ``role``      - the escalation itself.
# - ``is_active`` - self-service account disabling is not a feature, and the
#                   flag is what the last-admin guard below protects.
# - ``username``  - the JWT subject is the username
#                   (``create_access_token(data={"sub": user.username})``), so a
#                   rename invalidates that user's own token the moment it
#                   lands. A surprise worth keeping out of a self-service form.
#
# A non-admin that sends one of them gets 403 naming the field, whatever value
# it holds -- including a value identical to the stored one. "Refuse the field"
# is a rule a reader can check; "refuse the field unless it happens to match"
# is a rule that needs the database to evaluate.
ADMIN_ONLY_FIELDS = ("username", "role", "is_active")

# What each one is called in a sentence a brewer reads.
_FIELD_LABELS = {
    "username": "the username",
    "role": "the role",
    "is_active": "whether an account is active",
}

# The 409 an admin gets for demoting, deactivating or deleting the last admin.
# One string, because all three refusals are the same mistake.
LAST_ADMIN_DETAIL = (
    "This is the only active administrator account, so this would leave "
    "HoppyBrew with no way for anyone to sign in. Make another account an "
    "administrator first, then try again."
)


def _refuse_if_throttled(ip: str, account: str) -> None:
    """429 when this IP or this account has failed too often lately (#574).

    The same sentence whether or not the account exists.
    """
    wait = login_throttle.retry_after(ip, account)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=too_many_attempts_detail(wait),
            headers={"Retry-After": str(wait)},
        )


def _is_admin(user: Users) -> bool:
    """Is this user an admin? Role may be the enum or a plain string."""
    return getattr(user.role, "value", user.role) == "admin"


def _would_remove_last_admin(db, user: Users) -> bool:
    """Is ``user`` the last active admin, so changing that locks everyone out?"""
    return _is_admin(user) and user.is_active and not another_active_admin_exists(
        db, user.id
    )


@router.post(
    "/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def register_user(
    request: Request,
    user: UserCreate,
    db: db_dependency,
    _admin: Users = Depends(require_admin),
):
    """Create a new user (admin only — public self-registration is disabled)."""
    # Check if user already exists
    if db.query(Users).filter(Users.username == user.username).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )

    if db.query(Users).filter(Users.email == user.email).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered"
        )

    # Create new user
    hashed_password = get_password_hash(user.password)
    db_user = Users(
        username=user.username,
        email=user.email,
        hashed_password=hashed_password,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role,
        is_active=user.is_active,
    )

    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    return db_user


@router.post("/auth/token", response_model=Token)
@limiter.limit(settings.RATE_LIMIT_AUTH)
def login_for_access_token(
    request: Request,
    response: Response,
    db: db_dependency,
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    """Sign in. Returns the token; the browser app also gets it as a cookie.

    Scripts, devices and the quick-start guide read ``access_token`` from the
    body and send it as ``Authorization: Bearer``, exactly as before.

    The browser app sends the ``X-HoppyBrew-CSRF`` header and gets the same
    token as an ``HttpOnly`` session cookie as well (#614), which is what it
    authenticates with from then on; it never stores the body's copy. The
    cookie is set only when the header is there, so a form on another site
    that posts somebody's password here cannot plant that session in a
    visitor's browser (a form cannot add a header). The body keeps the token
    for every caller: an app still running the previous build (the PWA waits
    for the user to accept an update) reads it from there.
    """
    # Brute-force protection (#574): refused before the password is even
    # looked at, so a locked-out guesser learns nothing from the answer.
    ip = client_ip(request)
    _refuse_if_throttled(ip, form_data.username)
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        login_throttle.record_failure(ip, form_data.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    login_throttle.record_success(ip, form_data.username)

    # A deactivated account must not get a token (#436). ``authenticate_user``
    # only checks the password, so until now a disabled user signed in
    # successfully and then met a bare 403 on its first real request -- which
    # reads as a broken app rather than as a closed account. The deactivation
    # is said here, at the only place where there is a login form to say it on.
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "This account has been deactivated. Ask an administrator to "
                "turn it back on."
            ),
        )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    if request.headers.get(CSRF_HEADER, "").strip():
        set_session_cookie(response, request, access_token)
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request):
    """Sign the browser out: remove its session cookie (#614).

    Public (``main._build_public_auth_paths``), so a cookie whose token has
    expired or no longer verifies can still be removed. It needs the CSRF
    header instead, because a response's ``Set-Cookie`` applies even to a
    cross-site form post, so without it any page could sign a visitor out.

    The JWT itself stays valid until it expires: there is no server-side
    revocation list. Nothing in the browser can read it any more, so the
    cookie going is the browser losing it.
    """
    if not request.headers.get(CSRF_HEADER, "").strip():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=CSRF_DETAIL)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, request)
    return response


@router.get("/auth/me", response_model=UserResponse)
def read_current_user(current_user: Users = Depends(get_current_active_user)):
    """Get current user information"""
    return current_user


@router.get("/users", response_model=List[UserResponse])
def list_users(
    response: Response,
    db: db_dependency,
    current_user: Users = Depends(require_admin),
    pagination: PaginationParams = Depends(),
):
    """List all users (admin only).

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all users (unchanged legacy behaviour).
    """
    return paginate(db.query(Users), response, pagination)


@router.get(
    "/users/",
    response_model=List[UserResponse],
    include_in_schema=False,
    deprecated=True,
)
def list_users_trailing_slash(
    response: Response,
    db: db_dependency,
    current_user: Users = Depends(require_admin),
    pagination: PaginationParams = Depends(),
):
    """The old spelling of ``GET /users``, kept for one release (#233).

    It was the only route with a trailing slash. A browser still running the
    previous frontend bundle asks for it until it reloads, so it answers as
    before, says ``Deprecation: true`` and logs a warning. Not in the OpenAPI
    document. Remove it in the release after the one that renamed it.
    """
    logger.warning("deprecated path GET /api/users/ called; use GET /api/users")
    response.headers["Deprecation"] = "true"
    return list_users(response, db, current_user, pagination)


@router.get("/users/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    db: db_dependency,
    current_user: Users = Depends(get_current_active_user),
):
    """Get user by ID"""
    # Users can only see their own profile unless they're admin
    if current_user.role != UserRole.admin and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
        )

    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )
    return user


@router.put("/users/{user_id}", response_model=UserResponse)
def update_user(
    request: Request,
    user_id: int,
    user_update: UserUpdate,
    db: db_dependency,
    current_user: Users = Depends(get_current_active_user),
):
    """Update a user.

    Three permissions, not one (#436):

    1. **Whose account** - your own, or anyone's if you are an admin.
    2. **Which fields** - ``role``, ``is_active`` and ``username`` are
       admin-only even on your own account; see ``ADMIN_ONLY_FIELDS``.
    3. **Your own password** - needs ``current_password``. An admin resetting
       *someone else's* password does not, because an admin who has lost a
       user's password is exactly who a reset is for.

    Plus one refusal that is nobody's permission: a change that would leave the
    install with no active admin is a 409, however entitled the caller is.
    """
    caller_is_admin = _is_admin(current_user)
    is_self = current_user.id == user_id

    # Users can only update their own profile unless they're admin
    if not caller_is_admin and not is_self:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
        )

    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    # Update fields that were provided
    update_data = user_update.model_dump(exclude_unset=True)
    # Never a column: pulled out before anything can write it to the row.
    current_password = update_data.pop("current_password", None)

    if not caller_is_admin:
        refused = [f for f in ADMIN_ONLY_FIELDS if f in update_data]
        if refused:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Only an administrator can change "
                    + " or ".join(_FIELD_LABELS[f] for f in refused)
                    + "."
                ),
            )

    if "password" in update_data:
        new_password = update_data.pop("password")
        if is_self:
            if not current_password:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Enter your current password to choose a new one."
                    ),
                )
            # The one other place a password is checked, so it is throttled
            # like the login (#574): a stolen session must not become a way to
            # guess the password behind it.
            ip = client_ip(request)
            _refuse_if_throttled(ip, user.username)
            if not user.hashed_password or not verify_password(
                current_password, user.hashed_password
            ):
                login_throttle.record_failure(ip, user.username)
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your current password is not correct.",
                )
            login_throttle.record_success(ip, user.username)
        update_data["hashed_password"] = get_password_hash(new_password)

    # The role arrives as the *schema's* UserRole; the column is the model's.
    # They share their values, and the conversion is written out rather than
    # left to SQLAlchemy's lookup so a reader does not have to work out why
    # assigning one enum to a column declared with another one happens to work.
    if "role" in update_data and update_data["role"] is not None:
        update_data["role"] = UserRole(
            getattr(update_data["role"], "value", update_data["role"])
        )

    # The lockout guards. Asked before the write, of the row as it stands, so
    # "the last admin" is counted against the database rather than against a
    # half-applied update.
    demoting = "role" in update_data and update_data["role"] != UserRole.admin
    deactivating = update_data.get("is_active") is False
    if (demoting or deactivating) and _would_remove_last_admin(db, user):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=LAST_ADMIN_DETAIL
        )

    # ``username`` and ``email`` are both UNIQUE. Checked here so a taken
    # address is the same 400 sentence the register endpoint already answers
    # with, rather than the IntegrityError that reaches the brewer as a 500 --
    # which is what an admin typing an address that is already on file used to
    # get (there is no users form in release 17, so nobody had typed one yet).
    taken_username = update_data.get("username")
    if taken_username is not None and taken_username != user.username:
        if db.query(Users).filter(Users.username == taken_username).first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already registered",
            )
    taken_email = update_data.get("email")
    if taken_email is not None and taken_email != user.email:
        if db.query(Users).filter(Users.email == taken_email).first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

    for field, value in update_data.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int, db: db_dependency, current_user: Users = Depends(require_admin)
):
    """Delete a user (admin only).

    Three refusals, not two. The third arrived with #444.

    - the last active admin, same lockout as ``update_user``;
    - the account the caller is signed in as, so nobody ends a session holding
      a token for a row that no longer exists;
    - **an account that owns recipes, batches or profiles** (profiles since
      #447: equipment, mash, water and fermentation).

    The third one is what this endpoint's previous docstring asked T15 to
    build. Until #444 nothing in the schema referenced ``user.id``, so a plain
    row delete lost nothing; now it would, and the two ways of letting it
    proceed are both worse than refusing. ``CASCADE`` would delete somebody's
    brewing records along with their login. ``SET NULL`` would silently
    un-own them -- no error, no warning, and the loss only visible later as
    "Unassigned" on pages that used to have a name. So the column is
    ``ON DELETE RESTRICT`` and this answers 409 with the counts, which is the
    one response that tells the admin what is in the way and what to do about
    it. The UI already treats **Deactivate** as the normal action, and
    deactivating an account that owns things is still allowed: the data keeps
    its owner and the person simply cannot sign in.
    """
    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    if _would_remove_last_admin(db, user):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=LAST_ADMIN_DETAIL
        )

    if user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "You cannot delete the account you are signed in with. Ask "
                "another administrator to delete it."
            ),
        )

    counts = owned_counts(db, user.id)
    if any(counts.values()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"{user.username} owns {describe_owned(counts)}. "
                "Reassign them to another user first, or deactivate this "
                "account instead of deleting it."
            ),
        )

    # A Tasting Journal is private, so it goes with the account: nobody else
    # could see it, or delete it.
    photos = journal_service.forget_user(db, user.id)
    db.delete(user)
    db.commit()
    journal_photos.remove(photos)


@router.post("/users/{user_id}/adopt-unowned", response_model=AdoptUnownedResponse)
def adopt_unowned_rows(
    user_id: int,
    db: db_dependency,
    _admin: Users = Depends(require_admin),
):
    """Give every unowned recipe and batch to this user. Admin only (#444).

    This is how an install that predates the owner column says who its
    existing data belongs to. On the author's install that is 70 recipes --
    36 recipes and the 34 ``is_batch`` snapshots behind the batches -- and 34
    batches, all of them his.

    **Why this is an endpoint and not a line in the migration.** The app is
    being prepared for open source (#360), so a username cannot be written
    into the chain; some other install running this migration has different
    users and a different answer. Beyond that, a data change that can be
    re-run after the fact is safer than one welded to a schema change that
    cannot: get the user wrong here and the fix is to call it again with the
    right one, not to restore a dump.

    Safe to repeat. It matches only ``owner_id IS NULL``, so a second call
    answers ``{"recipes": 0, "batches": 0}`` and it can never move a row that
    already belongs to somebody.
    """
    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    recipes, batches = adopt_unowned(db, user.id)
    db.commit()
    logger.info(
        "Adopted %s unowned recipe(s) and %s unowned batch(es) onto user %s (%s)",
        recipes,
        batches,
        user.id,
        user.username,
    )
    return AdoptUnownedResponse(recipes=recipes, batches=batches)


@router.post(
    "/users/{user_id}/adopt-unowned-profiles",
    response_model=AdoptUnownedProfilesResponse,
)
def adopt_unowned_profile_rows(
    user_id: int,
    db: db_dependency,
    _admin: Users = Depends(require_admin),
):
    """Give every unowned equipment, mash, water and fermentation profile to
    this user. Admin only (#447).

    ``adopt-unowned`` for the four tables ``0086_profile_owners`` gave an
    owner, and for the same reasons an endpoint rather than a line in the
    migration. A separate endpoint rather than more fields on that one,
    because the users page that calls ``adopt-unowned`` tells the admin it
    assigns "recipes and batches" and shows those two counts: widening it
    would make that confirmation untrue.

    Safe to repeat: it matches only ``owner_id IS NULL``, so a second call
    answers all zeros and it never moves a profile that belongs to somebody.
    The seeded default water profiles are unowned too, and are adopted with
    the rest.
    """
    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    adopted = adopt_unowned_profiles(db, user.id)
    db.commit()
    logger.info(
        "Adopted unowned profiles onto user %s (%s): %s",
        user.id,
        user.username,
        adopted,
    )
    return AdoptUnownedProfilesResponse(**adopted)


# Protected endpoint examples


@router.get("/admin/test")
def admin_only_endpoint(current_user: Users = Depends(require_admin)):
    """Test endpoint that requires admin role"""
    return {"message": "Hello admin!", "user": current_user.username}


@router.get("/brewer/test")
def brewer_endpoint(current_user: Users = Depends(require_brewer)):
    """Test endpoint that requires brewer role"""
    return {"message": "Hello brewer!", "user": current_user.username}
