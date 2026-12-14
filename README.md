# 量化回测与风险分析工具

一个面向 A 股/基金的个人学习项目：用 Python 做数据获取、技术指标、策略回测和风险分析。

## 为什么做
- 金融背景 + 编程兴趣
- 练习 pandas、数据清洗、回测
- 目标：跑通一个双均线策略的回测，输出夏普、最大回撤

## 功能（计划）
- [√] 数据获取（akshare）
- [ ] 数据清洗与存储（SQLite）
- [ ] 技术指标（MA/RSI/MACD）
- [x] 双均线策略回测（本地 CSV）
- [x] 每日净值、最大回撤
- [ ] 年化收益与夏普比率
- [ ] 简单 Web 展示（FastAPI + ECharts）

## 技术栈
Python 3.11+、pandas、numpy、matplotlib、akshare、SQLite、FastAPI

## 目录
- `src/`：代码
- `data/`：本地数据（不入库）
- `notebooks/`：实验

## 快速开始
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py

## 双均线回测第一版

原有 `main.py` 仍用于下载行情。回测单独运行，只读取本地 CSV，不联网：

```powershell
python backtest.py --csv examples/sma_demo.csv
python -m unittest -v
```

换成自己的行情时使用 `python backtest.py --csv data/raw/600519_daily.csv`。
输入需要 `date,open,close`（也支持中文列名），按交易日排序并检查重复日期和无效价格。默认 SMA(2)/SMA(3)、初始资金 10,000 元、单边手续费 0.1%。当天收盘算出信号，下一交易日开盘成交；最后一日的信号不会成交。

默认输出到 `data/backtest/`：`trades.csv` 记录成交与手续费，`equity_curve.csv` 记录每日净值与回撤。终端显示最终资产、收益率和最大回撤（以负值表示）。

合成样例买卖各一次，成交日分别为 2024-01-09 和 2024-01-15，最终资产约 10,247.34 元，净值约 1.024734，最大回撤约 -15.38%。为验证算法允许小数股，不模拟整手、滑点、印花税或停牌；不用于实际交易。
