"""历史价格回测模块。

支持从CSV文件导入历史价格数据，按时间序列触发交易事件进行AMM仿真回测。
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import Decimal
from io import StringIO
from math import isfinite
from pathlib import Path
from typing import Any, TextIO


@dataclass
class PriceData:
    """历史价格数据点。"""
    timestamp: float
    price_y_per_x: float


def _parse_price_history(reader: csv.DictReader) -> list[PriceData]:
    """把 CSV 行解析为价格序列，并拒绝会破坏回测数学假设的输入。"""
    required_columns = {"timestamp", "price_y_per_x"}
    if reader.fieldnames is None or not required_columns.issubset(set(reader.fieldnames)):
        raise ValueError("Price history CSV must contain timestamp and price_y_per_x columns")

    data: list[PriceData] = []
    for line_number, row in enumerate(reader, start=2):
        try:
            timestamp = float(row["timestamp"])
            price_y_per_x = float(row["price_y_per_x"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric value in price history at line {line_number}") from exc

        if not isfinite(timestamp) or timestamp < 0:
            raise ValueError(f"timestamp must be finite and non-negative at line {line_number}")
        if not isfinite(price_y_per_x) or price_y_per_x <= 0:
            raise ValueError(f"price_y_per_x must be positive at line {line_number}")

        data.append(PriceData(timestamp=timestamp, price_y_per_x=price_y_per_x))

    data.sort(key=lambda x: x.timestamp)
    return data


def load_price_history_from_text(csv_text: str) -> list[PriceData]:
    """从 CSV 文本加载历史价格数据，供 Web 上传等内存输入复用。"""
    try:
        return _parse_price_history(csv.DictReader(StringIO(csv_text)))
    except csv.Error as error:
        raise ValueError("无法读取 CSV，请检查字段格式和长度") from error


def load_price_history_from_file(file_obj: TextIO) -> list[PriceData]:
    """从已打开的文本文件对象加载历史价格数据。"""
    return _parse_price_history(csv.DictReader(file_obj))


def load_price_history(file_path: str | Path) -> list[PriceData]:
    """从CSV文件加载历史价格数据。

    CSV格式要求：
    - 必须包含 'timestamp' 和 'price_y_per_x' 列
    - 按timestamp升序排列

    Args:
        file_path: CSV文件路径

    Returns:
        价格数据列表，按时间戳排序
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Price history file not found: {file_path}")

    with path.open("r", encoding="utf-8") as f:
        return load_price_history_from_file(f)


def generate_backtest_events(
    price_data: list[PriceData],
    trader_id: str = "backtester",
    volatility_threshold: float | Decimal = 0.01,
    max_trade_size: float = 100.0
) -> list[dict[str, Any]]:
    """根据价格变化生成回测交易事件。

    当价格变化超过阈值时，生成兑换事件：
    - 价格上涨：买入X（y_to_x）
    - 价格下跌：卖出X（x_to_y）

    Args:
        price_data: 历史价格数据
        trader_id: 交易者ID
        volatility_threshold: 价格波动阈值（超过此值触发交易）
        max_trade_size: 最大交易金额

    Returns:
        事件配置列表
    """
    events: list[dict[str, Any]] = []

    if len(price_data) < 2:
        return events

    threshold = Decimal(str(volatility_threshold))
    for i in range(1, len(price_data)):
        current_price = price_data[i].price_y_per_x
        prev_price = price_data[i-1].price_y_per_x
        timestamp = price_data[i].timestamp

        # 按 CSV 的十进制报价比较，避免 1.1 → 1.111 恰好上涨 1% 却漏单。
        previous = Decimal(str(prev_price))
        change = abs(Decimal(str(current_price)) - previous)
        if change >= previous * threshold:
            # 根据价格变化方向决定交易方向
            if current_price > prev_price:
                # 价格上涨，X相对低估，买入X
                direction = "y_to_x"
            else:
                # 价格下跌，X相对高估，卖出X
                direction = "x_to_y"
            amount_in = max_trade_size * float(min(1, change / previous))

            events.append({
                "timestamp": timestamp,
                "event_type": "swap",
                "user_id": trader_id,
                "direction": direction,
                "amount_in": max(amount_in, 1.0)  # 最小交易金额为1
            })

    return events
