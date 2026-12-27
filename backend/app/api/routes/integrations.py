"""Authenticated setup and lifecycle endpoints for external MCP clients."""

import uuid

from fastapi import APIRouter, status

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.tokens import TokenError
from app.schemas.errors import ErrorResponse
from app.schemas.integrations import (
    McpIntegrationOut,
    McpTokenCreate,
    McpTokenCreated,
    McpTokenSummary,
)
from app.services import mcp_access_service

router = APIRouter(prefix="/api/integrations/mcp", tags=["integrations"])
_UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Missing or invalid token"}}


@router.get("", responses=_UNAUTHORIZED)
def integration(user: CurrentUser, settings: AppSettings) -> McpIntegrationOut:
    return McpIntegrationOut(
        server_url=settings.mcp_public_url,
        authentication="oauth2_authorization_code_pkce",
        tokens=[],
    )


@router.get("/tokens", responses=_UNAUTHORIZED)
def tokens(user: CurrentUser, db: DbSession, settings: AppSettings) -> McpIntegrationOut:
    return McpIntegrationOut(
        server_url=settings.mcp_public_url,
        authentication="oauth2_authorization_code_pkce",
        tokens=mcp_access_service.list_tokens(db, user),
    )


@router.post(
    "/tokens",
    status_code=status.HTTP_201_CREATED,
    responses={**_UNAUTHORIZED, 422: {"model": ErrorResponse}},
)
def create_token(body: McpTokenCreate, user: CurrentUser, db: DbSession) -> McpTokenCreated:
    return mcp_access_service.create_token(db, user, body.expires_in_days)


@router.delete("/tokens/{token_id}", responses={**_UNAUTHORIZED, 404: {"model": ErrorResponse}})
def revoke_token(token_id: uuid.UUID, user: CurrentUser, db: DbSession) -> McpTokenSummary:
    try:
        return mcp_access_service.revoke_token(db, user, token_id)
    except TokenError:
        from app.core.errors import AppError

        raise AppError("MCP token not found.", code="not_found", status_code=404) from None
