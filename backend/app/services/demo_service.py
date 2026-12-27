"""Safe, isolated demo-account creation.

Every successful request creates a new passwordless evaluation-style user,
applies a server-owned profile, and returns the normal JWT response.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rate_limit import RateLimiters
from app.models import Order, User
from app.models.enums import AccountType
from app.schemas.auth import DemoLoginRequest, TokenResponse
from app.schemas.profile import ProfileUpdate
from app.services.auth_service import token_response
from app.services.profile_service import apply_profile_changes
from app.utils.time import utc_now

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DemoProfile:
    name: str
    diet: str
    allergens: tuple[str, ...]
    city: str
    default_budget: int


DEMO_PROFILES: dict[str, DemoProfile] = {
    "vegetarian": DemoProfile("Aarav Sharma", "veg", ("peanut",), "Bengaluru", 300),
    "jain": DemoProfile("Priya Jain", "jain", (), "Mumbai", 500),
    "nonvegetarian": DemoProfile("Rahul Verma", "nonveg", ("shellfish",), "Delhi", 800),
}


def cleanup_expired_demo_users(session: Session, settings: Settings) -> None:
    """Retain orders, remove only safe-to-delete expired demo data."""
    cutoff = utc_now() - timedelta(hours=settings.demo_retention_hours)
    expired = session.scalars(
        select(User).where(User.is_demo.is_(True), User.created_at < cutoff)
    ).all()
    for user in expired:
        has_order = session.scalar(select(Order.id).where(Order.user_id == user.id).limit(1))
        if has_order is None:
            session.delete(user)
        else:
            user.is_active = False


def create_demo_user_token(
    session: Session,
    request: DemoLoginRequest,
    settings: Settings,
    limiters: RateLimiters,
    client_ip: str,
) -> TokenResponse:
    limiters.demo_logins.hit(client_ip)
    profile = DEMO_PROFILES[request.profile_id]
    cleanup_expired_demo_users(session, settings)

    user = User(account_type=AccountType.EVAL, is_demo=True, email=None, password_hash=None)
    session.add(user)
    changes = ProfileUpdate.model_validate(
        {
            "name": profile.name,
            "diet": profile.diet,
            "allergens": list(profile.allergens),
            "city": profile.city,
            "default_budget": profile.default_budget,
        }
    )
    try:
        apply_profile_changes(session, user, changes)
        session.commit()
    except Exception:
        session.rollback()
        raise

    logger.info(
        "demo account created",
        extra={"user_id": str(user.id), "profile": request.profile_id},
    )
    return token_response(user, settings)
