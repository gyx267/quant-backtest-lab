from __future__ import annotations

import argparse
import math
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent

COLUMN_ALIASES = {
    "date": ("日期", "date", "trade_date"),
    "open": ("开盘", "开盘价", "open"),
    "close": ("收盘", "收盘价", "close"),
}

TRADE_COLUMNS = [
    "signal_date",
    "execution_date",
    "side",
    "execution_price",
    "shares",
    "notional",
    "fee",
    "cash_after",
]


def _find_column(columns, field):
    lookup = {
        str(column).strip().lower(): str(column)
        for column in columns
    }

    for alias in COLUMN_ALIASES[field]:
        if alias.lower() in lookup:
            return lookup[alias.lower()]

    raise ValueError(
        f"CSV 缺少 {field} 列。"
        f"支持列名：{COLUMN_ALIASES[field]}；"
        f"实际列名：{list(columns)}"
    )


def load_price_csv(path):
    """读取本地 CSV，统一为 date/open/close 三列。"""

    path = Path(path)

    raw = pd.read_csv(
        path,
        encoding="utf-8-sig"
    )

    raw.columns = [
        str(column).strip()
        for column in raw.columns
    ]

    date_col = _find_column(
        list(raw.columns), "date"
    )

    open_col = _find_column(
        list(raw.columns), "open"
    )

    close_col = _find_column(
        list(raw.columns), "close"
    )

    prices = pd.DataFrame({
        "date": pd.to_datetime(
            raw[date_col].astype(str),
            errors="coerce"
        ),
        "open": pd.to_numeric(
            raw[open_col],
            errors="coerce"
        ),
        "close": pd.to_numeric(
            raw[close_col],
            errors="coerce"
        ),
    })

    if prices.isna().any().any():
        bad_rows = prices.index[
            prices.isna().any(axis=1)
        ].tolist()

        raise ValueError(
            f"日期/开盘/收盘存在空值或无法解析：{bad_rows[:10]}"
        )

    if (
        not prices["open"].map(math.isfinite).all()
        or not prices["close"].map(math.isfinite).all()
    ):
        raise ValueError("价格包含非有限数值")

    if (prices[["open", "close"]] <= 0).any().any():
        raise ValueError("开盘价和收盘价必须大于 0")

    prices = prices.sort_values(
        "date"
    ).reset_index(drop=True)

    if prices["date"].duplicated().any():
        raise ValueError("存在重复交易日期")

    if prices.empty:
        raise ValueError("CSV 没有行情数据")

    return prices


