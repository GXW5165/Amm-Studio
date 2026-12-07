import pytest

from src.domain.pool import Pool
from src.domain.user import User
from src.simulator import SimulatorEngine, build_events


def test_engine_processes_liquidity_events() -> None:
    pool = Pool(1000.0, 1000.0, 0.003)
    users = {"alice": User("alice", balance_x=200.0, balance_y=200.0)}
    engine = SimulatorEngine(pool, users)

    events = build_events([
        {
            "timestamp": 1,
            "event_type": "add_liquidity",
            "user_id": "alice",
            "amount_x": 50.0,
            "amount_y": 50.0,
        },
        {
            "timestamp": 2,
            "event_type": "remove_liquidity",
            "user_id": "alice",
            "lp_share": 10.0,
        },
    ])

    result = engine.run(events)

    assert len(result.records) == 2
    assert result.pool.total_lp_shares >= 0
    assert result.summary.liquidity_events == 2

def test_exited_lp_keeps_earned_fee_estimate():
    pool = Pool(1000, 1000, 0.003)
    users = {
        "protocol": User("protocol", lp_shares=1000),
        "maker": User("maker", 100, 100),
        "trader": User("trader", 100, 0),
    }
    events = build_events([
        {"event_type": "add_liquidity", "user_id": "maker", "amount_x": 100, "amount_y": 100},
        {"event_type": "swap", "user_id": "trader", "amount_in": 100, "direction": "x_to_y"},
        {"event_type": "remove_liquidity", "user_id": "maker", "lp_share": 100},
    ])
    result = SimulatorEngine(pool, users).run(events)
    pnl = result.summary.user_pnl["maker"]
    assert pnl.lp_position_value_in_y == 0
    assert pnl.fee_net_income_in_y == pytest.approx(0.3 / 11)
