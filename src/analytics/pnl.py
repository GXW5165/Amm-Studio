from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from math import isfinite

from src.domain.pool import Pool
from src.domain.user import User


@dataclass
class UserPnL:
    """用户收益摘要。

    所有价值统一折算为 Token Y 计价，既包含钱包余额，也包含用户当前 LP
    份额对应的池内资产价值，便于横向比较不同用户的总收益。
    """

    user_id: str
    initial_value_in_y: float
    final_wallet_value_in_y: float
    final_total_value_in_y: float
    wallet_pnl_in_y: float
    total_pnl_in_y: float
    lp_position_value_in_y: float
    initial_value_at_initial_price_in_y: float = 0.0
    hold_value_at_final_price_in_y: float = 0.0
    lp_vs_hold_pnl_in_y: float = 0.0
    fee_gain_estimate_in_y: float = 0.0
    # ── 拆分 PnL 明细（新增字段） ──
    position_pnl_in_y: float = 0.0
    fee_net_income_in_y: float = 0.0
    il_loss_in_y: float = 0.0


def portfolio_value_in_y(user: User, price_y_per_x: float) -> float:
    """计算用户钱包资产的 Token Y 计价价值。"""
    # 统一用 Token Y 计价，便于把钱包资产、LP 仓位和手续费收益放在同一张表里比较。
    return user.balance_x * price_y_per_x + user.balance_y


def lp_position_value_in_y(pool: Pool, user: User, price_y_per_x: float) -> float:
    """计算用户 LP 仓位在当前池子和价格下的 Token Y 计价价值。"""
    if pool.total_lp_shares <= 0 or user.lp_shares <= 0:
        return 0.0
    # LP 份额不是单独资产余额，而是对当前池子 reserve_x/reserve_y 的比例索取权。
    share_ratio = user.lp_shares / pool.total_lp_shares
    amount_x = pool.reserve_x * share_ratio
    amount_y = pool.reserve_y * share_ratio
    return amount_x * price_y_per_x + amount_y


def summarize_user_pnl(
    initial_users: dict[str, User],
    current_users: dict[str, User],
    pool: Pool,
    price_y_per_x: float,
    initial_price_y_per_x: float | None = None,
    total_fees_in_y: float = 0.0,
    initial_pool: Pool | None = None,
    user_fee_income: dict[str, float] | None = None,
    user_il_loss: dict[str, float | None] | None = None,
) -> dict[str, UserPnL]:
    """按用户生成收益表。

    initial_users 和 current_users 允许用户集合不完全一致，这样协议账户、
    迁移数据或后续扩展账户来源也能正常统计；初始用户如果持有 LP 份额，
    其初始 LP 仓位也会纳入持有基准，避免把初始做市资金误算为后续收益。
    """
    summary: dict[str, UserPnL] = {}
    raw_initial_price = price_y_per_x if initial_price_y_per_x is None else initial_price_y_per_x
    initial_price = raw_initial_price if isfinite(raw_initial_price) and raw_initial_price > 0 else price_y_per_x
    initial_pool_for_lp = initial_pool or pool
    user_ids = set(initial_users) | set(current_users)
    for user_id in sorted(user_ids):
        initial_user = deepcopy(initial_users.get(user_id, User(user_id=user_id)))
        current_user = deepcopy(current_users.get(user_id, User(user_id=user_id)))
        initial_wallet_at_final_price = portfolio_value_in_y(initial_user, price_y_per_x)
        initial_lp_at_final_price = lp_position_value_in_y(initial_pool_for_lp, initial_user, price_y_per_x)
        initial_value = initial_wallet_at_final_price + initial_lp_at_final_price
        initial_value_at_initial_price = (
            portfolio_value_in_y(initial_user, initial_price)
            + lp_position_value_in_y(initial_pool_for_lp, initial_user, initial_price)
        )
        hold_value_at_final_price = initial_value
        final_wallet_value = portfolio_value_in_y(current_user, price_y_per_x)
        lp_value = lp_position_value_in_y(pool, current_user, price_y_per_x)
        final_total_value = final_wallet_value + lp_value
        # 手续费实际沉淀在池子储备里，这里按期末份额粗估；此展示值不参与下方拆分。
        lp_share_ratio = current_user.lp_shares / pool.total_lp_shares if pool.total_lp_shares > 0 else 0.0
        fee_gain_estimate = total_fees_in_y * lp_share_ratio
        # ── 拆分 PnL 明细 ──
        fee_income_val = (user_fee_income or {}).get(user_id, 0.0)
        il_loss_val = (user_il_loss or {}).get(user_id, None)
        # 输入的 IL 是损失金额，拆分表以负数表示损失贡献；手续费收入按事件份额计算。
        il_contribution = -(il_loss_val or 0.0)
        # 两端均按期末价格估值。仓位变动含净增减流动性，剩余项扣除上述两项贡献。
        total_lp_pnl = final_total_value - initial_value - (final_wallet_value - initial_wallet_at_final_price)
        position_pnl = total_lp_pnl - fee_income_val - il_contribution

        summary[user_id] = UserPnL(
            user_id=user_id,
            initial_value_in_y=initial_value,
            final_wallet_value_in_y=final_wallet_value,
            final_total_value_in_y=final_total_value,
            wallet_pnl_in_y=final_wallet_value - initial_wallet_at_final_price,
            total_pnl_in_y=final_total_value - initial_value,
            lp_position_value_in_y=lp_value,
            initial_value_at_initial_price_in_y=initial_value_at_initial_price,
            hold_value_at_final_price_in_y=hold_value_at_final_price,
            lp_vs_hold_pnl_in_y=final_total_value - hold_value_at_final_price,
            fee_gain_estimate_in_y=fee_gain_estimate,
            position_pnl_in_y=position_pnl,
            fee_net_income_in_y=fee_income_val,
            il_loss_in_y=il_contribution,
        )
    return summary
