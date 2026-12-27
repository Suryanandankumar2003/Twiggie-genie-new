"""First-party OAuth 2.1 authorization server for the remote MCP resource.

Tokens and authorization codes are opaque, one-time or revocable values. Only
SHA-256 hashes are stored. The service deliberately uses the existing Twiggy
password login for the consent page and never creates a second user identity.
"""

import base64
import hashlib
import re
import secrets
import uuid
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.session import begin_change
from app.models import (
    OAuthAuthorizationCode,
    OAuthAuthorizationRequest,
    OAuthClient,
    OAuthGrant,
    OAuthToken,
    User,
)
from app.schemas.oauth import OAuthClientRegistration
from app.utils.time import utc_now

READ_SCOPE = "commerce:read"
WRITE_SCOPE = "commerce:write"
SCOPES = (READ_SCOPE, WRITE_SCOPE)
AUTH_REQUEST_TTL = timedelta(minutes=10)
AUTH_CODE_TTL = timedelta(minutes=2)
ACCESS_TOKEN_TTL = timedelta(minutes=60)
REFRESH_TOKEN_TTL = timedelta(days=30)


class OAuthProtocolError(AppError):
    """An OAuth error whose response must use the OAuth error vocabulary."""

    def __init__(self, error: str, description: str, status_code: int = 400) -> None:
        super().__init__(description, code=error, status_code=status_code)
        self.oauth_error = error


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _verify_pkce(verifier: str, challenge: str) -> bool:
    if not re.fullmatch(r"[a-zA-Z0-9._~-]{43,128}", verifier):
        return False
    encoded = verifier.encode("ascii")
    return secrets.compare_digest(_b64(hashlib.sha256(encoded).digest()), challenge)


def oauth_issuer(settings: Settings) -> str:
    parsed = urlsplit(settings.mcp_public_url)
    return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))


def resource_url(settings: Settings) -> str:
    return settings.mcp_public_url.rstrip("/")


def validate_resource(settings: Settings, resource: str | None) -> None:
    # A single-resource issuer can default an omitted indicator. Never silently
    # substitute this resource when the caller specified a different one.
    if resource is not None and resource != resource_url(settings):
        raise OAuthProtocolError("invalid_target", "The requested resource is not this MCP server.")


def scopes_from_text(value: str | None) -> list[str]:
    requested = value.split() if value else list(SCOPES)
    if not requested or any(scope not in SCOPES for scope in requested):
        raise OAuthProtocolError("invalid_scope", "The requested permission is not supported.")
    return list(dict.fromkeys(requested))


def _valid_redirect_uri(uri: str) -> bool:
    if len(uri) > 2048 or not uri.isascii() or re.search(r"[\x00-\x20\x7f\\#]", uri):
        return False
    try:
        parsed = urlsplit(uri)
        if not parsed.hostname or parsed.username is not None or parsed.port == 0:
            return False
        if not re.fullmatch(r"(?:[A-Za-z0-9.-]+|\[[0-9a-fA-F:]+\])(?::\d+)?", parsed.netloc):
            return False
        if any(
            k in {"code", "state", "iss", "error", "error_description"}
            for k, _ in parse_qsl(parsed.query, keep_blank_values=True)
        ):
            return False
        return parsed.scheme == "https" or (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        )
    except ValueError:
        return False


def validate_redirect_uris(uris: list[str]) -> None:
    if not uris or len(set(uris)) != len(uris) or any(not _valid_redirect_uri(uri) for uri in uris):
        raise OAuthProtocolError(
            "invalid_redirect_uri", "Every redirect URI must be an exact HTTPS or loopback URI."
        )


def register_client(session: Session, body: OAuthClientRegistration) -> dict[str, object]:
    if body.token_endpoint_auth_method != "none":  # noqa: S105
        raise OAuthProtocolError(
            "invalid_client_metadata", "Only public PKCE clients are supported."
        )
    if (
        set(body.response_types) != {"code"}
        or "authorization_code" not in body.grant_types
        or set(body.grant_types) - {"authorization_code", "refresh_token"}
        or not body.client_name.strip()
        or any(ord(c) < 32 for c in body.client_name)
    ):
        raise OAuthProtocolError(
            "invalid_client_metadata", "Authorization Code with PKCE is required."
        )
    validate_redirect_uris(body.redirect_uris)
    scopes = scopes_from_text(body.scope)
    client_id = "tg_client_" + secrets.token_urlsafe(24)
    client = OAuthClient(
        client_id=client_id,
        client_name=body.client_name.strip(),
        redirect_uris=body.redirect_uris,
        allowed_scopes=scopes,
        token_endpoint_auth_method="none",  # noqa: S106
    )
    begin_change(session)
    session.add(client)
    session.commit()
    return {
        "client_id": client_id,
        "client_name": client.client_name,
        "redirect_uris": body.redirect_uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": " ".join(scopes),
    }


