"""
Pydantic schemas for authentication and user management
"""

from pydantic import BaseModel, EmailStr, ConfigDict, Field
from typing import ClassVar, FrozenSet, Optional
from enum import Enum
from datetime import datetime
from Database.Schemas.strict_input import WriteModel

# The shortest password the API will store. A floor, not a strength policy:
# HoppyBrew is a self-hosted app for one household, and a rule that demands a
# symbol and a digit mostly produces "Password1!" written on a note. Eight
# characters is the length below which a hash is worth brute-forcing, and it is
# the one number an admin typing an initial password needs to know.
MIN_PASSWORD_LENGTH = 8


class UserRole(str, Enum):
    """User role enumeration"""

    admin = "admin"
    brewer = "brewer"
    viewer = "viewer"


class UserBase(WriteModel):
    """Base user schema"""

    username: str
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: UserRole = UserRole.viewer
    is_active: bool = True


class UserCreate(UserBase):
    """Schema for user creation"""

    password: str = Field(min_length=MIN_PASSWORD_LENGTH)


class UserUpdate(WriteModel):
    """Schema for user updates"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"username", "email", "role", "is_active"})

    username: Optional[str] = None
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=MIN_PASSWORD_LENGTH)

    # Write-only, and never a column: the password the caller is signed in with.
    # Required when changing *your own* password and ignored otherwise, so a
    # stolen token cannot be turned into a permanent takeover by resetting the
    # password behind the owner's back (#436). ``update_user`` pops it before
    # anything is written, and no response schema carries it.
    current_password: Optional[str] = None


class UserResponse(UserBase):
    """Schema for user response (no password)

    ``email`` is a plain string here, not ``EmailStr`` (#568). Input keeps the
    check (``UserCreate``/``UserUpdate``), but a response has to render what is
    stored, and not every stored address came through that check: the first
    admin is seeded from ``HOPPYBREW_ADMIN_EMAIL``, and email-validator refuses
    special-use domains such as ``.local`` and ``.invalid``. With ``EmailStr``
    here an ``admin@brewery.local`` could sign in and then got a 500 from
    ``/auth/me`` -- no app shell -- and from ``GET /users/`` for everyone.
    Validate what comes in; render what is there.
    """

    email: str
    id: int
    is_verified: bool
    created_at: datetime
    full_name: str

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class OwnerRef(BaseModel):
    """The owner of a recipe, a batch (#444) or a profile (#447), as the pages
    show them.

    Embedded in the recipe, batch and profile responses rather than left as a bare
    ``owner_id`` for the client to resolve, because **it cannot**: #436 made
    ``GET /users/`` admin-only, so a brewer looking at a recipe has no way to
    turn an id into a name. Without this the owner would render as a number
    for every non-admin, which is the opposite of what showing an owner is
    for.

    Three fields and no more. This is a label on somebody else's recipe, so it
    carries no e-mail, no role and no activity flag -- a viewer reading a
    recipe list should not learn the install's roster in the process.

    ``full_name`` is the ``Users`` property, not a second copy of the same
    fallback: first and last name, else whichever one exists, else the
    username. It is never empty, so the UI always has something to print.
    """

    id: int
    username: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class OwnerAssignment(WriteModel):
    """Body of every ``PATCH /<thing>/{id}/owner``: recipes and batches (#444),
    and equipment, mash, water and fermentation profiles (#447).

    ``None`` is a meaningful value, not a missing one: it un-owns the row.
    That is the only way back to "Unassigned" once something has an owner, and
    an admin needs it after, say, adopting rows onto the wrong user.
    """

    owner_id: Optional[int] = None


class AdoptUnownedResponse(BaseModel):
    """What ``POST /users/{id}/adopt-unowned`` assigned, per table (#444)."""

    recipes: int
    batches: int


class AdoptUnownedProfilesResponse(BaseModel):
    """What ``POST /users/{id}/adopt-unowned-profiles`` assigned, per table (#447)."""

    equipment_profiles: int
    mash_profiles: int
    water_profiles: int
    fermentation_profiles: int


class Token(BaseModel):
    """JWT token response schema"""

    access_token: str
    token_type: str = "bearer"
