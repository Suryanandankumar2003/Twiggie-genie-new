"""Preferences are read from real orders; current safety rules decide every suggestion.

The JSON profile field stores only opt-in settings and the last clear time. It
never stores a permission to ignore a changed diet, allergen or budget.
"""

import logging
import time
from collections import Counter
from datetime import datetime, timedelta

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import begin_change
from app.models import Order, Restaurant, User
from app.models.enums import OrderStatus
from app.schemas.catalog import DishSearchParams, LocationParams
from app.schemas.recommendation import (
    ContextRecommendationsOut,
    Favourite,
    MemoryOut,
    Recommendation,
    RecommendationsOut,
)
from app.services import catalog_service
from app.services.profile_service import default_address
from app.utils.time import to_ist, utc_now

logger = logging.getLogger(__name__)

_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
_WTTR_URL = "https://wttr.in"
# A 429 is a provider quota/concurrency decision, not a short transport
# failure. Retrying it immediately consumes more quota and cannot improve the
# user's response. 5xx/408 and transport failures get one bounded retry.
_TRANSIENT_WEATHER_STATUS = frozenset({408, 500, 502, 503, 504})


def _settings(user: User) -> dict:
    return (user.profile.preferences or {}).get("memory", {}) if user.profile else {}


def _history(session: Session, user: User) -> tuple[Counter[str], Counter[str]]:
    settings = _settings(user)
    if not settings.get("enabled", True):
        return Counter(), Counter()
    cutoff = settings.get("cleared_at")
    query = (
        select(Order)
        .where(Order.user_id == user.id, Order.status != OrderStatus.CANCELLED)
        .order_by(Order.placed_at.desc())
    )
    if cutoff:
        query = query.where(Order.placed_at > datetime.fromisoformat(cutoff))
    dishes: Counter[str] = Counter()
    cuisines: Counter[str] = Counter()
    for order in session.scalars(query):
        restaurant = session.get(Restaurant, order.restaurant_id)
        for item in order.items:
            dishes[item.dish_id] += item.quantity
            if restaurant:
                cuisines[restaurant.cuisine] += item.quantity
    return dishes, cuisines


def memory(session: Session, user: User) -> MemoryOut:
    dishes, cuisines = _history(session, user)
    names = {item.dish_id: item.dish_name for order in user.orders for item in order.items}
    return MemoryOut(
        enabled=_settings(user).get("enabled", True),
        dishes=[
            Favourite(name=names.get(code, code), times_ordered=count)
            for code, count in dishes.most_common(5)
        ],
        cuisines=[
            Favourite(name=name, times_ordered=count) for name, count in cuisines.most_common(5)
        ],
    )


def set_enabled(session: Session, user: User, enabled: bool) -> MemoryOut:
    try:
        begin_change(session)
        values = dict(user.profile.preferences or {})
        values["memory"] = {**_settings(user), "enabled": enabled}
        user.profile.preferences = values
        session.commit()
    except Exception:
        session.rollback()
        raise
    return memory(session, user)


def clear(session: Session, user: User) -> MemoryOut:
    try:
        begin_change(session)
        values = dict(user.profile.preferences or {})
        values["memory"] = {**_settings(user), "cleared_at": utc_now().isoformat()}
        user.profile.preferences = values
        session.commit()
    except Exception:
        session.rollback()
        raise
    return memory(session, user)


def recommendations(
    session: Session, user: User, settings: Settings, now: datetime
) -> RecommendationsOut:
    dishes, _ = _history(session, user)
    if not dishes:
        return RecommendationsOut(items=[], message="Order history has no remembered dishes yet.")
    items: list[Recommendation] = []
    seen_foods: set[str] = set()
    for dish_id, count in dishes.most_common(20):
        dish = catalog_service.get_dish(session, user, dish_id, LocationParams(), settings, now)
        if dish.reasons or not dish.restaurant.availability.accepting_orders:
            continue
        if user.profile.city != dish.restaurant.city or dish.total_for_one is None:
            continue
        food_key = dish.base_name.casefold().strip()
        if food_key in seen_foods:
            continue
        seen_foods.add(food_key)
        items.append(
            Recommendation(
                dish=dish, reason=f"You ordered this {count} time{'s' if count != 1 else ''}."
            )
        )
        if len(items) == 5:
            break
    return RecommendationsOut(
        items=items,
        message=None
        if items
        else "Your past dishes are unavailable under your current food rules or location.",
    )


