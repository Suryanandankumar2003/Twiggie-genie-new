"""Create, list, revoke and verify dedicated MCP access tokens."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.tokens import TokenError
from app.db.session import begin_change
from app.models import McpAccessToken, User
from app.schemas.integrations import McpTokenCreated, McpTokenSummary
from app.services.oauth_service import authenticate_access_token
from app.utils.time import utc_now

TOKEN_PREFIX = "tg_mcp_"  # noqa: S105 - public token prefix, not a credential
OAUTH_PREFIX = "tg_oauth_at_"


@dataclass(frozen=True)
class McpPrincipal:
    user: User
    scopes: list[str]
    resource: str | None = None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _status(row: McpAccessToken, now: datetime) -> str:
    if row.revoked_at is not None:
        return "revoked"
    if row.expires_at <= now:
        return "expired"
    return "active"


def summary(row: McpAccessToken, now: datetime | None = None) -> McpTokenSummary:
    current = now or utc_now()
    return McpTokenSummary(
        id=row.id,
        token_hint=row.token_hint,
        created_at=row.created_at,
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        status=_status(row, current),
    )


def list_tokens(session: Session, user: User) -> list[McpTokenSummary]:
    now = utc_now()
    rows = session.scalars(
        select(McpAccessToken)
        .where(McpAccessToken.user_id == user.id)
        .order_by(McpAccessToken.created_at.desc())
    ).all()
    return [summary(row, now) for row in rows]


def create_token(
    session: Session, user: User, expires_in_days: int, now: datetime | None = None
) -> McpTokenCreated:
    current = (now or utc_now()).replace(microsecond=0)
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = McpAccessToken(
        user_id=user.id,
        token_hash=_hash(raw),
        token_hint=raw[:12],
        expires_at=current + timedelta(days=expires_in_days),
    )
    begin_change(session)
    session.add(row)
    session.commit()
    return McpTokenCreated(
        **summary(row, current).model_dump(),
        token=raw,
    )


def revoke_token(session: Session, user: User, token_id: uuid.UUID) -> McpTokenSummary:
    row = session.scalar(
        select(McpAccessToken).where(
            McpAccessToken.id == token_id, McpAccessToken.user_id == user.id
        )
    )
    if row is None:
        # Do not reveal whether another user's token id exists.
        raise TokenError("mcp_token_not_found")
    if row.revoked_at is None:
        begin_change(session)
        row.revoked_at = utc_now()
        session.commit()
    return summary(row)


def user_from_mcp_token(session: Session, token: str, settings: Settings) -> User:
    """Authenticate a dedicated token, or retain JWT/eval-token compatibility."""
    return authenticate_mcp_token(session, token, settings).user


def authenticate_mcp_token(session: Session, token: str, settings: Settings) -> McpPrincipal:
    """Authenticate OAuth, dedicated opaque, JWT or evaluation credentials."""
    if token.startswith(OAUTH_PREFIX):
        result = authenticate_access_token(session, token, settings.mcp_public_url)
        if result is None:
            raise TokenError("oauth_access_token_invalid")
        user, scopes, resource = result
        return McpPrincipal(user=user, scopes=scopes, resource=resource)
    if not token.startswith(TOKEN_PREFIX):
        from app.services.auth_service import user_from_token

        return McpPrincipal(
            user=user_from_token(session, token, settings),
            scopes=["commerce:read", "commerce:write"],
        )

    row = session.scalar(select(McpAccessToken).where(McpAccessToken.token_hash == _hash(token)))
    now = utc_now()
    if row is None:
        raise TokenError("mcp_token_not_found")
    if row.revoked_at is not None:
        raise TokenError("mcp_token_revoked")
    if row.expires_at <= now:
        raise TokenError("mcp_token_expired")
    user = session.get(User, row.user_id)
    if user is None or not user.is_active:
        raise TokenError("mcp_token_user_unavailable")
    return McpPrincipal(user=user, scopes=["commerce:read", "commerce:write"])
