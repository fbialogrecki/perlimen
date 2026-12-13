from sqlalchemy.orm import Session
from users.domain.models import ApplicationUser
from users.domain.profiles import update_onboarding_preferences


def test_onboarding_preferences_can_be_updated(session: Session) -> None:
    user = ApplicationUser(username="user2")
    session.add(user)
    session.commit()

    preferences = update_onboarding_preferences(
        session,
        user_id=user.id,
        city="Warsaw",
        preferred_scenes="techno,ambient",
    )

    assert preferences.city == "Warsaw"
    assert preferences.preferred_scenes == "techno,ambient"
