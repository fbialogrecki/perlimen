from unittest.mock import MagicMock, patch


def test_artist_refs_make_one_bounded_stable_batch_call() -> None:
    from perlimen_lite.events import MonolithEventOwner

    users = MagicMock()
    owner = MonolithEventOwner(users, MagicMock())
    ids = [f"artist-{index}" for index in range(125)]
    with patch("perlimen_lite.events.active_artist_refs", return_value=[]) as batch:
        owner.get_artist_refs([ids[0], *ids, ids[1]])
    batch.assert_called_once_with(users.return_value.__enter__.return_value, ids[:100])
