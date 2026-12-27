"""OAuth discovery, authorization and connected-application routes."""

from urllib.parse import parse_qsl, urlencode

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from mcp.server.auth.handlers.authorize import AuthorizationRequest
from mcp.server.auth.handlers.token import AuthorizationCodeRequest, RefreshTokenRequest
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.deps import AppSettings, ClientIp, CurrentUser, DbSession, Limiters
from app.schemas.oauth import (
    ConnectedApplicationOut,
    OAuthClientRegistration,
    OAuthConsentOut,
    OAuthConsentResult,
)
from app.services import oauth_service

router = APIRouter(tags=["oauth"])


def _oauth_error(error: str, description: str, status_code: int = 400) -> JSONResponse:
    return JSONResponse(
        {"error": error, "error_description": description},
        status_code=status_code,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


def _parameters(body: bytes) -> dict[str, str]:
    try:
        pairs = parse_qsl(body.decode(), keep_blank_values=True, errors="strict", max_num_fields=40)
    except ValueError:
        raise oauth_service.OAuthProtocolError("invalid_request", "Malformed parameters.") from None
    if len(dict(pairs)) != len(pairs) or any("\x00" in k + v for k, v in pairs):
        raise oauth_service.OAuthProtocolError("invalid_request", "Invalid or repeated parameters.")
    return dict(pairs)


async def _form(request: Request) -> dict[str, str]:
    if (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
        != "application/x-www-form-urlencoded"
    ):
        raise oauth_service.OAuthProtocolError(
            "invalid_request", "Expected a form-encoded request."
        )
    form = _parameters(await request.body())
    if not form.get("client_id") or "authorization" in request.headers or form.get("client_secret"):
        raise oauth_service.OAuthProtocolError("invalid_client", "A public client_id is required.")
    return form


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
def authorization_server_metadata(settings: AppSettings) -> dict[str, object]:
    issuer = oauth_service.oauth_issuer(settings)
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/authorize",
        "token_endpoint": f"{issuer}/token",
        "registration_endpoint": f"{issuer}/register",
        "revocation_endpoint": f"{issuer}/revoke",
        "response_types_supported": ["code"],
        "authorization_response_iss_parameter_supported": True,
        "revocation_endpoint_auth_methods_supported": ["none"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": ["none"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": list(oauth_service.SCOPES),
    }


@router.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
def protected_resource_metadata(settings: AppSettings) -> dict[str, object]:
    return {
        "resource": oauth_service.resource_url(settings),
        "authorization_servers": [oauth_service.oauth_issuer(settings)],
        "scopes_supported": list(oauth_service.SCOPES),
        "resource_name": "Twiggy Genie food ordering",
        "bearer_methods_supported": ["header"],
    }


@router.post("/register", include_in_schema=False)
async def register(
    request: Request, db: DbSession, limiters: Limiters, client_ip: ClientIp
) -> JSONResponse:
    limiters.oauth_requests.hit(("register", client_ip))
    try:
        raw = await request.body()
        if (
            len(raw) > 32768
            or request.headers.get("content-type", "").partition(";")[0].lower()
            != "application/json"
        ):
            return _oauth_error("invalid_client_metadata", "Expected a JSON client registration.")
        body = OAuthClientRegistration.model_validate_json(raw)
        return JSONResponse(
            await run_in_threadpool(oauth_service.register_client, db, body),
            status_code=201,
            headers={"Cache-Control": "no-store"},
        )
    except oauth_service.OAuthProtocolError as exc:
        return _oauth_error(exc.oauth_error, exc.message)
    except ValidationError:
        return _oauth_error("invalid_client_metadata", "The client registration is invalid.")


@router.get("/authorize", include_in_schema=False)
def authorize(
    request: Request, db: DbSession, settings: AppSettings, limiters: Limiters, client_ip: ClientIp
):
    limiters.oauth_requests.hit(("authorize", client_ip))
    try:
        query = _parameters(request.scope["query_string"])
        if query.get("response_type") != "code":
            return _oauth_error(
                "unsupported_response_type", "Only authorization codes are supported."
            )
        AuthorizationRequest.model_validate(query)
        request_id = oauth_service.create_authorization_request(
            db,
            settings,
            client_id=query.get("client_id", ""),
            redirect_uri=query.get("redirect_uri", ""),
            state=query.get("state"),
            code_challenge=query.get("code_challenge", ""),
            code_challenge_method=query.get("code_challenge_method", ""),
            scope=query.get("scope"),
            resource=query.get("resource"),
        )
    except ValidationError:
        return _oauth_error("invalid_request", "Invalid authorization parameters.")
    except oauth_service.OAuthProtocolError as exc:
        return _oauth_error(exc.oauth_error, exc.message)
    consent_url = (
        f"{settings.frontend_url.rstrip('/')}/oauth/consent?{urlencode({'request_id': request_id})}"
    )
    return RedirectResponse(
        consent_url,
        status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/token", include_in_schema=False)
async def token(request: Request, db: DbSession, settings: AppSettings):
    try:
        form = await _form(request)
        oauth_service.validate_resource(settings, form.get("resource"))
        grant_type = form.get("grant_type", "")
        client_id = form["client_id"]
        if grant_type == "authorization_code":
            AuthorizationCodeRequest.model_validate(form)
            result = await run_in_threadpool(
                oauth_service.exchange_code,
                db,
                settings,
                client_id=client_id,
                code=form.get("code", ""),
                redirect_uri=form.get("redirect_uri", ""),
                verifier=form.get("code_verifier", ""),
            )
        elif grant_type == "refresh_token":
            RefreshTokenRequest.model_validate(form)
            result = await run_in_threadpool(
                oauth_service.refresh,
                db,
                settings,
                client_id=client_id,
                refresh_token=form.get("refresh_token", ""),
                scope=form.get("scope"),
            )
        else:
            raise oauth_service.OAuthProtocolError(
                "unsupported_grant_type", "Only authorization_code and refresh_token are supported."
            )
        return JSONResponse(result, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})
    except ValidationError:
        return _oauth_error("invalid_request", "Invalid token parameters.")
    except oauth_service.OAuthProtocolError as exc:
        return _oauth_error(exc.oauth_error, exc.message)


@router.post("/revoke", include_in_schema=False)
async def revoke(request: Request, db: DbSession):
    try:
        form = await _form(request)
    except oauth_service.OAuthProtocolError as exc:
        return _oauth_error(exc.oauth_error, exc.message)
    if not form.get("token"):
        return _oauth_error("invalid_request", "A token is required.")
    await run_in_threadpool(oauth_service.revoke, db, form["token"], form["client_id"])
    return Response(status_code=200, headers={"Cache-Control": "no-store"})


@router.get("/api/oauth/consent/{request_id}", response_model=OAuthConsentOut)
def consent(request_id: str, user: CurrentUser, db: DbSession) -> dict[str, object]:
    return oauth_service.consent_details(db, request_id, user)


@router.post("/api/oauth/consent/{request_id}/approve", response_model=OAuthConsentResult)
def approve(request_id: str, user: CurrentUser, db: DbSession) -> dict[str, str]:
    return {"redirect_url": oauth_service.complete_authorization(db, request_id, user, True)}


@router.post("/api/oauth/consent/{request_id}/deny", response_model=OAuthConsentResult)
def deny(request_id: str, user: CurrentUser, db: DbSession) -> dict[str, str]:
    return {"redirect_url": oauth_service.complete_authorization(db, request_id, user, False)}


@router.get("/api/oauth/apps", response_model=list[ConnectedApplicationOut])
def connected_apps(user: CurrentUser, db: DbSession):
    return oauth_service.connected_apps(db, user)


@router.delete("/api/oauth/apps/{client_id}", status_code=204)
def revoke_app(client_id: str, user: CurrentUser, db: DbSession) -> Response:
    oauth_service.revoke_app(db, user, client_id)
    return Response(status_code=204)
