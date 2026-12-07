import pytest

from src.application.initialization import assign_initial_lp_owner
from src.domain.pool import Pool
from src.domain.user import User


def test_assign_initial_lp_owner_is_public_helper() -> None:
    pool = Pool(1000.0, 1000.0, 0.003)
    users = {"alice": User("alice", lp_shares=100.0)}

    prepared = assign_initial_lp_owner(users, pool, "protocol")

    assert prepared["alice"].lp_shares == 100.0
    assert prepared["protocol"].lp_shares == 900.0
    assert "protocol" not in users


def test_assign_initial_lp_owner_rejects_blank_owner_when_remainder_exists() -> None:
    pool = Pool(1000.0, 1000.0, 0.003)

    with pytest.raises(ValueError, match="initial_lp_owner"):
        assign_initial_lp_owner({}, pool, "")
