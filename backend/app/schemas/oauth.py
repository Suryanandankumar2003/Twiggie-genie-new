"""OAuth wire schemas used by the consent UI and connected-app settings."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class OAuthConsentOut(BaseModel):
    request_id: str
    client_name: str
    redirect_origin: str
    account_email: str | None
    scopes: list[str]
    expires_at: datetime


class OAuthConsentResult(BaseModel):
    redirect_url: str


class ConnectedApplicationOut(BaseModel):
    client_id: str
    client_name: str
    scopes: list[str]
    connected_at: datetime
    last_activity_at: datetime | None
    revoked: bool
    status: Literal["active", "revoked", "pending", "inactive"]


class OAuthClientRegistration(BaseModel):
    client_name: str = Field(default="MCP client", min_length=1, max_length=120)
    redirect_uris: list[str] = Field(min_length=1, max_length=10)
    grant_types: list[str] = Field(default=["authorization_code", "refresh_token"])
    response_types: list[str] = Field(default=["code"])
    token_endpoint_auth_method: str = "none"  # noqa: S105
    scope: str | None = None


class OAuthClientRegistrationOut(BaseModel):
    client_id: str
    client_name: str
    redirect_uris: list[str]
    grant_types: list[str]
    response_types: list[str]
    token_endpoint_auth_method: str
    scope: str
