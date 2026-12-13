"""Keep synthetic tests isolated from the production mail transport."""

from users.settings import Settings


def validate_smtp(settings: Settings) -> None:
    if not settings.smtp_enabled:
        return
    if settings.environment == "production":
        if (
            settings.web_host == "perlimen.com"
            and settings.smtp_host == "smtp.resend.com"
            and settings.smtp_port == 587
            and settings.smtp_security == "starttls"
            and settings.smtp_username == "resend"
            and settings.smtp_from == "no-reply@perlimen.com"
            and settings.smtp_password
            and settings.smtp_password.startswith("re_")
            and not settings.auth_dev_expose_tokens
            and settings.auth_cookie_secure
        ):
            return
        raise ValueError("Invalid public Resend SMTP configuration")
    if settings.smtp_host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Test SMTP requires an isolated local sender")
