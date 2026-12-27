"""End-to-end tests for the MCP OAuth authorization-code flow."""

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlparse

import httpx2
import pytest
from sqlalchemy import select, update

from app.db.session import session_scope
from app.models import OAuthToken
from app.utils.time import utc_now
from tests.api_support import bearer, register_token
from tests.cart_support import MASALA_DOSA, shopper
from tests.mcp_support import McpUser, raw_post, rpc


def _challenge(verifier: str) -> str:
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )


def _form(client: httpx2.Client, path: str, values: dict[str, str]) -> httpx2.Response:
    return client.post(
        path,
        content=urlencode(values),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


def _register(
    rest: httpx2.Client, redirect_uri: str, scope: str = "commerce:read commerce:write"
) -> dict:
    response = rest.post(
        "/register",
        json={
            "client_name": "Test Codex",
            "redirect_uris": [redirect_uri],
            "scope": scope,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_oauth_discovery_is_published_for_mcp(settings, client) -> None:
    metadata = client.get("/.well-known/oauth-authorization-server")
    resource = client.get("/.well-known/oauth-protected-resource/mcp")
    assert metadata.status_code == 200
    assert metadata.json()["authorization_endpoint"].endswith("/authorize")
    assert metadata.json()["code_challenge_methods_supported"] == ["S256"]
    assert resource.status_code == 200
    assert resource.json()["resource"] == settings.mcp_public_url
    assert resource.json()["authorization_servers"] == [metadata.json()["issuer"]]
    origin = settings.cors_origins[0]
    unauthorized = client.get("/mcp", headers={"Origin": origin})
    assert unauthorized.status_code == 401
    assert "/.well-known/oauth-protected-resource/mcp" in unauthorized.headers["www-authenticate"]
    assert "WWW-Authenticate" in unauthorized.headers["access-control-expose-headers"]
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "DELETE",
        "Access-Control-Request-Headers": "authorization,content-type",
    }
    approved = client.options("/api/oauth/apps/example", headers=headers)
    assert approved.status_code == 200
    assert approved.headers["access-control-allow-origin"] == origin
    denied = client.options(
        "/api/oauth/apps/example", headers={**headers, "Origin": "https://other.example"}
    )
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers


def test_oauth_pkce_user_isolation_scopes_refresh_and_revoke(
    mcp_url: str, rest: httpx2.Client
) -> None:
    jwt = shopper(rest)
    client = _register(rest, "http://127.0.0.1:43123/callback")
    verifier = "v" * 64
    response = rest.get(
        "/authorize",
        params={
            "client_id": client["client_id"],
            "redirect_uri": "http://127.0.0.1:43123/callback",
            "response_type": "code",
            "code_challenge": _challenge(verifier),
            "code_challenge_method": "S256",
            "scope": "commerce:read commerce:write",
            "state": "state-123",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    request_id = parse_qs(urlparse(response.headers["location"]).query)["request_id"][0]

    details = rest.get(f"/api/oauth/consent/{request_id}", headers=bearer(jwt))
    assert details.status_code == 200
    assert details.json()["scopes"] == ["commerce:read", "commerce:write"]
    approved = rest.post(f"/api/oauth/consent/{request_id}/approve", headers=bearer(jwt))
    assert approved.status_code == 200
    callback = urlparse(approved.json()["redirect_url"])
    assert parse_qs(callback.query)["state"] == ["state-123"]

    exchanged = _form(
        rest,
        "/token",
        {
            "grant_type": "authorization_code",
            "client_id": client["client_id"],
            "code": parse_qs(callback.query)["code"][0],
            "redirect_uri": "http://127.0.0.1:43123/callback",
            "code_verifier": verifier,
        },
    )
    assert exchanged.status_code == 200, exchanged.text
    tokens = exchanged.json()
    oauth_user = McpUser(mcp_url, tokens["access_token"])
    assert oauth_user.ok("view_cart")["items"] == []
    assert oauth_user.ok("add_to_cart", dish_id=MASALA_DOSA)["items"]

    refreshed = _form(
        rest,
        "/token",
        {
            "grant_type": "refresh_token",
            "client_id": client["client_id"],
            "refresh_token": tokens["refresh_token"],
        },
    )
    assert refreshed.status_code == 200
    old_refresh = _form(
        rest,
        "/token",
        {
            "grant_type": "refresh_token",
            "client_id": client["client_id"],
            "refresh_token": tokens["refresh_token"],
        },
    )
    assert old_refresh.status_code == 400
    assert _form(rest, "/token", _refresh_form(client, refreshed.json())).status_code == 400

    apps = rest.get("/api/oauth/apps", headers=bearer(jwt))
    assert apps.status_code == 200
    assert apps.json()[0]["client_name"] == "Test Codex"
    revoked = rest.delete(f"/api/oauth/apps/{client['client_id']}", headers=bearer(jwt))
    assert revoked.status_code == 204
    assert (
        raw_post(mcp_url, rpc("tools/list"), bearer(refreshed.json()["access_token"])).status_code
        == 401
    )


def test_oauth_rejects_bad_redirect_and_bad_pkce(mcp_url: str, rest: httpx2.Client) -> None:
    client = _register(rest, "http://127.0.0.1:43124/callback")
    bad_redirect = rest.get(
        "/authorize",
        params={
            "client_id": client["client_id"],
            "redirect_uri": "http://127.0.0.1:43124/other",
            "response_type": "code",
            "code_challenge": "x" * 64,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert bad_redirect.status_code == 400
    assert bad_redirect.json()["error"] == "invalid_redirect_uri"


CALLBACK = "http://127.0.0.1:42190/callback"
VERIFIER = "a" * 64


def _params(client, **changes):
    return {
        "client_id": client["client_id"],
        "response_type": "code",
        "redirect_uri": CALLBACK,
        "code_challenge_method": "S256",
        "code_challenge": _challenge(VERIFIER),
        "state": "state-opaque",
        **changes,
    }


def _approval(rest, client, jwt, **changes):
    response = rest.get("/authorize", params=_params(client, **changes), follow_redirects=False)
    assert response.status_code == 303
    rid = parse_qs(urlparse(response.headers["location"]).query)["request_id"][0]
    path = f"/api/oauth/consent/{rid}"
    details = rest.get(path, headers=bearer(jwt))
    assert details.status_code == 200
    assert details.headers["cache-control"] == "no-store"
    return path


def _code_form(rest, client, jwt, **changes):
    path = _approval(rest, client, jwt, **changes)
    approval = rest.post(path + "/approve", headers=bearer(jwt))
    assert approval.status_code == 200
    callback = parse_qs(urlparse(approval.json()["redirect_url"]).query)
    assert callback["iss"] == [rest.get("/.well-known/oauth-authorization-server").json()["issuer"]]
    return {
        "client_id": client["client_id"],
        "grant_type": "authorization_code",
        "redirect_uri": CALLBACK,
        "code_verifier": VERIFIER,
        "code": callback["code"][0],
    }


def _refresh_form(client, credentials):
    return {
        "client_id": client["client_id"],
        "grant_type": "refresh_token",
        "refresh_token": credentials["refresh_token"],
    }


def _exchange(rest, form):
    response = _form(rest, "/token", form)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def _assert_rejected(mcp_url, tokens):
    assert raw_post(mcp_url, rpc("tools/list"), bearer(tokens["access_token"])).status_code == 401


def test_registered_accounts_scopes_isolation_and_dashboard_revocation(rest, mcp_url):
    a, b = (register_token(rest, city="Bengaluru", default_budget=n) for n in (1300, 1700))
    client = _register(rest, CALLBACK)
    path = _approval(rest, client, a)
    assert rest.get(path).status_code == 401
    assert rest.get(path, headers=bearer(b)).status_code == 403
    assert rest.post(path + "/approve", headers=bearer(b)).status_code == 403
    deny = rest.post(path + "/deny", headers=bearer(a))
    assert "error=access_denied" in deny.json()["redirect_url"]
    assert rest.post(path + "/approve", headers=bearer(a)).status_code == 400
    assert rest.get("/api/oauth/apps", headers=bearer(a)).json() == []
    ta = _exchange(rest, _code_form(rest, client, a))
    app = "/api/oauth/apps/" + client["client_id"]
    assert rest.get("/api/oauth/apps", headers=bearer(b)).json() == []
    assert rest.delete(app, headers=bearer(b)).status_code == 404
    tb = _exchange(rest, _code_form(rest, client, b, scope="commerce:read"))
    ua, ub = (McpUser(mcp_url, t["access_token"]) for t in (ta, tb))
    assert ua.ok("view_cart")["budget"]["limit"] == 1300
    assert ub.ok("view_cart")["budget"]["limit"] == 1700
    assert ub.refused("clear_cart").code == "insufficient_scope"
    assert ub.refused("preview_order").code == "insufficient_scope"
    assert (
        _form(rest, "/token", {**_refresh_form(client, tb), "scope": "commerce:write"}).json()[
            "error"
        ]
        == "invalid_scope"
    )
    assert rest.delete(app, headers=bearer(a)).status_code == 204
    _assert_rejected(mcp_url, ta)
    assert _form(rest, "/token", _refresh_form(client, ta)).status_code == 400
    assert ub.ok("view_cart")["budget"]["limit"] == 1700
    assert rest.get("/api/oauth/apps", headers=bearer(b)).json()[0]["status"] == "active"


def test_wrong_target_pkce_and_duplicate_requests(rest, mcp_url):
    jwt = shopper(rest)
    client = _register(rest, CALLBACK)
    for changes in (
        {"response_type": "token"},
        {"code_challenge_method": "plain"},
        {"code_challenge": "!" * 43},
        {"scope": "unsupported"},
        {"resource": "https://other.example/mcp"},
    ):
        assert (
            rest.get(
                "/authorize", params=_params(client, **changes), follow_redirects=False
            ).status_code
            == 400
        )
    repeat = urlencode(_params(client)) + "&client_id=other"
    assert rest.get("/authorize?" + repeat, follow_redirects=False).status_code == 400
    code = _code_form(rest, client, jwt)
    for changes in (
        {"resource": "https://other.example/mcp"},
        {"redirect_uri": CALLBACK + "/extra"},
        {"code_verifier": "b" * 64},
        {"code_verifier": "a" * 42},
        {"client_id": "unrelated"},
    ):
        assert _form(rest, "/token", {**code, **changes}).status_code == 400
    token = _exchange(rest, code)
    assert _form(rest, "/token", code).status_code == 400
    assert (
        _form(
            rest,
            "/token",
            {**_refresh_form(client, token), "resource": "https://other.example/mcp"},
        ).status_code
        == 400
    )
    assert (
        _form(rest, "/revoke", {"client_id": "another", "token": token["access_token"]}).status_code
        == 200
    )
    assert McpUser(mcp_url, token["access_token"]).ok("view_cart")["items"] == []
    assert (
        _form(
            rest, "/revoke", {"client_id": client["client_id"], "token": token["refresh_token"]}
        ).status_code
        == 200
    )
    _assert_rejected(mcp_url, token)
    assert _form(rest, "/token", _refresh_form(client, token)).status_code == 400


def test_invalid_redirect_registration(rest):
    for uri in (
        "http://example.com/cb",
        "https://user@host/cb",
        "https://host/#frag",
        "https://host:99999/cb",
        "https://host/cb?code=bad",
        "https://host\\@somewhere/cb",
        "https://*.example.com/cb",
        "https://host/cb\n",
    ):
        assert rest.post("/register", json={"redirect_uris": [uri]}).status_code == 400
    assert _register(rest, "http://[::1]:2345/cb")["client_id"]


def test_rotated_tokens_are_bound_to_grant_and_expire(rest, mcp_url):
    jwt = shopper(rest)
    client = _register(rest, CALLBACK)
    tokens = _exchange(rest, _code_form(rest, client, jwt))
    with session_scope() as session:
        row = session.scalar(select(OAuthToken).where(OAuthToken.client_id == client["client_id"]))
        assert row.access_token_hash == hashlib.sha256(tokens["access_token"].encode()).hexdigest()
        assert (
            row.refresh_token_hash == hashlib.sha256(tokens["refresh_token"].encode()).hexdigest()
        )
        row.access_expires_at = utc_now() - timedelta(seconds=1)
        session.commit()
    _assert_rejected(mcp_url, tokens)
    rotated = _exchange(rest, _refresh_form(client, tokens))
    assert rotated["refresh_token"] != tokens["refresh_token"]
    with session_scope() as session:
        session.execute(
            update(OAuthToken)
            .where(OAuthToken.client_id == client["client_id"])
            .values(refresh_expires_at=utc_now() - timedelta(seconds=1))
        )
        session.commit()
    assert _form(rest, "/token", _refresh_form(client, rotated)).status_code == 400


def test_pending_code_revocation_and_narrower_reauthorization(rest, mcp_url):
    jwt = shopper(rest)
    client = _register(rest, CALLBACK)
    code = _code_form(rest, client, jwt)
    assert rest.get("/api/oauth/apps", headers=bearer(jwt)).json()[0]["status"] == "pending"
    assert (
        rest.delete("/api/oauth/apps/" + client["client_id"], headers=bearer(jwt)).status_code
        == 204
    )
    assert _form(rest, "/token", code).status_code == 400
    first = _exchange(rest, _code_form(rest, client, jwt))
    second = _exchange(rest, _code_form(rest, client, jwt, scope="commerce:read"))
    _assert_rejected(mcp_url, first)
    assert _form(rest, "/token", _refresh_form(client, first)).status_code == 400
    assert (
        McpUser(mcp_url, second["access_token"]).refused("clear_cart").code == "insufficient_scope"
    )


@pytest.mark.parametrize("rotate", [False, True])
def test_simultaneous_one_time_exchange(rest, mcp_url, rotate):
    jwt = shopper(rest)
    client = _register(rest, CALLBACK)
    form = _code_form(rest, client, jwt)
    if rotate:
        form = _refresh_form(client, _exchange(rest, form))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _form(rest, "/token", form), range(2)))
    assert sorted(r.status_code for r in results) == [200, 400]
    if rotate:
        _assert_rejected(mcp_url, next(r.json() for r in results if r.status_code == 200))
