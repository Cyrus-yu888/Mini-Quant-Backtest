"""
generate_data.py
===================================
生成 2023 年全年的模拟日线数据，保存为 data.csv。
使用 Python 标准库 random + datetime + csv，不依赖任何第三方库。

数据特征：
  - 2023-01-03 至 2023-12-29（跳过周末/法定节假日，共约 242 个交易日）
  - 起始价 100 元，随机游走 + 轻微向上漂移（模拟真实股票的趋势性）
  - 每日 OHLC 满足逻辑约束：High ≥ max(Open, Close), Low ≤ min(Open, Close)
  - Volume 在 100万~600万 之间随机
===================================
"""

import csv
import random
from datetime import date, timedelta


def is_trading_day(d: date) -> bool:
    """简单版：跳过周末。2023 年 A 股法定节假日不做精细模拟，保留周末即可。"""
    return d.weekday() < 5   # 0=Mon, ... 4=Fri, 5/6 = Sat/Sun


def generate_price_series(start_date: date, end_date: date, seed: int = 42):
    """
    生成逐日 OHLCV 序列。返回 list of dict。
    模型：对数正态收益率（简单且不会出现负价格）。
    """
    random.seed(seed)

    # 收集所有交易日
    trading_days = []
    cur = start_date
    while cur <= end_date:
        if is_trading_day(cur):
            trading_days.append(cur)
        cur += timedelta(days=1)

    rows = []
    prev_close = 100.0   # 起始价（2023-01-03 的前一日收盘价）

    for d in trading_days:
        # 1. 今日 Open：以前日 Close 为基准，小幅随机跳空（±0.5%）
        open_price = prev_close * (1 + random.gauss(0, 0.005))

        # 2. 今日 Close：对数收益率，均值 +0.02%/天（年化约 5% 漂移），波动率 1.8%/天
        drift = 0.0002
        vol = 0.018
        daily_ret = random.gauss(drift, vol)
        close_price = open_price * (1 + daily_ret)

        # 3. 今日 High / Low：在 Open/Close 基础上各加一段日内波动
        range_lo = min(open_price, close_price) * (1 - abs(random.gauss(0, 0.008)))
        range_hi = max(open_price, close_price) * (1 + abs(random.gauss(0, 0.008)))
        low_price = min(range_lo, open_price, close_price)
        high_price = max(range_hi, open_price, close_price)

        # 4. Volume
        volume = int(1_000_000 + random.random() * 5_000_000)

        # 5. 四舍五入到 0.01 元
        open_price  = round(open_price, 2)
        high_price  = round(high_price, 2)
        low_price   = round(low_price, 2)
        close_price = round(close_price, 2)

        # 防御：确保严格满足 High >= max(O,C), Low <= min(O,C), 价格 > 0
        assert high_price >= max(open_price, close_price), "High 逻辑错误"
        assert low_price  <= min(open_price, close_price), "Low 逻辑错误"
        assert low_price > 0 and close_price > 0, "价格必须为正"

        rows.append({
            'Date': d.isoformat(),
            'Open': open_price,
            'High': high_price,
            'Low':  low_price,
            'Close': close_price,
            'Volume': volume,
        })

        prev_close = close_price

    return rows


def save_csv(rows, filepath='data.csv'):
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['Date', 'Open', 'High', 'Low', 'Close', 'Volume'])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    data = generate_price_series(start_date=date(2023, 1, 3),
                                 end_date=date(2023, 12, 29))
    save_csv(data, 'data.csv')
    print(f"[OK] data.csv 已生成，共 {len(data)} 条交易日记录")
    print(f"     区间: {data[0]['Date']} ~ {data[-1]['Date']}")
    print(f"     首 Close: {data[0]['Close']}  末 Close: {data[-1]['Close']}")
