from fastapi import Header, HTTPException, status


def require_user_id(
    x_perlimen_user_id: str | None = Header(default=None, alias="X-Threshold-User-Id"),
) -> str:
    if not x_perlimen_user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing user id")
    return x_perlimen_user_id