_MEAL_WORDS = {
    "breakfast": ("idli", "dosa", "poha", "upma"),
    "lunch": ("thali", "rice", "biryani"),
    "snacks": ("samosa", "chaat", "sandwich"),
    "dinner": ("curry", "biryani", "roti"),
}


def _safe_search(
    session: Session,
    user: User,
    settings: Settings,
    now: datetime,
    words: tuple[str, ...],
    reason: str,
) -> list[Recommendation]:
    found: list[Recommendation] = []
    seen_foods: set[str] = set()
    for word in words:
        page = catalog_service.search_dishes(
            session, user, DishSearchParams(q=word, limit=5), settings, now
        )
        for dish in page.items:
            food_key = dish.base_name.casefold().strip()
            if food_key not in seen_foods:
                found.append(Recommendation(dish=dish, reason=reason))
                seen_foods.add(food_key)
                if len(found) == 5:
                    return found
    return found


def time_recommendations(
    session: Session, user: User, settings: Settings, now: datetime
) -> ContextRecommendationsOut:
    hour = to_ist(now).hour
    meal = (
        "breakfast"
        if 5 <= hour < 11
        else "lunch"
        if 11 <= hour < 16
        else "snacks"
        if 16 <= hour < 19
        else "dinner"
    )
    items = _safe_search(
        session, user, settings, now, _MEAL_WORDS[meal], f"Available for {meal} now."
    )
    return ContextRecommendationsOut(
        context=meal,
        items=items,
        message=None if items else f"No safe {meal} dishes are available in your city right now.",
    )


def weather_recommendations(
    session: Session,
    user: User,
    settings: Settings,
    now: datetime,
    http_client: httpx2.Client | None = None,
) -> ContextRecommendationsOut:
    if settings.weather_provider == "disabled":
        return ContextRecommendationsOut(
            context="unavailable", items=[], message="Weather suggestions are disabled."
        )
    address = default_address(user)
    if address is None:
        return ContextRecommendationsOut(
            context="unavailable",
            items=[],
            message="Set a delivery address for local weather suggestions.",
        )

    params = {
        "latitude": address.lat,
        "longitude": address.lng,
        "current": "temperature_2m,precipitation,weather_code",
        "timezone": "Asia/Kolkata",
    }
    response_status: int | None = None
    provider_reason: str | None = None
    try:
        if http_client is None:
            with httpx2.Client(timeout=settings.weather_timeout_seconds) as client:
                temperature, rain, observed, source = _fetch_weather(
                    client, params, address.lat, address.lng, settings, now
                )
        else:
            temperature, rain, observed, source = _fetch_weather(
                http_client, params, address.lat, address.lng, settings, now
            )
        if not (-50 <= temperature <= 60 and 0 <= rain <= 500):
            raise ValueError("Invalid weather values")
        observed_time = datetime.fromisoformat(observed)
        # Open-Meteo returns a local wall-clock timestamp when timezone=IST is
        # requested. Treat a timestamp without an offset as IST, but preserve
        # an offset if the provider includes one. Compare in one timezone so a
        # UTC Render process cannot accidentally reject valid IST data.
        if observed_time.tzinfo is None:
            observed_time = observed_time.replace(tzinfo=to_ist(now).tzinfo)
        observed_time = observed_time.astimezone(to_ist(now).tzinfo)
        now_ist = to_ist(now)
        if not -timedelta(minutes=15) <= now_ist - observed_time <= timedelta(hours=2):
            raise ValueError("Stale weather values")
    except (httpx2.HTTPError, KeyError, ValueError, TypeError, IndexError) as exc:
        logger.warning(
            "weather recommendation unavailable",
            extra={
                "provider": settings.weather_provider,
                "status_code": response_status,
                "provider_reason": provider_reason,
                "error_type": type(exc).__name__,
                "timeout_seconds": settings.weather_timeout_seconds,
                "max_retries": settings.weather_max_retries,
            },
            exc_info=logger.isEnabledFor(logging.DEBUG),
        )
        return ContextRecommendationsOut(
            context="unavailable", items=[], message="Live weather is unavailable right now."
        )
    context = (
        "rainy"
        if rain > 0
        else "hot"
        if temperature >= 30
        else "cool"
        if temperature <= 18
        else "mild"
    )
    words = (
        ("soup", "chai")
        if context in ("rainy", "cool")
        else ("lassi", "salad")
        if context == "hot"
        else ("chaat", "sandwich")
    )
    items = _safe_search(
        session, user, settings, now, words, f"Suggested for {context} weather reported locally."
    )
    return ContextRecommendationsOut(
        context=context,
        observed_at=observed,
        source=source,
        items=items,
        message=None if items else "No safe matching dishes are available right now.",
    )


