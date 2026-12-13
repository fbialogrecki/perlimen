from perlimen_common.media_client import (
    MediaAssetRef as MediaAssetRef,
)
from perlimen_common.media_client import (
    MediaAssetValidationError as MediaAssetValidationError,
)
from perlimen_common.media_client import get_media_asset as get_media_asset
from users.settings import Settings


def validate_avatar_asset(
    settings: Settings,
    *,
    asset_id: str,
    owner_user_id: str,
    allowed_contexts: set[str],
) -> None:
    asset = get_media_asset(settings, asset_id)
    if asset.owner_user_id != owner_user_id:
        raise MediaAssetValidationError("media asset owner mismatch")
    if asset.context not in allowed_contexts:
        raise MediaAssetValidationError("media asset context mismatch")
    if asset.status != "ready":
        raise MediaAssetValidationError("media asset is not ready")
