"""Schemas for user-managed external AI integrations."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class McpTokenSummary(BaseModel):
    id: uuid.UUID
    token_hint: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    status: Literal["active", "expired", "revoked"]


class McpTokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_in_days: int = Field(default=30, ge=1, le=90)


class McpTokenCreated(McpTokenSummary):
    token: str


class McpIntegrationOut(BaseModel):
    server_url: str
    authentication: Literal["oauth2_authorization_code_pkce", "bearer_header"]
    one_click_supported: bool = False
    tokens: list[McpTokenSummary]