def run_backtest(
    prices,
    initial_cash=10000.0,
    fee_rate=0.001,
    short_window=2,
    long_window=3,
):
    """
    收盘产生 SMA 金叉/死叉信号，
    下一交易日开盘成交。
    """

    if not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash 必须是有限且大于 0 的数")

    if not 0 <= fee_rate < 1:
        raise ValueError("fee_rate 必须在 [0, 1) 范围内")

    if short_window <= 0 or long_window <= short_window:
        raise ValueError("必须满足 0 < short_window < long_window")

    required = {"date", "open", "close"}

    if not required.issubset(prices.columns):
        raise ValueError(f"prices 必须包含：{required}")

    data = prices[
        ["date", "open", "close"]
    ].copy()

    data["date"] = pd.to_datetime(
        data["date"].astype(str),
        errors="coerce"
    )

    data["open"] = pd.to_numeric(
        data["open"], errors="coerce"
    )

    data["close"] = pd.to_numeric(
        data["close"], errors="coerce"
    )

    if data.isna().any().any() or data.empty:
        raise ValueError("prices 存在空数据或无效值")

    data = data.sort_values(
        "date"
    ).reset_index(drop=True)

    if data["date"].duplicated().any():
        raise ValueError("prices 存在重复日期")

    if (
        not data["open"].map(math.isfinite).all()
        or not data["close"].map(math.isfinite).all()
    ):
        raise ValueError("价格包含非有限数值")

    if (data[["open", "close"]] <= 0).any().any():
        raise ValueError("价格必须大于 0")

    # 计算均线
    data["sma_short"] = (
        data["close"]
        .rolling(short_window, min_periods=short_window)
        .mean()
    )

    data["sma_long"] = (
        data["close"]
        .rolling(long_window, min_periods=long_window)
        .mean()
    )

    prev_short = data["sma_short"].shift(1)
    prev_long = data["sma_long"].shift(1)

    # 金叉
    data["buy_signal"] = (
        (data["sma_short"] > data["sma_long"])
        & (prev_short <= prev_long)
    )

    # 死叉
    data["sell_signal"] = (
        (data["sma_short"] < data["sma_long"])
        & (prev_short >= prev_long)
    )

    cash = float(initial_cash)
    shares = 0.0

    # 保存上一交易日产生的待执行订单
    pending = None

    trades = []
    equity_rows = []

    running_peak = float(initial_cash)

    for i, row in data.iterrows():

        date = row["date"]

        # 1. 执行上一交易日收盘产生的信号
        if pending is not None:

            side, signal_date = pending

            execution_price = float(row["open"])

            if side == "BUY" and shares == 0:

                quantity = (
                    cash /
                    (execution_price * (1 + fee_rate))
                )

                notional = quantity * execution_price
                fee = notional * fee_rate

                cash -= notional + fee

                if abs(cash) < 1e-8:
                    cash = 0.0

                shares = quantity

            elif side == "SELL" and shares > 0:

                quantity = shares

                notional = quantity * execution_price
                fee = notional * fee_rate

                cash += notional - fee

                shares = 0.0

            else:
                quantity = 0.0
                notional = 0.0
                fee = 0.0

            if quantity > 0:

                trades.append({
                    "signal_date": signal_date,
                    "execution_date": date,
                    "side": side,
                    "execution_price": execution_price,
                    "shares": quantity,
                    "notional": notional,
                    "fee": fee,
                    "cash_after": cash,
                })

            pending = None

        # 2. 收盘计算账户资产
        equity = (
            cash + shares * float(row["close"])
        )

        running_peak = max(
            running_peak, equity
        )

        drawdown = (
            equity / running_peak - 1
        )

        equity_rows.append({
            "date": date,
            "cash": cash,
            "shares": shares,
            "close": float(row["close"]),
            "equity": equity,
            "net_value": equity / initial_cash,
            "drawdown": drawdown,
            "sma_short": row["sma_short"],
            "sma_long": row["sma_long"],
        })

        # 3. 当天收盘产生信号，等待下一交易日开盘执行
        if i < len(data) - 1 and pending is None:

            if bool(row["buy_signal"]) and shares == 0:

                pending = ("BUY", date)

            elif bool(row["sell_signal"]) and shares > 0:

                pending = ("SELL", date)

    trades_df = pd.DataFrame(
        trades,
        columns=TRADE_COLUMNS
    )

    equity_df = pd.DataFrame(equity_rows)

    final_equity = float(
        equity_df["equity"].iloc[-1]
    )

    max_drawdown = float(
        equity_df["drawdown"].min()
    )

    summary = {
        "initial_cash": float(initial_cash),
        "final_equity": final_equity,
        "total_return": final_equity / initial_cash - 1,
        "max_drawdown": max_drawdown,
        "completed_trades": (
            int((trades_df["side"] == "SELL").sum())
            if not trades_df.empty else 0
        ),
    }

    return trades_df, equity_df, summary


def main():

    parser = argparse.ArgumentParser(
        description="SMA(2)/SMA(3) 单标的回测"
    )

    parser.add_argument(
        "--csv",
        type=Path,
        default=ROOT / "data" / "raw" / "600519_daily.csv"
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "data" / "backtest"
    )

    parser.add_argument(
        "--initial-cash",
        type=float,
        default=10000.0
    )

    parser.add_argument(
        "--fee-rate",
        type=float,
        default=0.001
    )

    args = parser.parse_args()

    prices = load_price_csv(args.csv)

    trades, equity, summary = run_backtest(
        prices,
        initial_cash=args.initial_cash,
        fee_rate=args.fee_rate,
    )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    trades.to_csv(
        args.output_dir / "trades.csv",
        index=False,
        encoding="utf-8-sig"
    )

    equity.to_csv(
        args.output_dir / "equity_curve.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("输入数据：", args.csv)
    print("交易记录：", args.output_dir / "trades.csv")
    print("每日净值：", args.output_dir / "equity_curve.csv")

    print(f"最终资产：{summary['final_equity']:.2f}")
    print(f"总收益率：{summary['total_return']:.2%}")
    print(f"最大回撤：{summary['max_drawdown']:.2%}")
    print(f"完成交易轮次：{summary['completed_trades']}")


if __name__ == "__main__":
    main()
