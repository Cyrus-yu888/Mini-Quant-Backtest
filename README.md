<div align="center">

<br/>
<br/>

<p><sub>QUANTITATIVE BACKTESTING &nbsp;·&nbsp; PYTHON</sub></p>

<h1>Mini-Quant-Backtest</h1>

<h3>Signals at close. Execution at open.<br/>No exceptions.</h3>

<p>A dual moving-average backtesting system built by a law-background<br/>
explorer — where every rule is written down, frozen, and audited,<br/>
and no future information ever leaks into the past.</p>

<p><sub>MA5 × MA20 &nbsp;·&nbsp; T+1 EXECUTION &nbsp;·&nbsp; ANTI-LOOKAHEAD BY DESIGN</sub></p>

<p><sub><a href="#how-it-works">HOW IT WORKS</a> &nbsp;·&nbsp; <a href="#the-rules">THE RULES</a> &nbsp;·&nbsp; <a href="#first-backtest">FIRST BACKTEST</a> &nbsp;·&nbsp; <a href="#results-log">RESULTS LOG</a> &nbsp;·&nbsp; <a href="#roadmap">ROADMAP</a></sub></p>

<br/>

</div>

---

<div align="center">

<br/>

<p id="how-it-works"><sub>HOW IT WORKS</sub></p>

<p><img src="assets/pipeline.svg" width="100%" alt="Data to signal to execution to audit" /></p>

<table>
<tr>
<td align="center" width="25%"><h3>Data</h3><sub>DAILY BARS IN</sub></td>
<td align="center" width="25%"><h3>Signal</h3><sub>MA5 CROSSES MA20<br/>AT TODAY'S CLOSE</sub></td>
<td align="center" width="25%"><h3>Execution</h3><sub>TOMORROW'S OPEN<br/>NEVER SOONER</sub></td>
<td align="center" width="25%"><h3>Audit</h3><sub>EVERY TRADE TRACED<br/>TO ITS SIGNAL DATE</sub></td>
</tr>
</table>

<br/>

</div>

---

<div align="center">

<br/>


```mermaid
flowchart LR
    A[Daily bars] --> B{MA5 crosses MA20<br/>at close T?}
    B -- Golden cross --> C[Buy at open T+1]
    B -- Death cross --> D[Sell at open T+1]
    B -- No cross --> E[Hold]
    C --> F[Trade log<br/>signal_date + trade_date]
    D --> F
    F --> G[Audit]
```

<p id="the-rules"><sub>THE RULES</sub></p>

<h3>One shift. One place.</h3>
<p>The anti-lookahead shift happens exactly once, in exactly one module.<br/>
Eleven rules, frozen and audited before results are trusted.</p>

<h3>Every trade has a paper trail.</h3>
<p>The trade log pairs each <code>signal_date</code> with its <code>trade_date</code>,<br/>
so misalignment can be caught, not debated.</p>

<h3>Bad numbers stay.</h3>
<p>Drawdowns are reported exactly as they are.<br/>
A backtest that only shows wins is marketing.</p>

<br/>

</div>

---

<div align="center">

<br/>

<p id="first-backtest"><sub>FIRST BACKTEST · 2023 SIMULATED SERIES</sub></p>

<table>
<tr>
<td align="center" width="25%"><h2>-17.24%</h2><sub>TOTAL RETURN</sub></td>
<td align="center" width="25%"><h2>-21.70%</h2><sub>MAX DRAWDOWN</sub></td>
<td align="center" width="25%"><h2>8</h2><sub>TRADES</sub></td>
<td align="center" width="25%"><h2>¥82,764</h2><sub>FINAL EQUITY / ¥100,000</sub></td>
</tr>
</table>

<p>A falling market, a trend-following rule, and an honest result.<br/>
The point was never the number. The point is that the number can be trusted.</p>

<br/>

<img src="equity_chart.png" width="88%" alt="Equity curve" />

<br/>
<br/>

<img src="price_chart.png" width="88%" alt="Price and moving averages" />

<br/>

</div>

---

<div align="center">

<br/>


---

<div align="center">

<br/>

<p id="results-log"><sub>RESULTS LOG</sub></p>

<table>
<tr><th align="center">Run</th><th align="center">Strategy</th><th align="center">Period</th><th align="center">Return</th><th align="center">Max Drawdown</th><th align="center">Trades</th></tr>
<tr><td align="center">001</td><td align="center">MA5 × MA20</td><td align="center">2023</td><td align="center">-17.24%</td><td align="center">-21.70%</td><td align="center">8</td></tr>
<tr><td align="center">002</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td align="center">—</td></tr>
</table>

<p><sub>RUN 001 IS THE FIRST AND ONLY COMPLETED TEST SO FAR.<br/>
FUTURE RUNS AND CHARTS WILL BE ADDED HERE, ONE ROW AT A TIME.</sub></p>

<br/>

</div>

---

<div align="center">

<br/>

<details>
<summary><sub>THE ELEVEN RULES — TAP TO EXPAND</sub></summary>
<br/>
<p>Signals are generated at the close and executed at the next open.<br/>
The shift happens once, in one place. No same-bar fills.<br/>
Every trade records its signal date and trade date.<br/>
Costs and slippage assumptions are stated, not hidden.<br/>
Results are reported with drawdown, never return alone.</p>
</details>

<br/>

<p id="roadmap"><sub>ROADMAP</sub></p>

<p>More strategies — grid, momentum.<br/>
A compliance and risk layer: abnormal-trade detection,<br/>
regulatory rules expressed as code.<br/>
AI-assisted review of backtest results for compliance risk.</p>

<br/>

<p><sub>PYTHON &nbsp;·&nbsp; PANDAS &nbsp;·&nbsp; NUMPY &nbsp;·&nbsp; MATPLOTLIB</sub></p>

<br/>

<p><a href="https://github.com/Cyrus-yu888/Mini-Quant-Backtest/stargazers"><img src="https://img.shields.io/github/stars/Cyrus-yu888/Mini-Quant-Backtest?style=flat-square&color=30a14e&label=Star" alt="Star" /></a>
<a href="https://github.com/Cyrus-yu888/Mini-Quant-Backtest/issues"><img src="https://img.shields.io/badge/Ask_a_question-Issues-8e8e93?style=flat-square" alt="Issues" /></a></p>

<p><sub>FOR LEARNING AND TECHNICAL VALIDATION ONLY. NOT INVESTMENT ADVICE.<br/>NO REAL FUNDS ARE TRADED.</sub></p>

<br/>
<br/>

</div>
