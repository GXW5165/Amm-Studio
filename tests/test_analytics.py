from copy import deepcopy
from pathlib import Path

import pytest

from src.analytics.impermanent_loss import impermanent_loss_amount_in_y, impermanent_loss_pct
from src.analytics.lp_metrics import compute_fee_income_per_user
from src.analytics.pnl import summarize_user_pnl
from src.analytics.record import EventRecord
from src.analytics.slippage import calculate_slippage_pct
from src.domain.pool import Pool
from src.domain.user import User
from src.simulator.engine import SimulatorEngine
from src.simulator.event import Event, EventType


def test_calculate_slippage_pct_returns_expected_value() -> None:
    slippage = calculate_slippage_pct(2.0, 1.8)
    assert slippage == 10.0


def test_impermanent_loss_pct_is_zero_when_price_unchanged() -> None:
    assert impermanent_loss_pct(1.0, 1.0) == 0.0


def test_impermanent_loss_pct_ignores_non_finite_prices() -> None:
    assert impermanent_loss_pct(float("inf"), 1.0) is None
    assert impermanent_loss_pct(1.0, float("inf")) is None


def test_impermanent_loss_amount_is_positive_loss_value() -> None:
    assert impermanent_loss_amount_in_y(2000.0, -1.0) == 20.0


def test_fee_income_uses_lp_shares_at_each_event() -> None:
    records = [
        EventRecord(
            event_id=1,
            timestamp=1,
            user_id="trader",
            event_type="swap",
            direction="y_to_x",
            fee=1.0,
            lp_total_shares=100.0,
        ),
        EventRecord(
            event_id=2,
            timestamp=2,
            user_id="bob",
            event_type="add_liquidity",
            lp_total_shares=200.0,
            lp_shares_after=100.0,
        ),
        EventRecord(
            event_id=3,
            timestamp=3,
            user_id="trader",
            event_type="swap",
            direction="y_to_x",
            fee=2.0,
            lp_total_shares=200.0,
        ),
        EventRecord(
            event_id=4,
            timestamp=4,
            user_id="protocol",
            event_type="remove_liquidity",
            lp_total_shares=100.0,
            lp_shares_after=0.0,
        ),
        EventRecord(
            event_id=5,
            timestamp=5,
            user_id="trader",
            event_type="swap",
            direction="y_to_x",
            fee=3.0,
            lp_total_shares=100.0,
        ),
    ]

    fee_income = compute_fee_income_per_user(
        records=records,
        initial_users={"protocol": User("protocol", lp_shares=100.0)},
        current_users={
            "protocol": User("protocol", lp_shares=0.0),
            "bob": User("bob", lp_shares=100.0),
        },
        pool=Pool(100.0, 100.0, 0.003, total_lp_shares=100.0),
        price_y_per_x=1.0,
    )

    assert fee_income["protocol"] == 2.0
    assert fee_income["bob"] == 4.0


def test_summarize_user_pnl_includes_lp_value() -> None:
    initial_users = {"alice": User("alice", balance_x=10.0, balance_y=10.0, lp_shares=0.0)}
    current_users = {"alice": User("alice", balance_x=5.0, balance_y=0.0, lp_shares=10.0)}
    pool = Pool(reserve_x=100.0, reserve_y=100.0, fee_rate=0.003, total_lp_shares=100.0)

    summary = summarize_user_pnl(initial_users, current_users, pool, price_y_per_x=1.0)

    assert summary["alice"].lp_position_value_in_y == 20.0
    assert summary["alice"].final_total_value_in_y == 25.0
    assert summary["alice"].total_pnl_in_y == 5.0


def test_summarize_user_pnl_counts_initial_lp_as_baseline() -> None:
    initial_pool = Pool(reserve_x=100.0, reserve_y=100.0, fee_rate=0.003, total_lp_shares=100.0)
    current_pool = Pool(reserve_x=110.0, reserve_y=100.0, fee_rate=0.003, total_lp_shares=100.0)
    initial_users = {"maker": User("maker", lp_shares=100.0)}
    current_users = {"maker": User("maker", lp_shares=100.0)}

    summary = summarize_user_pnl(
        initial_users,
        current_users,
        current_pool,
        price_y_per_x=1.0,
        initial_pool=initial_pool,
    )

    assert summary["maker"].initial_value_in_y == 200.0
    assert summary["maker"].final_total_value_in_y == 210.0
    assert summary["maker"].total_pnl_in_y == 10.0


