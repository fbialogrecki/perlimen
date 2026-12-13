from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AccountErasureRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=150)

    model_config = ConfigDict(extra="forbid")


class AccountErasureResponse(BaseModel):
    status: Literal["ok"] = "ok"


class MediaDerivativeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    variant: str
    object_key: str
    content_type: str
    width: int | None
    height: int | None
    size_bytes: int | None


class MediaAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_user_id: str
    context: str
    bucket: str
    original_key: str
    content_type: str
    size_bytes: int
    checksum_sha256: str | None
    status: str
    derivatives: list[MediaDerivativeRead]


class MediaAssetValidationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_user_id: str
    context: str
    status: str
