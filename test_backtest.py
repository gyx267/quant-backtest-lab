import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backtest import load_price_csv, run_backtest


class TestSmaBacktest(unittest.TestCase):

    def test_csv_buy_sell_timing_and_metrics(self):

        raw = pd.DataFrame({
            "日期": pd.bdate_range(
                "2024-01-02", periods=10
            ),

            "开盘": [
                10.0, 9.0, 8.0, 9.0, 10.0,
                11.2, 12.2, 13.2, 12.2, 11.5
            ],

            "收盘": [
                10.0, 9.0, 8.0, 9.0, 11.0,
                12.0, 13.0, 12.5, 11.0, 11.4
            ],
        })

        # 先写入临时 CSV，再通过实际读取函数加载
        with tempfile.TemporaryDirectory() as tmp:

            csv_path = Path(tmp) / "test_daily.csv"

            raw.to_csv(
                csv_path,
                index=False,
                encoding="utf-8-sig"
            )

            prices = load_price_csv(csv_path)

        trades, equity, summary = run_backtest(
            prices,
            initial_cash=10000,
            fee_rate=0.001
        )

        # 买入、卖出各一次
        self.assertEqual(
            trades["side"].tolist(),
            ["BUY", "SELL"]
        )

        # 信号日
        self.assertEqual(
            trades["signal_date"].dt.strftime("%Y-%m-%d").tolist(),
            ["2024-01-08", "2024-01-12"]
        )

        # 次日成交
        self.assertEqual(
            trades["execution_date"].dt.strftime("%Y-%m-%d").tolist(),
            ["2024-01-09", "2024-01-15"]
        )

        # 成交价格
        self.assertAlmostEqual(
            trades.iloc[0]["execution_price"],
            11.2,
            places=8
        )

        self.assertAlmostEqual(
            trades.iloc[1]["execution_price"],
            11.5,
            places=8
        )

        # 手续费
        self.assertAlmostEqual(
            trades.iloc[0]["fee"],
            9.99000999001,
            places=6
        )

        self.assertAlmostEqual(
            trades.iloc[1]["fee"],
            10.2575995433,
            places=6
        )

        # 最终资产
        self.assertAlmostEqual(
            summary["final_equity"],
            10247.341943770516,
            places=6
        )

        # 最终净值
        self.assertAlmostEqual(
            equity.iloc[-1]["net_value"],
            1.0247341943770516,
            places=8
        )

        # 最大回撤
        self.assertAlmostEqual(
            summary["max_drawdown"],
            11 / 13 - 1,
            places=8
        )

        self.assertEqual(
            summary["completed_trades"],
            1
        )

    def test_last_session_signal_stays_unfilled(self):
        prices = pd.DataFrame({
            "date": pd.bdate_range("2024-01-02", periods=5),
            "open": [10, 9, 8, 9, 10],
            "close": [10, 9, 8, 9, 11],
        })
        trades, equity, summary = run_backtest(prices)
        self.assertTrue(trades.empty)
        self.assertEqual(equity["net_value"].tolist(), [1.0] * 5)
        self.assertEqual(summary["max_drawdown"], 0)

    def test_unsorted_prices_are_sorted(self):
        dates = pd.bdate_range("2024-01-02", periods=6)
        prices = pd.DataFrame({
            "date": dates,
            "open": [10, 9, 8, 9, 10, 11.2],
            "close": [10, 9, 8, 9, 11, 12],
        }).iloc[::-1]
        trades, equity, summary = run_backtest(prices)
        self.assertEqual(equity["date"].tolist(), list(dates))
        self.assertEqual(trades.iloc[0]["execution_date"], dates[5])
        self.assertEqual(summary["completed_trades"], 0)
        self.assertGreater(equity.iloc[-1]["shares"], 0)

    def test_duplicate_dates_and_nonfinite_inputs_are_rejected(self):
        prices = pd.DataFrame({
            "date": ["2024-01-02", "2024-01-02"],
            "open": [10, 11],
            "close": [10, 11],
        })
        with self.assertRaises(ValueError):
            run_backtest(prices)
        prices.loc[1, "date"] = "2024-01-03"
        with self.assertRaises(ValueError):
            run_backtest(prices, initial_cash=float("nan"))
        prices["close"] = prices["close"].astype(float)
        prices.loc[1, "close"] = float("inf")
        with self.assertRaises(ValueError):
            run_backtest(prices)


if __name__ == "__main__":
    unittest.main()
