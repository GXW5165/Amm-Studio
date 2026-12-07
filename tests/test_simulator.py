from pathlib import Path

from src.application.config import load_config
from src.simulator import SimulatorEngine, build_events
from src.domain.pool import Pool


def test_default_config_can_be_loaded_and_run() -> None:
    config = load_config(Path("configs/default.yaml"))
    pool = Pool(
        config.initial_reserve_x,
        config.initial_reserve_y,
        config.fee_rate,
    )
    engine = SimulatorEngine(pool, config.users)
    result = engine.run(build_events(config.events))

    assert len(result.records) == len(config.events)
    assert result.pool.total_lp_shares >= 0
    assert result.summary.total_events == len(config.events)
    assert result.summary.total_fees >= 0
    assert result.summary.impermanent_loss_pct is not None
    assert "alice" in result.summary.user_pnl



def test_reset_continues_from_previous_state_and_preserves_first_result() -> None:
    config = load_config(Path("configs/default.yaml"))
    engine = SimulatorEngine(Pool(1500, 1500, config.fee_rate), config.users)
    events = config.build_events()
    first = engine.run(events[:1])
    first_summary = first.summary
    engine.reset()
    second = engine.run(events[1:3])

    assert second.initial_pool == first.pool
    assert second.initial_users == first.users
    assert first.summary == first_summary
    assert len(first.records) == 1
    assert len(second.records) == 2