def create_authorization_request(
    session: Session,
    settings: Settings,
    *,
    client_id: str,
    redirect_uri: str,
    state: str | None,
    code_challenge: str,
    code_challenge_method: str,
    scope: str | None,
    resource: str | None,
) -> str:
    client = session.get(OAuthClient, client_id)
    if client is None or not client.is_active:
        raise OAuthProtocolError("invalid_request", "Unknown OAuth client.")
    if redirect_uri not in client.redirect_uris or not _valid_redirect_uri(redirect_uri):
        raise OAuthProtocolError("invalid_redirect_uri", "The redirect URI is not registered.")
    if code_challenge_method != "S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", code_challenge):
        raise OAuthProtocolError("invalid_request", "PKCE S256 is required.")
    if state is not None and len(state) > 2048:
        raise OAuthProtocolError("invalid_request", "The state value is too long.")
    requested_scopes = scopes_from_text(scope) if scope else client.allowed_scopes
    if any(item not in client.allowed_scopes for item in requested_scopes):
        raise OAuthProtocolError(
            "invalid_scope", "The requested permission was not registered by the client."
        )
    expected_resource = resource_url(settings)
    validate_resource(settings, resource)
    request_id = "tg_req_" + secrets.token_urlsafe(32)
    begin_change(session)
    session.execute(
        delete(OAuthAuthorizationRequest).where(OAuthAuthorizationRequest.expires_at <= utc_now())
    )
    session.add(
        OAuthAuthorizationRequest(
            id=request_id,
            client_id=client_id,
            redirect_uri=redirect_uri,
            state=state,
            code_challenge=code_challenge,
            scopes=requested_scopes,
            resource=expected_resource,
            expires_at=utc_now() + AUTH_REQUEST_TTL,
        )
    )
    session.commit()
    return request_id


def _request(session: Session, request_id: str, user: User) -> OAuthAuthorizationRequest:
    begin_change(session)
    row = session.get(OAuthAuthorizationRequest, request_id, with_for_update=True)
    if row is None or row.completed_at is not None or row.expires_at <= utc_now():
        raise AppError(
            "This authorization request has expired. Start again.",
            code="oauth_request_expired",
            status_code=400,
        )
    if row.user_id not in (None, user.id):
        raise AppError(
            "This authorization request belongs to another account.",
            code="oauth_request_account",
            status_code=403,
        )
    client = session.get(OAuthClient, row.client_id)
    if (
        client is None
        or not client.is_active
        or row.redirect_uri not in client.redirect_uris
        or not _valid_redirect_uri(row.redirect_uri)
    ):
        raise AppError(
            "The OAuth client no longer exists.", code="oauth_client_missing", status_code=400
        )
    return row


def consent_details(session: Session, request_id: str, user: User) -> dict[str, object]:
    row = _request(session, request_id, user)
    row.user_id = user.id
    callback = urlsplit(row.redirect_uri)
    session.commit()
    return {
        "request_id": row.id,
        "client_name": row.client.client_name,
        "redirect_origin": f"{callback.scheme}://{callback.netloc}",
        "account_email": user.email,
        "scopes": row.scopes,
        "expires_at": row.expires_at,
    }


def _redirect(base: str, **params: str | None) -> str:
    return (
        base
        + ("&" if "?" in base else "?")
        + urlencode({key: value for key, value in params.items() if value is not None})
    )


def _lock_grant(session: Session, client_id: str, user_id: uuid.UUID) -> OAuthGrant | None:
    """Lock the same row first for issuance, rotation and revocation on PostgreSQL."""
    return session.scalar(
        select(OAuthGrant)
        .where(OAuthGrant.client_id == client_id, OAuthGrant.user_id == user_id)
        .with_for_update()
    )


