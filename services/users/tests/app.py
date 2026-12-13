from fastapi import FastAPI
from users.api.routes import (
    SessionAuthenticationError,
    router,
    session_authentication_error,
)

app = FastAPI()
app.include_router(router)
app.add_exception_handler(SessionAuthenticationError, session_authentication_error)
