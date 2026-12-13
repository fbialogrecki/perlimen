from sqlalchemy import select
from sqlalchemy.orm import Session
from users.domain.identity import normalize_email, normalize_username
from users.domain.models import (
    OnboardingPreferences,
)

__all__ = [
    "normalize_email",
    "normalize_username",
    "update_onboarding_preferences",
]


def update_onboarding_preferences(
    session: Session,
    *,
    user_id: str,
    city: str | None,
    preferred_scenes: str | None,
    onboarding_skipped: bool = False,
) -> OnboardingPreferences:
    preferences = session.scalar(
        select(OnboardingPreferences).where(OnboardingPreferences.user_id == user_id)
    )
    if preferences is None:
        preferences = OnboardingPreferences(user_id=user_id)
    preferences.city = city
    preferences.preferred_scenes = preferred_scenes
    preferences.onboarding_skipped = onboarding_skipped
    session.add(preferences)
    session.commit()
    session.refresh(preferences)
    return preferences
