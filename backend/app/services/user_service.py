"""Business logic for users: login, creating employees, editing and deactivating them."""

from sqlalchemy import func, select

from app.core.exceptions import AuthenticationError, BusinessRuleError, ConflictError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User, UserRole
from app.schemas.user import UserCreate, UserUpdate
from app.services.audit_service import record_event
from app.services.base import BaseService


class UserService(BaseService):
    """Login, and creating, editing and deactivating people."""

    # ----------------------------- Authentication -----------------------------
    def authenticate(self, email: str, password: str) -> tuple[str, User]:
        """
        Check an email and password. Return (access token, user) if correct.

        The same error is used for "unknown email" and "wrong password", so an
        attacker can't use the login form to discover which emails exist.
        """
        user = self.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            # Failed logins are logged (with the email typed) so admins can spot guessing.
            record_event(self.db, user, "auth.login_failed", f"Failed login for {email}", actor_name=email)
            self.db.commit()
            raise AuthenticationError("Incorrect email or password")
        if not user.is_active:
            record_event(self.db, user, "auth.login_blocked", f"{user.full_name} tried to log in (deactivated)")
            self.db.commit()
            raise AuthenticationError("This account has been deactivated. Contact your admin.")
        record_event(self.db, user, "auth.login", f"{user.full_name} logged in", "user", user.id)
        self.db.commit()
        return create_access_token(user.id, user.role.value), user

    # --------------------------------- Reads ----------------------------------
    def get(self, user_id: int) -> User:
        """Fetch one user by id, or raise NotFoundError."""
        return self._get_or_404(User, user_id, "User")

    def get_by_email(self, email: str) -> User | None:
        """Emails are compared in lower case, so 'Ravi@Company.com' matches 'ravi@company.com'."""
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower()))

    def list_users(self, role: UserRole | None = None, active_only: bool = False) -> list[User]:
        """List users, optionally only one role or only active accounts, sorted by name."""
        query = select(User).order_by(User.full_name)
        if role is not None:
            query = query.where(User.role == role)
        if active_only:
            query = query.where(User.is_active.is_(True))
        return list(self.db.scalars(query))

    # -------------------------------- Writes ----------------------------------
    def create(self, data: UserCreate, actor: User | None = None) -> User:
        """Add a new user. Emails must be unique."""
        self._ensure_email_free(data.email)
        user = User(
            full_name=data.full_name,
            email=data.email.lower(),
            hashed_password=hash_password(data.password),
            role=data.role,
            job_title=data.job_title,
        )
        self.db.add(user)
        self.db.flush()  # gives the user an id for the log
        who = actor.full_name if actor else "Setup"
        record_event(
            self.db, actor, "user.created", f"{who} added {user.full_name} ({user.role.value})", "user", user.id
        )
        self.db.commit()
        self.db.refresh(user)
        return user

    def update(self, user_id: int, data: UserUpdate, actor: User) -> User:
        """Change a user's details. Only fields that were sent are changed."""
        user = self.get(user_id)
        changes = data.model_dump(exclude_unset=True)

        # Admins can't lock themselves out by mistake.
        if user.id == actor.id and (changes.get("is_active") is False or changes.get("role") == UserRole.EMPLOYEE):
            raise BusinessRuleError("You cannot deactivate or demote your own account")

        if "email" in changes and changes["email"]:
            self._ensure_email_free(changes["email"], ignore_user_id=user.id)
            user.email = changes["email"].lower()
        if changes.get("password"):
            user.hashed_password = hash_password(changes["password"])
        for field in ("full_name", "role", "job_title", "is_active"):
            if field in changes and (changes[field] is not None or field == "job_title"):
                setattr(user, field, changes[field])

        if changes.get("is_active") is False:
            record_event(
                self.db, actor, "user.deactivated", f"{actor.full_name} deactivated {user.full_name}", "user", user.id
            )
        elif changes:
            fields = ", ".join(sorted(f.replace("_", " ") for f in changes if f != "password"))
            if changes.get("password"):
                fields = f"{fields}, password" if fields else "password"
            record_event(
                self.db, actor, "user.updated", f"{actor.full_name} updated {user.full_name}: {fields}", "user", user.id
            )
        self.db.commit()
        self.db.refresh(user)
        return user

    def deactivate(self, user_id: int, actor: User) -> User:
        """
        Deactivate instead of deleting: the person can no longer log in, but
        their past work and task history remain intact.
        """
        return self.update(user_id, UserUpdate(is_active=False), actor)

    def ensure_first_admin(self, full_name: str, email: str, password: str) -> None:
        """Create the first admin on a brand-new database, so someone can log in."""
        has_admin = self.db.scalar(select(User.id).where(User.role == UserRole.ADMIN).limit(1))
        if has_admin is None:
            self.create(UserCreate(full_name=full_name, email=email, password=password, role=UserRole.ADMIN))

    # -------------------------------- Helpers ---------------------------------
    def _ensure_email_free(self, email: str, ignore_user_id: int | None = None) -> None:
        """Raise ConflictError if another user already has this email."""
        existing = self.get_by_email(email)
        if existing is not None and existing.id != ignore_user_id:
            raise ConflictError(f"A user with email {email} already exists")
