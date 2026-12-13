from collections.abc import Callable
from dataclasses import dataclass

from pydantic import PrivateAttr

from perlimen_common.config import ServiceSettings


class MediaAssetValidationError(Exception):
    pass


@dataclass(frozen=True)
class MediaAssetRef:
    id: str
    owner_user_id: str
    context: str
    status: str


class MediaConsumerSettings(ServiceSettings):
    _media_asset_lookup: Callable[[str], MediaAssetRef] | None = PrivateAttr(default=None)

    def use_local_media(self, lookup: Callable[[str], MediaAssetRef]) -> None:
        self._media_asset_lookup = lookup


def get_media_asset(settings: MediaConsumerSettings, asset_id: str) -> MediaAssetRef:
    if settings._media_asset_lookup is not None:
        return settings._media_asset_lookup(asset_id)
    raise MediaAssetValidationError("media validation is not configured")


def validate_media_asset(
    settings: MediaConsumerSettings, *, asset_id: str, owner_user_id: str, context: str
) -> None:
    asset = get_media_asset(settings, asset_id)
    if asset.owner_user_id != owner_user_id:
        raise MediaAssetValidationError("media asset owner mismatch")
    if asset.context != context:
        raise MediaAssetValidationError("media asset context mismatch")
    if asset.status != "ready":
        raise MediaAssetValidationError("media asset is not ready")