def test_summarize_user_pnl_falls_back_when_initial_price_is_undefined() -> None:
    initial_users = {"alice": User("alice", balance_x=10.0, balance_y=0.0)}
    current_users = {"alice": User("alice", balance_x=10.0, balance_y=0.0)}
    pool = Pool(reserve_x=100.0, reserve_y=100.0, fee_rate=0.003)

    summary = summarize_user_pnl(
        initial_users,
        current_users,
        pool,
        price_y_per_x=1.0,
        initial_price_y_per_x=float("inf"),
    )

    assert summary["alice"].initial_value_at_initial_price_in_y == 10.0

def test_lp_signed_components_reconcile_after_liquidity_rotation():
    from src.application.config import load_config
    from src.application.initialization import assign_initial_lp_owner

    cfg = load_config(Path(__file__).resolve().parents[1] / "configs/liquidity_rotation_deep_pool.yaml")
    pool = Pool(cfg.initial_reserve_x, cfg.initial_reserve_y, cfg.fee_rate)
    users = assign_initial_lp_owner(cfg.users, pool, cfg.initial_lp_owner)
    result = SimulatorEngine(pool, users).run(cfg.build_events())
    price = result.pool.spot_price
    rows = result.summary.user_pnl
    assert any(row.fee_net_income_in_y > 0 and row.il_loss_in_y < -1e-9 for row in rows.values())

    def claim(pool, user):
        return user.lp_shares / pool.total_lp_shares * (pool.reserve_x * price + pool.reserve_y)

    for uid, row in rows.items():
        expected = claim(result.pool, result.users[uid]) - claim(result.initial_pool, result.initial_users[uid])
        assert row.position_pnl_in_y + row.fee_net_income_in_y + row.il_loss_in_y == pytest.approx(
            expected, abs=1e-9, rel=0)


def test_initial_lp_loss_against_holding_tokens():

    pool = Pool(100, 100, fee_rate=0, total_lp_shares=100)
    users = {"maker": User("maker", lp_shares=100), "trader": User("trader", balance_y=100)}
    result = SimulatorEngine(pool, users).run([
        Event(1, 1, EventType.SWAP, "trader", {"direction": "y_to_x", "amount_in": 100}),
    ])
    # 池从 (100, 100) 变为 (50, 200)。期末价格为 4，持币价值 500，池内价值 400。
    maker = result.summary.user_pnl["maker"]
    assert maker.il_loss_in_y == pytest.approx(-100)
    assert maker.total_pnl_in_y == pytest.approx(-100)
    assert maker.fee_net_income_in_y == 0


def test_lp_principal_and_event_fee_are_distinct():

    pool = Pool(100, 400, fee_rate=0.01, total_lp_shares=200)
    users = {"maker": User("maker", lp_shares=200), "new": User("new", balance_x=100, balance_y=400),
             "trader": User("trader", balance_x=10)}
    events = [
        Event(1, 1, EventType.ADD_LIQUIDITY, "new", {"amount_x": 100, "amount_y": 400}),
        Event(2, 2, EventType.REMOVE_LIQUIDITY, "new", {"lp_share": 100}),
        Event(3, 3, EventType.SWAP, "trader", {"direction": "x_to_y", "amount_in": 10}),
    ]
    before = SimulatorEngine(deepcopy(pool), deepcopy(users)).run(events[:2]).summary.user_pnl["new"]
    assert before.position_pnl_in_y == pytest.approx(400)
    assert before.total_pnl_in_y == pytest.approx(0)
    rows = SimulatorEngine(pool, users).run(events).summary.user_pnl
    # 10 X × 1% × 4 Y/X = 0.4 Y；兑换时两人各持有 200 和 100 份。
    assert rows["maker"].fee_net_income_in_y == pytest.approx(0.4 * 2 / 3)
    assert rows["new"].fee_net_income_in_y == pytest.approx(0.4 / 3)