def _fetch_weather(
    client: httpx2.Client,
    params: dict[str, object],
    latitude: float,
    longitude: float,
    settings: Settings,
    now: datetime,
) -> tuple[float, float, str, str]:
    """Fetch real conditions, falling back when Open-Meteo rate-limits us."""
    try:
        response = _get_weather(client, params, settings)
        response.raise_for_status()
        current = response.json()["current"]
        return (
            float(current["temperature_2m"]),
            float(current["precipitation"]),
            str(current["time"]),
            "Open-Meteo",
        )
    except (httpx2.HTTPError, KeyError, ValueError, TypeError, IndexError):
        if settings.weather_fallback_provider != "wttr_in":
            raise
        response = client.get(
            f"{_WTTR_URL}/{latitude},{longitude}",
            params={"format": "j1"},
        )
        response.raise_for_status()
        current = response.json()["current_condition"][0]
        observed = datetime.strptime(str(current["localObsDateTime"]), "%Y-%m-%d %I:%M %p").replace(
            tzinfo=to_ist(now).tzinfo
        )
        return (
            float(current["temp_C"]),
            float(current["precipMM"]),
            observed.isoformat(),
            "wttr.in",
        )


def _get_weather(
    client: httpx2.Client,
    params: dict[str, object],
    settings: Settings,
) -> httpx2.Response:
    """Fetch weather with a small retry budget for transient failures only."""
    attempts = settings.weather_max_retries + 1
    for attempt in range(attempts):
        try:
            response = client.get(_WEATHER_URL, params=params)
        except httpx2.HTTPError as exc:
            if attempt + 1 >= attempts:
                raise
            logger.info(
                "retrying weather provider request",
                extra={"attempt": attempt + 1, "reason": type(exc).__name__},
            )
            time.sleep(min(0.25 * (2**attempt), 1.0))
            continue
        if response.status_code not in _TRANSIENT_WEATHER_STATUS or attempt + 1 >= attempts:
            return response
        logger.info(
            "retrying weather provider response",
            extra={"attempt": attempt + 1, "status_code": response.status_code},
        )
        time.sleep(min(0.25 * (2**attempt), 1.0))
    raise RuntimeError("weather retry loop ended unexpectedly")


def _weather_provider_reason(response: httpx2.Response) -> str | None:
    """Extract only the provider's short reason, never its URL or body dump."""
    try:
        reason = response.json().get("reason")
    except (ValueError, TypeError, AttributeError):
        return None
    return str(reason)[:200] if reason is not None else None
