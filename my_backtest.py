"""
my_backtest.py  —— 单文件量化回测主程序
==============================================
封装所有数据加载 / 均线策略 / 撮合回测 / 绩效计算 / 绘图 到一个 MyBacktest 类。
职责边界（冻结规范，不得破坏）：
  1. generate_signals() 是唯一计算均线和 raw_signal 的地方
  2. run_backtest() 内部且仅内部执行一次 exec_signal = raw_signal.shift(1)
  3. run_backtest() 用位置数组 for t in range(n) 循环撮合（消除 index 错位）
  4. 生产代码不插入逻辑验证用的 assert

使用方式（最简）：
    from my_backtest import MyBacktest
    bt = MyBacktest(fast_window=5, slow_window=20, initial_cash=100_000)
    bt.run_full('data.csv')   # 一键完成：读数据 → 出信号 → 回测 → 打印 → 绘图
==============================================
"""

import matplotlib
matplotlib.use('Agg')       # 无头环境也能保存 PNG，不弹 GUI

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd


# ============================================================================
# MyBacktest 类
# ============================================================================
class MyBacktest:
    """
    双均线（MA_fast × MA_slow）择时策略回测引擎。

    防未来函数机制：
      generate_signals() 在 T 日收盘后基于 T 日及以前的数据算出 raw_signal[T]；
      run_backtest() 内部将 raw_signal shift(1) 得到 exec_signal[T+1]，
      T+1 行用 Open[T+1] 撮合，因果链严格合法。
    """

    # ------------------------------------------------------------------
    # 1. 构造函数：保存参数
    # ------------------------------------------------------------------
    def __init__(
        self,
        fast_window: int = 5,
        slow_window: int = 20,
        initial_cash: float = 100_000,
        annual_days: int = 252,
        risk_free_rate: float = 0.02,
    ):
        """
        参数说明：
          fast_window   快线窗口，默认 5
          slow_window   慢线窗口，默认 20；必须 > fast_window
          initial_cash  初始资金，默认 10 万
          annual_days   年化交易日数，默认 252（A 股）
          risk_free_rate 无风险利率（年化），默认 2%
        """
        if fast_window < 1 or slow_window < 1:
            raise ValueError(f"均线窗口必须 >= 1，实际 fast={fast_window}, slow={slow_window}")
        if fast_window >= slow_window:
            raise ValueError(f"快线窗口必须 < 慢线窗口，实际 fast={fast_window}, slow={slow_window}")
        if initial_cash <= 0:
            raise ValueError(f"初始资金必须 > 0，实际 {initial_cash}")

        self.fast_window   = fast_window
        self.slow_window   = slow_window
        self.initial_cash  = float(initial_cash)
        self.annual_days   = annual_days
        self.risk_free_rate = risk_free_rate

        # 最小数据行数：慢线窗口 + 5 行缓冲（硬下限，数据不足直接 raise）
        self.min_rows = slow_window + 5

    # ==========================================================================
    # 数据层
    # ==========================================================================
    @staticmethod
    def load_data(csv_path: str) -> pd.DataFrame:
        """
        读取并清洗 CSV，返回已按日期升序 + reset_index(drop=True) 的 DataFrame。
        9 条严格校验，任何一条失败直接报错，不静默。
        """
        # ── 1. 读 CSV（utf-8-sig 自动处理 BOM）──
        try:
            df = pd.read_csv(csv_path, encoding='utf-8-sig')
        except FileNotFoundError:
            raise FileNotFoundError(f"找不到文件: {csv_path}")

        # ── 2. 列名精确匹配（先 strip 掉前后空格再比）──
        required = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume']
        df.columns = [c.strip() for c in df.columns]
        if list(df.columns) != required:
            raise AssertionError(
                f"列名错误。期望 {required}，实际 {list(df.columns)}。"
                f"\n请检查 CSV 表头是否完全一致（首字母大写，英文逗号分隔）。"
            )

        # ── 3. 日期解析（失败直接报错）──
        df['Date'] = pd.to_datetime(df['Date'], format='%Y-%m-%d', errors='raise')

        # ── 4. 重复日期 → 直接报错 ──
        dupes = df[df['Date'].duplicated()]['Date']
        if len(dupes) > 0:
            raise AssertionError(f"存在重复日期: {dupes.dt.strftime('%Y-%m-%d').tolist()}")

        # ── 5. OHLCV 数值转换 ──
        for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
            df[col] = pd.to_numeric(df[col], errors='raise')

        # ── 6. High >= Low ──
        bad_hl = df[df['High'] < df['Low']]
        if len(bad_hl) > 0:
            raise AssertionError(
                f"存在 High < Low 的坏数据，共 {len(bad_hl)} 行，"
                f"日期示例: {bad_hl['Date'].dt.strftime('%Y-%m-%d').head(3).tolist()}"
            )

        # ── 7. Open / Close 必须 > 0 ──
        if (df['Open'] <= 0).any() or (df['Close'] <= 0).any():
            raise AssertionError("Open 或 Close 存在 <= 0 的非法值")

        # ── 8. 强制升序 + reset_index(drop=True) ──
        df = df.sort_values('Date').reset_index(drop=True)
        return df

    # ==========================================================================
    # 策略层（唯一计算均线 + raw_signal 的地方）
    # ==========================================================================
    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        在 df 上原地新增 ma_fast / ma_slow / raw_signal 三列，返回同一 df。

        raw_signal 口径：
          +1 = 金叉（买入信号）：昨日快线 ≤ 昨日慢线 且 今日快线 > 今日慢线
          -1 = 死叉（卖出信号）：昨日快线 ≥ 昨日慢线 且 今日快线 < 今日慢线
           0 = 不操作

        边界：前 slow_window-1 行 ma_slow=NaN，raw_signal 强制为 0。
        """
        if len(df) < self.slow_window:
            raise ValueError(
                f"数据行数 {len(df)} 小于慢线窗口 {self.slow_window}，无法计算均线"
            )

        # ── 均线：min_periods=窗口大小，不完整窗口 = NaN ──
        #    rolling 默认 center=False → 只用当前行及之前的数据（正确的「过去 N 根」）
        df['ma_fast'] = df['Close'].rolling(
            window=self.fast_window, min_periods=self.fast_window
        ).mean()
        df['ma_slow'] = df['Close'].rolling(
            window=self.slow_window, min_periods=self.slow_window
        ).mean()

        # ── 金叉 / 死叉判断 ──
        #    .shift(1) 取上一行（等价于"昨日"）
        golden = (df['ma_fast'].shift(1) <= df['ma_slow'].shift(1)) & \
                 (df['ma_fast']          >  df['ma_slow'])
        death  = (df['ma_fast'].shift(1) >= df['ma_slow'].shift(1)) & \
                 (df['ma_fast']          <  df['ma_slow'])

        # ── 赋值 ──
        df['raw_signal'] = 0
        df.loc[golden, 'raw_signal'] = +1
        df.loc[death,  'raw_signal'] = -1

        # ── 慢线为 NaN 的行强制 raw_signal = 0（语义更清晰）──
        df.loc[df['ma_slow'].isna(), 'raw_signal'] = 0
        return df

    # ==========================================================================
    # 回测层
    # ==========================================================================
    def run_backtest(self, df: pd.DataFrame) -> dict:
        """
        消费 df.raw_signal → 错位 → 位置数组循环撮合 → 计算绩效。
        返回 dict{total_return, annual_return, max_drawdown, sharpe_ratio,
                 n_trades, final_equity, trade_log}
        """
        # ── 硬下限检查 ──
        if len(df) < self.min_rows:
            raise ValueError(
                f"数据行数 {len(df)} 不足，至少需要 {self.min_rows} 行"
                f"（MA{self.slow_window} 需要 {self.slow_window} 行才能首次计算，"
                f"再留 5 行缓冲）"
            )

        # ── 仅本文件内做这一次信号错位 ──
        df = df.copy()
        df['exec_signal'] = df['raw_signal'].shift(1)
        df.loc[df['exec_signal'].isna(), 'exec_signal'] = 0

        # ── 提取 numpy 位置数组（位置循环，彻底消除 index 错位风险）──
        opens    = df['Open'].values.astype(float)
        closes   = df['Close'].values.astype(float)
        sigs     = df['exec_signal'].values.astype(float)

        n = len(df)
        cash   = self.initial_cash
        shares = 0.0
        equity_list = []
        trade_log = []

        for t in range(n):
            sig     = sigs[t]
            open_t  = opens[t]
            close_t = closes[t]
            date_t  = pd.Timestamp(df.loc[t, 'Date'])

            # ── Step 1: 用 exec_signal 在今日开盘撮合 ──
            if sig == +1 and cash > 0:
                shares = cash / open_t    # 金叉 → 全仓买入（允许碎股）
                cash = 0.0
                trade_log.append({
                    'signal_date': None,    # 稍后回填
                    'trade_date':  date_t,
                    'side':        'BUY',
                    'price':       open_t,
                    'shares':      shares,
                    'cash_after':  cash,
                })
            elif sig == -1 and shares > 0:
                cash = shares * open_t    # 死叉 → 全仓卖出
                shares = 0.0
                trade_log.append({
                    'signal_date': None,
                    'trade_date':  date_t,
                    'side':        'SELL',
                    'price':       open_t,
                    'shares':      shares,
                    'cash_after':  cash,
                })
            # 空仓收到 -1 / 满仓收到 +1 → 忽略

            # ── Step 2: 收盘估值 ──
            equity_list.append(cash + shares * close_t)

        # ── 回填 signal_date（trade_date 往前最近的 raw_signal != 0 的日期）──
        for rec in trade_log:
            td = rec['trade_date']
            idx = int(df.index[df['Date'] == td][0])
            sd = None
            for k in range(idx - 1, -1, -1):
                if df.loc[k, 'raw_signal'] != 0:
                    sd = df.loc[k, 'Date']
                    break
            rec['signal_date'] = sd

        # ── 计算绩效 ──
        metrics = self.calc_metrics(equity_list, trade_log)
        metrics['trade_log'] = trade_log
        metrics['equity_list'] = equity_list
        return metrics

    # ------------------------------------------------------------------
    # 绩效计算（静态方法，纯函数）
    # ------------------------------------------------------------------
    @staticmethod
    def calc_metrics(equity_list: list, trade_log: list,
                     annual_days: int = 252, risk_free_rate: float = 0.02) -> dict:
        """
        计算四个核心绩效指标：
          total_return   总收益率（%），正=盈利，负=亏损
          annual_return  年化收益率（%，复利）
          max_drawdown   最大回撤（%），≤ 0，越负越惨
          sharpe_ratio   夏普比率，std=0 时返回 NaN
        """
        equity = pd.Series(equity_list, dtype=float)

        # ── 1. 总收益率 ──
        total_ret = equity.iloc[-1] / equity.iloc[0] - 1

        # ── 2. 年化收益率（复利）──
        annual_ret = (1 + total_ret) ** (annual_days / len(equity)) - 1

        # ── 3. 最大回撤 ──
        cum_max = equity.cummax()
        drawdown = equity / cum_max - 1
        max_drawdown = drawdown.min()    # ≤ 0，全程上涨则为 0

        # ── 4. 夏普比率（std=0 → NaN）──
        daily_ret = equity.pct_change().dropna()
        if len(daily_ret) == 0 or daily_ret.std() == 0:
            sharpe = float('nan')
        else:
            rf_daily = risk_free_rate / annual_days
            sharpe = ((daily_ret - rf_daily).mean() / daily_ret.std()) * np.sqrt(annual_days)

        return {
            'total_return':  round(total_ret * 100, 2),
            'annual_return': round(annual_ret * 100, 2),
            'max_drawdown':  round(max_drawdown * 100, 2),
            'sharpe_ratio':  round(sharpe, 4) if not np.isnan(sharpe) else float('nan'),
            'n_trades':      len(trade_log),
            'final_equity':  round(equity.iloc[-1], 2),
        }

    # ==========================================================================
    # 绘图层
    # ==========================================================================
    def plot_price_and_ma(self, df: pd.DataFrame, trade_log: list,
                          save_path: str = 'price_chart.png') -> None:
        """
        图 1：收盘价 + MA_fast + MA_slow，用红绿三角标记买卖点（次日开盘价）。
        """
        self._setup_chinese_font()
        fig, ax = plt.subplots(figsize=(14, 6))

        # ── 主曲线 ──
        ax.plot(df['Date'], df['Close'],    label='Close',
                color='#333333', linewidth=1.0, alpha=0.9)
        ax.plot(df['Date'], df['ma_fast'],  label=f'MA{self.fast_window}',
                color='#E63946', linewidth=1.2)
        ax.plot(df['Date'], df['ma_slow'],  label=f'MA{self.slow_window}',
                color='#457B9D', linewidth=1.2)

        # ── 买卖点标记 ──
        buys  = [r for r in trade_log if r['side'] == 'BUY']
        sells = [r for r in trade_log if r['side'] == 'SELL']

        if buys:
            ax.scatter(pd.to_datetime([r['trade_date'] for r in buys]),
                       [r['price'] for r in buys],
                       marker='^', s=120, color='#2ECC71',
                       edgecolors='white', linewidths=0.8,
                       zorder=5, label='BUY (次日开盘)')
        if sells:
            ax.scatter(pd.to_datetime([r['trade_date'] for r in sells]),
                       [r['price'] for r in sells],
                       marker='v', s=120, color='#E74C3C',
                       edgecolors='white', linewidths=0.8,
                       zorder=5, label='SELL (次日开盘)')

        ax.set_title(f'价格与均线（MA{self.fast_window} × MA{self.slow_window}）',
                     fontsize=14, fontweight='bold')
        ax.set_xlabel('日期', fontsize=11)
        ax.set_ylabel('价格', fontsize=11)
        ax.xaxis.set_major_locator(mdates.MonthLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
        fig.autofmt_xdate(rotation=30)
        ax.legend(loc='upper right', fontsize=10)
        ax.grid(True, linestyle='--', alpha=0.4)
        fig.tight_layout()
        fig.savefig(save_path, dpi=150, bbox_inches='tight')
        plt.close(fig)
        print(f"  ✓ {save_path} 已保存")

    # ------------------------------------------------------------------
    def plot_equity_curve(self, df: pd.DataFrame, trade_log: list,
                          equity_list: list, save_path: str = 'equity_chart.png') -> None:
        """
        图 2：每日总资产曲线 + 买卖点 + 最大回撤日标记。
        equity_list 由 run_backtest 返回，避免两处各自重建导致不一致。
        """
        self._setup_chinese_font()
        equity = np.array(equity_list)
        dates  = df['Date'].values

        fig, ax = plt.subplots(figsize=(14, 6))

        # ── 总资产曲线 + 初始资金基准线 ──
        ax.plot(dates, equity, color='#2C3E50', linewidth=1.4, label='每日总资产')
        ax.axhline(y=self.initial_cash, color='gray', linestyle=':', linewidth=0.8,
                   label=f'初始资金 {self.initial_cash:,.0f}')

        # ── 买卖点标记 ──
        if trade_log:
            trade_dates = pd.to_datetime([r['trade_date'] for r in trade_log])
            # 找到每个 trade_date 对应的 equity 值
            equity_at_trade = []
            for td in trade_dates:
                match_idx = df.index[df['Date'] == td][0]
                equity_at_trade.append(equity[match_idx])

            buy_mask  = [r['side'] == 'BUY'  for r in trade_log]
            sell_mask = [r['side'] == 'SELL' for r in trade_log]

            if any(buy_mask):
                ax.scatter([trade_dates[i] for i in range(len(buy_mask)) if buy_mask[i]],
                           [equity_at_trade[i] for i in range(len(buy_mask)) if buy_mask[i]],
                           marker='^', s=100, color='#2ECC71',
                           edgecolors='white', linewidths=0.8, zorder=5, label='BUY')
            if any(sell_mask):
                ax.scatter([trade_dates[i] for i in range(len(sell_mask)) if sell_mask[i]],
                           [equity_at_trade[i] for i in range(len(sell_mask)) if sell_mask[i]],
                           marker='v', s=100, color='#E74C3C',
                           edgecolors='white', linewidths=0.8, zorder=5, label='SELL')

        # ── 最大回撤日高亮 ──
        cum_max = np.maximum.accumulate(equity)
        drawdown = equity / cum_max - 1
        max_dd_t = int(np.argmin(drawdown))
        ax.scatter([dates[max_dd_t]], [equity[max_dd_t]],
                   marker='*', s=200, color='#C0392B', zorder=6,
                   label=f'最大回撤日 ({drawdown[max_dd_t]*100:.1f}%)')

        ax.set_title('资金曲线（每日总资产变化）', fontsize=14, fontweight='bold')
        ax.set_xlabel('日期', fontsize=11)
        ax.set_ylabel('总资产 (元)', fontsize=11)
        ax.xaxis.set_major_locator(mdates.MonthLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f'{x:,.0f}'))
        fig.autofmt_xdate(rotation=30)
        ax.legend(loc='upper left', fontsize=10)
        ax.grid(True, linestyle='--', alpha=0.4)
        fig.tight_layout()
        fig.savefig(save_path, dpi=150, bbox_inches='tight')
        plt.close(fig)
        print(f"  ✓ {save_path} 已保存")

    # ------------------------------------------------------------------
    @staticmethod
    def _setup_chinese_font() -> None:
        """自动选择 Windows 中文字体，避免中文方框；找不到则退回到英文。"""
        candidates = ['Microsoft YaHei', 'SimHei', 'SimSun', 'KaiTi', 'FangSong',
                      'Noto Sans CJK SC', 'Source Han Sans SC']
        available = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
        for font in candidates:
            if font in available:
                plt.rcParams['font.sans-serif'] = [font]
                break
        plt.rcParams['axes.unicode_minus'] = False

    # ==========================================================================
    # 主入口（一键完成：读数据 → 出信号 → 回测 → 打印 → 保存）
    # ==========================================================================
    def run_full(self, csv_path: str,
                 save_trade_log: bool = True,
                 save_plots: bool = True) -> dict:
        """
        完整链路一键执行，返回回测结果 dict。
        csv_path         data.csv 路径
        save_trade_log   是否保存 trade_log.csv，默认 True
        save_plots       是否生成价格/资金曲线 PNG，默认 True
        """
        print("=" * 60)
        print(f"  双均线策略回测（MA{self.fast_window} × MA{self.slow_window}）")
        print("=" * 60)

        # ── 免责声明 ──
        print("\n【回测假设声明】")
        print("  1. 按次日开盘价足额成交（现实中可能滑点）")
        print("  2. 允许碎股（A 股实际最小单位 100 股）")
        print("  3. 不计手续费与印花税（A 股约 0.05% 单边）")
        print("  4. 不计冲击成本")
        print("  5. 期末仍持仓按最后收盘价估值，不虚构额外交易")
        print("-" * 60)

        # ── 1. 读数据 ──
        df = self.load_data(csv_path)
        print(f"\n[数据] 读取成功，共 {len(df)} 行，"
              f"{df['Date'].min().date()} ~ {df['Date'].max().date()}")

        # ── 2. 出信号 ──
        df = self.generate_signals(df)
        n_golden = (df['raw_signal'] == +1).sum()
        n_death  = (df['raw_signal'] == -1).sum()
        print(f"[信号] 金叉 +1={n_golden}, 死叉 -1={n_death}")

        # ── 3. 回测 ──
        result = self.run_backtest(df)

        # ── 4. 打印绩效 ──
        print(f"\n【绩效指标】（初始资金 = {self.initial_cash:,.0f}）")
        print(f"  总收益率:     {result['total_return']:.2f}%")
        print(f"  年化收益率:   {result['annual_return']:.2f}%")
        print(f"  最大回撤:     {result['max_drawdown']:.2f}%  （≤ 0，越负越惨）")
        sharpe_str = (f"{result['sharpe_ratio']:.4f}"
                      if not np.isnan(result['sharpe_ratio'])
                      else "NaN（std=0 无收益波动）")
        print(f"  夏普比率:     {sharpe_str}")
        print(f"  最终总资产:   {result['final_equity']:,.2f}")
        print(f"  累计交易笔数: {result['n_trades']}")

        # ── 5. 无交易警告（与硬下限检查分开）──
        if result['n_trades'] == 0:
            print("\n⚠️  警告：本次回测 0 笔交易，策略全程处于空仓或满仓状态，绩效指标无参考意义。")

        # ── 6. 保存交易明细 ──
        trade_log = result['trade_log']
        if save_trade_log and len(trade_log) > 0:
            trade_df = pd.DataFrame(trade_log)
            trade_df = trade_df[['signal_date', 'trade_date', 'side',
                                 'price', 'shares', 'cash_after']]
            trade_df['signal_date'] = pd.to_datetime(
                trade_df['signal_date']).dt.strftime('%Y-%m-%d')
            trade_df['trade_date'] = pd.to_datetime(
                trade_df['trade_date']).dt.strftime('%Y-%m-%d')
            trade_df.to_csv('trade_log.csv', index=False, encoding='utf-8-sig')
            print(f"\n【交易明细】共 {len(trade_df)} 笔，已保存到 trade_log.csv")
            print(trade_df.to_string(index=False))

        # ── 7. 绘图 ──
        if save_plots and len(trade_log) > 0:
            print("\n【绘图中】生成价格均线图和资金曲线图...")
            self.plot_price_and_ma(df, trade_log, 'price_chart.png')
            self.plot_equity_curve(df, trade_log, result['equity_list'], 'equity_chart.png')

        print("\n" + "=" * 60)
        return result


# ============================================================================
# main 入口（直接运行本文件即可）
# ============================================================================
if __name__ == '__main__':
    # 参数也可以改这里，或直接通过 MyBacktest(fast_window=10, slow_window=30) 传入
    bt = MyBacktest(fast_window=5, slow_window=20, initial_cash=100_000)
    bt.run_full('data.csv')
