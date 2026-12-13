import secrets

import pytest
from perlimen_lite.smtp import validate_smtp
from users.settings import Settings


def test_resend_is_exclusive_to_the_secure_public_origin() -> None:
    public = Settings(
        environment="production",
        web_host="perlimen.com",
        smtp_host="smtp.resend.com",
        smtp_enabled=True,
        smtp_port=587,
        smtp_security="starttls",
        smtp_username="resend",
        smtp_password="re_" + secrets.token_hex(24),
        smtp_from="no-reply@perlimen.com",
        auth_cookie_secure=True,
        auth_dev_expose_tokens=False,
    )
    validate_smtp(public)
    validate_smtp(Settings(environment="local", smtp_enabled=True, smtp_host="127.0.0.1"))
    for change in (
        {"environment": "local"},
        {"smtp_host": "other.example"},
        {"smtp_password": None},
        {"smtp_security": "plaintext"},
        {"auth_dev_expose_tokens": True},
        {"web_host": "other.example"},
    ):
        with pytest.raises(ValueError):
            validate_smtp(public.model_copy(update=change))
