"""运行已校验的实验配置，生成可保存的结果快照。"""
from dataclasses import asdict
import math

from src.analytics.pool_depth import compute_max_trade_size_for_slippage
from src.application.initialization import assign_initial_lp_owner
from src.domain.exceptions import AMMError
from src.domain.pool import Pool
from src.simulator.engine import SimulatorEngine

TIME_UNITS = {"step": 0.0, "hours": 1 / 24, "days": 1.0, "seconds": 1 / 86400}


def simulate_experiment(config, spec, params, plan_id=None):
    title, scene = spec["title"], spec["scene"]
    try:
        pool = Pool(config.initial_reserve_x * params["depth"], config.initial_reserve_y * params["depth"],
                    params["fee_pct"] / 100)
        users = assign_initial_lp_owner(config.users, pool, config.initial_lp_owner)
        result = SimulatorEngine(pool, users).run(config.build_events())
        summary = result.summarize(time_unit_in_days=TIME_UNITS[spec["time_unit"]])
    except (ValueError, AMMError, ArithmeticError) as exc:
        raise ValueError(f"此组参数无法完成实验：{exc}") from exc
    depth_at_2pct = {
        direction: compute_max_trade_size_for_slippage(result.pool, direction, 2.0)
        for direction in ("x_to_y", "y_to_x")
    }
    payload = dict(depth_at_2pct=depth_at_2pct, model_version=3, spec=spec, plan_id=plan_id, title=title, scene=scene, params=params, summary=asdict(summary),
                   records=[record.to_csv_row() for record in result.records])
    def finite(value):
        if isinstance(value, dict):
            return {k: finite(v) for k, v in value.items()}
        if isinstance(value, list):
            return [finite(item) for item in value]
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    return finite(payload)