def _invalidate(session: Session, grant: OAuthGrant) -> None:
    now = utc_now()
    grant.revoked_at = now
    session.execute(
        update(OAuthAuthorizationCode)
        .where(
            OAuthAuthorizationCode.user_id == grant.user_id,
            OAuthAuthorizationCode.client_id == grant.client_id,
            OAuthAuthorizationCode.used_at.is_(None),
        )
        .values(used_at=now)
    )
    session.execute(
        update(OAuthToken)
        .where(
            OAuthToken.user_id == grant.user_id,
            OAuthToken.client_id == grant.client_id,
            OAuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


def complete_authorization(session: Session, request_id: str, user: User, allowed: bool) -> str:
    row = _request(session, request_id, user)
    if row.user_id != user.id:
        raise AppError(
            "This authorization request belongs to another account.",
            code="oauth_request_account",
            status_code=403,
        )
    row.completed_at = utc_now()
    issuer = row.resource.removesuffix("/mcp")
    if not allowed:
        row.denied = True
        session.commit()
        return _redirect(
            row.redirect_uri,
            error="access_denied",
            iss=issuer,
            error_description="The user denied access.",
            state=row.state,
        )
    code = secrets.token_urlsafe(48)
    # Serialize first-time approvals too, before there is a grant row to lock.
    session.get(User, user.id, with_for_update=True)
    grant = _lock_grant(session, row.client_id, user.id)
    if grant is None:
        grant = OAuthGrant(client_id=row.client_id, user_id=user.id, scopes=row.scopes)
        session.add(grant)
    else:
        # A new consent replaces the previous grant, even if scopes shrink.
        _invalidate(session, grant)
        grant.created_at = utc_now()
        grant.last_used_at = None
        grant.scopes = row.scopes
        grant.revoked_at = None
    session.add(
        OAuthAuthorizationCode(
            code_hash=_hash(code),
            client_id=row.client_id,
            user_id=user.id,
            redirect_uri=row.redirect_uri,
            code_challenge=row.code_challenge,
            scopes=row.scopes,
            resource=row.resource,
            expires_at=utc_now() + AUTH_CODE_TTL,
        )
    )
    session.commit()
    return _redirect(row.redirect_uri, code=code, state=row.state, iss=issuer)


def _issue(
    session: Session, grant: OAuthGrant, scopes: list[str], resource: str
) -> dict[str, object]:
    access = "tg_oauth_at_" + secrets.token_urlsafe(48)
    refresh = "tg_oauth_rt_" + secrets.token_urlsafe(48)
    now = utc_now()
    row = OAuthToken(
        client_id=grant.client_id,
        user_id=grant.user_id,
        access_token_hash=_hash(access),
        refresh_token_hash=_hash(refresh),
        scopes=scopes,
        resource=resource,
        access_expires_at=now + ACCESS_TOKEN_TTL,
        refresh_expires_at=now + REFRESH_TOKEN_TTL,
    )
    session.add(row)
    session.commit()
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": int(ACCESS_TOKEN_TTL.total_seconds()),
        "refresh_token": refresh,
        "scope": " ".join(scopes),
    }


def _active_grant(
    session: Session, client_id: str, user_id: uuid.UUID, scopes: list[str]
) -> OAuthGrant:
    grant = _lock_grant(session, client_id, user_id)
    if (
        grant is None
        or grant.revoked_at is not None
        or not grant.client.is_active
        or not grant.user.is_active
        or not set(scopes) <= set(grant.scopes) <= set(grant.client.allowed_scopes)
    ):
        raise OAuthProtocolError("invalid_grant", "The Twiggy authorization is no longer active.")
    return grant


def exchange_code(
    session: Session,
    settings: Settings,
    *,
    client_id: str,
    code: str,
    redirect_uri: str,
    verifier: str,
) -> dict[str, object]:
    begin_change(session)
    row = session.scalar(
        select(OAuthAuthorizationCode).where(OAuthAuthorizationCode.code_hash == _hash(code))
    )
    if row is None or row.client_id != client_id:
        raise OAuthProtocolError("invalid_grant", "The authorization code is invalid or expired.")
    grant = _active_grant(session, client_id, row.user_id, row.scopes)
    session.refresh(row, with_for_update=True)
    if (
        row.used_at is not None
        or row.expires_at <= utc_now()
        or row.resource != resource_url(settings)
    ):
        raise OAuthProtocolError("invalid_grant", "The authorization code is invalid or expired.")
    if row.redirect_uri != redirect_uri or not _verify_pkce(verifier, row.code_challenge):
        raise OAuthProtocolError(
            "invalid_grant", "The authorization code or PKCE verifier is invalid."
        )
    row.used_at = utc_now()
    return _issue(session, grant, row.scopes, row.resource)


def refresh(
    session: Session, settings: Settings, *, client_id: str, refresh_token: str, scope: str | None
) -> dict[str, object]:
    begin_change(session)
    row = session.scalar(
        select(OAuthToken).where(OAuthToken.refresh_token_hash == _hash(refresh_token))
    )
    if row is None or row.client_id != client_id or row.resource != resource_url(settings):
        raise OAuthProtocolError("invalid_grant", "The refresh token is invalid or expired.")
    grant = _active_grant(session, client_id, row.user_id, row.scopes)
    session.refresh(row, with_for_update=True)
    if row.revoked_at is not None:
        # RFC 9700 §4.14. A reused refresh token compromises this grant's
        # replacement token too. A later, freshly approved grant is independent.
        if row.created_at >= grant.created_at:
            _invalidate(session, grant)
            session.commit()
        raise OAuthProtocolError("invalid_grant", "The refresh token was revoked.")
    if row.refresh_expires_at <= utc_now():
        raise OAuthProtocolError("invalid_grant", "The refresh token is expired.")
    requested = scopes_from_text(scope) if scope else row.scopes
    if any(item not in row.scopes for item in requested):
        raise OAuthProtocolError("invalid_scope", "A refreshed token cannot add permissions.")
    row.revoked_at = utc_now()
    return _issue(session, grant, requested, row.resource)


def revoke(session: Session, token: str, client_id: str) -> None:
    begin_change(session)
    hashed = _hash(token)
    row = session.scalar(
        select(OAuthToken).where(
            OAuthToken.client_id == client_id,
            (OAuthToken.access_token_hash == hashed) | (OAuthToken.refresh_token_hash == hashed),
        )
    )
    if row is not None:
        grant = _lock_grant(session, client_id, row.user_id)
        if grant and row.created_at >= grant.created_at and grant.revoked_at is None:
            _invalidate(session, grant)
            session.commit()


def authenticate_access_token(
    session: Session, token: str, expected_resource: str
) -> tuple[User, list[str], str] | None:
    row = session.scalar(select(OAuthToken).where(OAuthToken.access_token_hash == _hash(token)))
    now = utc_now()
    if (
        row is None
        or row.revoked_at is not None
        or row.access_expires_at <= now
        or row.resource != expected_resource
    ):
        return None
    user = session.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    grant = session.scalar(
        select(OAuthGrant).where(
            OAuthGrant.client_id == row.client_id, OAuthGrant.user_id == row.user_id
        )
    )
    if (
        grant is None
        or grant.revoked_at is not None
        or not grant.client.is_active
        or not set(row.scopes) <= set(grant.scopes) <= set(grant.client.allowed_scopes)
    ):
        return None
    # The HTTP middleware and tool both authenticate. Avoid two writes on
    # each tool call and serialize the occasional update with revocation.
    if grant.last_used_at is None or grant.last_used_at < now - timedelta(minutes=1):
        begin_change(session)
        grant = _lock_grant(session, row.client_id, row.user_id)
        session.refresh(row)
        if (
            grant is None
            or grant.revoked_at is not None
            or row.revoked_at is not None
            or row.access_expires_at <= utc_now()
        ):
            return None
        grant.last_used_at = row.last_used_at = now
        session.commit()
    return user, row.scopes, row.resource


def connected_apps(session: Session, user: User) -> list[dict[str, object]]:
    now = utc_now()
    active = (
        select(OAuthToken.id)
        .where(
            OAuthToken.user_id == OAuthGrant.user_id,
            OAuthToken.client_id == OAuthGrant.client_id,
            OAuthToken.revoked_at.is_(None),
            OAuthToken.refresh_expires_at > now,
        )
        .exists()
    )
    pending = (
        select(OAuthAuthorizationCode.code_hash)
        .where(
            OAuthAuthorizationCode.user_id == OAuthGrant.user_id,
            OAuthAuthorizationCode.client_id == OAuthGrant.client_id,
            OAuthAuthorizationCode.used_at.is_(None),
            OAuthAuthorizationCode.expires_at > now,
        )
        .exists()
    )
    rows = session.execute(
        select(OAuthGrant, OAuthClient, active, pending)
        .join(OAuthClient, OAuthClient.client_id == OAuthGrant.client_id)
        .where(OAuthGrant.user_id == user.id)
        .order_by(OAuthGrant.created_at.desc())
    ).all()
    return [
        {
            "client_id": grant.client_id,
            "client_name": client.client_name,
            "scopes": grant.scopes,
            "connected_at": grant.created_at,
            "last_activity_at": grant.last_used_at,
            "revoked": grant.revoked_at is not None,
            "status": (
                "revoked"
                if grant.revoked_at
                else "inactive"
                if not client.is_active
                else "active"
                if has_token
                else "pending"
                if has_code
                else "inactive"
            ),
        }
        for grant, client, has_token, has_code in rows
    ]


def revoke_app(session: Session, user: User, client_id: str) -> None:
    begin_change(session)
    grant = _lock_grant(session, client_id, user.id)
    if grant is None:
        raise AppError("Connected application not found.", code="not_found", status_code=404)
    _invalidate(session, grant)
    session.commit()
