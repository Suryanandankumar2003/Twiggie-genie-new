"""One-click demo login creates isolated, guarded accounts."""

from fastapi.testclient import TestClient

from tests.api_support import bearer, error_code


def _demo(client: TestClient, profile_id: str):
    return client.post("/api/auth/demo-login", json={"profile_id": profile_id})


def test_each_demo_profile_returns_the_normal_token_shape_and_profile(api: TestClient) -> None:
    expected = {
        "vegetarian": ("Aarav Sharma", "veg", ["peanut"], "Bengaluru", 300),
        "jain": ("Priya Jain", "jain", [], "Mumbai", 500),
        "nonvegetarian": ("Rahul Verma", "nonveg", ["shellfish"], "Delhi", 800),
    }
    for profile_id, (name, diet, allergens, city, budget) in expected.items():
        response = _demo(api, profile_id)
        assert response.status_code == 200, response.text
        body = response.json()
        assert set(body) == {"access_token", "token_type", "expires_in", "user"}
        assert body["token_type"] == "bearer"
        assert body["user"]["account_type"] == "eval"
        assert body["user"]["is_demo"] is True

        profile = api.get("/api/profile", headers=bearer(body["access_token"]))
        assert profile.status_code == 200
        profile_body = profile.json()
        assert profile_body["name"] == name
        assert profile_body["diet"] == diet
        assert profile_body["allergens"] == allergens
        assert profile_body["city"] == city
        assert profile_body["default_budget"] == budget


def test_demo_logins_are_fresh_and_isolated(api: TestClient) -> None:
    first = _demo(api, "vegetarian").json()
    second = _demo(api, "vegetarian").json()
    assert first["user"]["id"] != second["user"]["id"]
    assert first["access_token"] != second["access_token"]

    first_cart = api.get("/api/cart", headers=bearer(first["access_token"])).json()
    second_cart = api.get("/api/cart", headers=bearer(second["access_token"])).json()
    assert first_cart["id"] != second_cart["id"]
    assert first_cart["items"] == second_cart["items"] == []


def test_invalid_demo_profile_is_rejected_without_credentials(api: TestClient) -> None:
    response = api.post("/api/auth/demo-login", json={"profile_id": "registered"})
    assert response.status_code == 422
    assert error_code(response) == "validation_error"


def test_demo_login_is_rate_limited(served_catalog: dict, make_settings) -> None:
    # Kept as a separate app so the test does not consume the default limiter
    # used by other auth tests.
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(
        create_app(make_settings(demo_logins_per_minute=1)), raise_server_exceptions=False
    ) as limited:
        assert _demo(limited, "jain").status_code == 200
        blocked = _demo(limited, "jain")
        assert blocked.status_code == 429
        assert error_code(blocked) == "rate_limited"


def test_demo_agent_uses_real_catalog_without_calling_the_llm(agent) -> None:
    """The demo stream is deterministic, while its commerce calls stay real."""
    from tests.agent_support import Chat, parse_sse

    token = agent.http.post("/api/auth/demo-login", json={"profile_id": "vegetarian"}).json()[
        "access_token"
    ]
    chat = Chat(agent, token)

    response = chat.post("Find vegetarian food under ₹300")
    assert response.status_code == 200, response.text
    reply = parse_sse(response.text)
    assert reply.state == "shopping"
    assert "real matching options" in reply.text
    assert reply.tools == [("search_restaurants", None)]
    assert agent.llm.requests == []

    response = chat.post("add the first one")
    assert response.status_code == 200, response.text
    assert "cart" in parse_sse(response.text).text.lower()
    assert agent.llm.requests == []


def test_demo_agent_rejects_unsupported_requests_without_falling_back_to_ai(agent) -> None:
    from tests.agent_support import Chat, parse_sse

    token = agent.http.post("/api/auth/demo-login", json={"profile_id": "jain"}).json()[
        "access_token"
    ]
    chat = Chat(agent, token)
    response = chat.post("Write me a poem about the weather")
    assert response.status_code == 200, response.text
    assert "outside the demo's supported scenarios" in parse_sse(response.text).text
    assert agent.llm.requests == []
