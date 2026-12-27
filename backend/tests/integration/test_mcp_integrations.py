"""Dedicated external MCP token lifecycle and isolation tests."""

import asyncio
import uuid

import httpx2
from sqlalchemy import update

from app.models import McpAccessToken
from app.utils.time import utc_now
from tests.api_support import bearer
from tests.cart_support import MASALA_DOSA, shopper
from tests.mcp_support import McpUser, connect, raw_post, rpc


def _create_token(rest: httpx2.Client, jwt: str) -> dict:
    response = rest.post(
        "/api/integrations/mcp/tokens",
        headers=bearer(jwt),
        json={"expires_in_days": 30},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_dedicated_token_connects_over_real_streamable_http_and_can_be_revoked(
    mcp_url: str, rest: httpx2.Client
) -> None:
    jwt = shopper(rest)
    created = _create_token(rest, jwt)
    assert created["token"].startswith("tg_mcp_")
    assert created["status"] == "active"

    listed = rest.get("/api/integrations/mcp/tokens", headers=bearer(jwt)).json()
    assert listed["server_url"].endswith("/mcp")
    assert created["token"] not in str(listed)
    assert listed["tokens"][0]["id"] == created["id"]

    user = McpUser(mcp_url, created["token"])

    async def discover() -> list[str]:
        async with connect(user.url, user.token) as client:
            return [tool.name for tool in (await client.list_tools()).tools]

    assert "search_restaurants" in asyncio.run(discover())
    response = rest.delete(f"/api/integrations/mcp/tokens/{created['id']}", headers=bearer(jwt))
    assert response.status_code == 200
    assert raw_post(mcp_url, rpc("tools/list"), bearer(created["token"])).status_code == 401


def test_mcp_tokens_are_isolated_to_their_owner(mcp_url: str, rest: httpx2.Client) -> None:
    first_jwt = shopper(rest)
    second_jwt = shopper(rest)
    first = _create_token(rest, first_jwt)
    second = _create_token(rest, second_jwt)

    first_list = rest.get("/api/integrations/mcp/tokens", headers=bearer(first_jwt)).json()
    assert {item["id"] for item in first_list["tokens"]} == {first["id"]}
    assert (
        rest.delete(
            f"/api/integrations/mcp/tokens/{second['id']}", headers=bearer(first_jwt)
        ).status_code
        == 404
    )

    first_user = McpUser(mcp_url, first["token"])
    second_user = McpUser(mcp_url, second["token"])
    first_user.ok("add_to_cart", dish_id=MASALA_DOSA)
    assert second_user.ok("view_cart")["items"] == []


def test_expired_and_invalid_dedicated_tokens_are_rejected(
    mcp_url: str, rest: httpx2.Client, migrated_engine
) -> None:
    jwt = shopper(rest)
    created = _create_token(rest, jwt)
    with migrated_engine.begin() as connection:
        connection.execute(
            update(McpAccessToken)
            .where(McpAccessToken.id == uuid.UUID(created["id"]))
            .values(expires_at=utc_now())
        )
    assert raw_post(mcp_url, rpc("tools/list"), bearer(created["token"])).status_code == 401
    assert (
        raw_post(mcp_url, rpc("tools/list"), bearer("tg_mcp_not-a-real-token")).status_code == 401
    )
