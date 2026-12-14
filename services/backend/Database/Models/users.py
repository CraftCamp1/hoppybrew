from sqlalchemy import Column, Integer, String, Boolean, Enum
from sqlalchemy.sql import func
from database import Base
import enum
from Database.timestamps import UTCDateTime


class UserRole(enum.Enum):
    """User role enumeration for role-based access control"""

    admin = "admin"
    brewer = "brewer"
    viewer = "viewer"


class Users(Base):
    """
    Description:

    This class represents the User table in the database.

    The user is also referred to as the brewer.

    Relationships:

    - ONE user/brewer can own ZERO or MANY recipes                (``recipes.owner_id``)
    - ONE user/brewer can own ZERO or MANY batches                (``batches.owner_id``)
    - ONE user/brewer can own ZERO or MANY equipment profiles     (``equipment.owner_id``)
    - ONE user/brewer can own ZERO or MANY mash profiles          (``mash.owner_id``)
    - ONE user/brewer can own ZERO or MANY water profiles         (``water.owner_id``)
    - ONE user/brewer can own ZERO or MANY fermentation profiles  (``fermentation_profiles.owner_id``)

    Notes:
    - All six are defined on the owning side, in those tables (``owner_id`` ->
      ``user.id``, nullable, indexed, ``ON DELETE RESTRICT``): recipes and
      batches by #444, the four profiles by #447. Each of those models has an
      ``owner`` relationship; there is no back-reference on this class.
      ``modules/ownership.py`` lists the six and is what counts, adopts and
      refuses on them.

    - An owner is recorded, not enforced: every signed-in user can read and
      edit every one of those rows. Null means "Unassigned" -- a row written
      with ``AUTH_ENABLED`` off, a seeded default, or one that predates the
      column and has not been adopted.

    - Nothing else has an owner. Inventory and the stock ledgers belong to
      the install, not to an account (#447: two brewers in one household draw
      from one shelf). The free-text ``stock_transactions.created_by`` is
      not an account either (#446).

    """

    __tablename__ = "user"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    # Passwords are only ever stored hashed. A plaintext ``password`` column
    # used to sit here "for backwards compatibility"; nothing read or wrote it
    # and it was empty everywhere, so it was dropped rather than carried into
    # every future install. Issue #386.
    hashed_password = Column(String(255), nullable=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)

    # New authentication and authorization fields
    role = Column(Enum(UserRole), default=UserRole.viewer, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )

    @property
    def full_name(self):
        """Get user's full name"""
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}"
        return self.first_name or self.last_name or self.username

    def __repr__(self):
        return f"<User(username='{self.username}', email='{self.email}', role='{self.role}')>"
