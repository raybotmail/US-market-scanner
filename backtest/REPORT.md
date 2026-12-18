# Backtest report: pullback vs breakout entries (19/12/2026)

## Answer first
**Recommendation: adopt neither strategy as an automatic entry rule for the 02 Orchestrator.**
- **Breakout** lost money in every one of the 9 years tested, in every holding period, with or without a stop or target. It loses even before trading costs. Reject it.
- **Pullback** did less badly than breakout, but at the mandate's 1–2 day hold it also loses after costs (about –0.1% to –0.25% per trade). The version exactly as described (RSI(14) below 40) fires only about 17 times a year across 5,000 stocks, so it cannot feed a daily scan.
- The only result with a small positive edge is a pullback using a 2-day RSI, bought at the close and held up to 5–10 days: about +0.07% to +0.08% per trade after costs. It depends heavily on 2020, loses in 2018 and 2022 (the down years), turns negative if costs are 0.40% instead of 0.20%, and is outside the 1–2 day mandate. Not good enough to trade.
- SPY buy-and-hold over the same period: +13.4% a year, worst fall –33.7%.

Capital preservation comes first in the mandate, so "no trade" is the correct output of these two rules. The orchestrator should not rank scanner hits using either rule until a better-tested idea exists.

## What was tested (plain terms)
- **Period:** signals from 02/01/2018 to 18/12/2026. This includes three down markets: late 2018, the Covid crash (February–March 2020) and the 2022 bear market.
- **Universe:** the scanner's own list (5,145 US ordinary shares with Yahoo data). A stock only counted on a given day if that day it traded at $15 or more (real price, adjusted back for later stock splits) and averaged 500,000 shares a day over the previous 20 days.
- **Earnings:** past earnings dates from Yahoo for 2,806 stocks. A trade was skipped if earnings fell anywhere from the signal day to the exit day.
- **No peeking:** each signal uses only data up to that day's close. Two entry timings were tested: next morning's open (realistic if you approve overnight) and the signal day's close (realistic if you approve from the 15:45 scan).
- **Costs:** 0.20% per round trip (spread, slippage, commission), with a 0.40% stress test.
- **Holds:** 1 day (in at the open, out at the close: true intraday), 2 days (the mandate), 5 and 10 days (comparison).
- **Stops and targets:** your process has no fixed stop, so every variant was run four ways: no stop, a reference stop at 2 x ATR (average daily range) below entry, a +2% profit target (the mandate's provisional level), and both.

### Strategy 1: pullback in an uptrend
Close above the 50-day average; 2 to 4 down days in a row; average volume on those down days lower than the 20 days before; RSI(14) below 40. Exit on RSI(14) above 60, a close below the 50-day average, or the maximum hold. Because the RSI-40 version was so rare, two common variants were added: RSI(14) below 45, and 2-day RSI below 10 (exit when 2-day RSI is above 70).

### Strategy 2: momentum breakout
Close above the highest high of the previous 20 days, on volume at least 1.5 times the 20-day average, above the 50-day average. Exit when the stock closes back below the old 20-day high (failed breakout) or at the maximum hold.

### Benchmark: "any stock" baseline
Buying any liquid stock above its 50-day average, with the same holds and costs. This shows whether a rule adds anything beyond being in the market. It also offsets part of the survivorship problem described below.

## Results: trade by trade (earnings filter on, cost 0.20%, no stop)
Expectancy = average result per trade after costs. A t-score near 0 means the result could easily be luck. Above roughly 2 is the usual minimum before taking it seriously.

<table>
<tr><th>Rule</th><th>Hold</th><th>Entry</th><th>Trades</th><th>Win rate</th><th>Avg win</th><th>Avg loss</th><th>Expectancy</th><th>Before costs</th><th>t-score</th></tr>
<tr><td>Pullback RSI(14)&lt;40 (as specified)</td><td>2 days</td><td>next open</td><td>148</td><td>41%</td><td>+2.81%</td><td>–1.77%</td><td>+0.12%</td><td>+0.32%</td><td>0.5</td></tr>
<tr><td>Pullback RSI(14)&lt;45</td><td>1 day</td><td>next open</td><td>4,452</td><td>43%</td><td>+1.59%</td><td>–1.64%</td><td>–0.25%</td><td>–0.05%</td><td>–6.9</td></tr>
<tr><td>Pullback RSI(14)&lt;45</td><td>2 days</td><td>next open</td><td>4,359</td><td>43%</td><td>+2.49%</td><td>–2.21%</td><td>–0.19%</td><td>+0.01%</td><td>–3.7</td></tr>
<tr><td>Pullback 2-day RSI&lt;10</td><td>2 days</td><td>next open</td><td>24,742</td><td>47%</td><td>+2.21%</td><td>–2.25%</td><td>–0.13%</td><td>+0.07%</td><td>–6.3</td></tr>
<tr><td>Pullback 2-day RSI&lt;10</td><td>2 days</td><td>signal close</td><td>24,742</td><td>48%</td><td>+2.41%</td><td>–2.39%</td><td>–0.09%</td><td>+0.11%</td><td>–3.8</td></tr>
<tr><td>Pullback 2-day RSI&lt;10</td><td>5 days</td><td>signal close</td><td>22,760</td><td>55%</td><td>+3.02%</td><td>–3.49%</td><td>+0.07%</td><td>+0.27%</td><td>2.4</td></tr>
<tr><td>Pullback 2-day RSI&lt;10</td><td>10 days</td><td>signal close</td><td>20,546</td><td>58%</td><td>+3.02%</td><td>–3.95%</td><td>+0.08%</td><td>+0.28%</td><td>2.4</td></tr>
<tr><td>Breakout</td><td>1 day</td><td>next open</td><td>32,645</td><td>45%</td><td>+2.11%</td><td>–2.18%</td><td>–0.26%</td><td>–0.06%</td><td>–12.9</td></tr>
<tr><td>Breakout</td><td>2 days</td><td>next open</td><td>30,522</td><td>43%</td><td>+3.04%</td><td>–2.83%</td><td>–0.32%</td><td>–0.12%</td><td>–11.5</td></tr>
<tr><td>Breakout</td><td>2 days</td><td>signal close</td><td>30,521</td><td>43%</td><td>+3.32%</td><td>–3.00%</td><td>–0.26%</td><td>–0.06%</td><td>–8.5</td></tr>
<tr><td>Breakout</td><td>10 days</td><td>next open</td><td>24,608</td><td>35%</td><td>+6.67%</td><td>–4.24%</td><td>–0.39%</td><td>–0.19%</td><td>–7.5</td></tr>
<tr><td>Baseline: any stock</td><td>2 days</td><td>next open</td><td>all</td><td>47%</td><td>–</td><td>–</td><td>–0.20%</td><td>0.00%</td><td>–</td></tr>
<tr><td>Baseline: any stock</td><td>10 days</td><td>signal close</td><td>all</td><td>–</td><td>–</td><td>–</td><td>+0.02%</td><td>+0.22%</td><td>–</td></tr>
</table>

Points to note:
- Over 1–2 days a typical stock moves about ±2%, while the expected edge of these rules is under 0.1%. The 0.20% cost is larger than any edge found, so short holds are where these rules do worst.
- The breakout rule does worse than buying stocks at random: breakouts in this universe tended to give back gains over the next 1–10 days.

### Year by year (2-day hold, entry at signal close, average per trade)
<table>
<tr><th>Rule</th><th>2018</th><th>2019</th><th>2020</th><th>2021</th><th>2022</th><th>2023</th><th>2024</th><th>2025</th><th>2026</th></tr>
<tr><td>Pullback 2-day RSI</td><td>–0.47%</td><td>+0.03%</td><td>+0.56%</td><td>–0.28%</td><td>–0.50%</td><td>–0.05%</td><td>–0.28%</td><td>+0.08%</td><td>+0.04%</td></tr>
<tr><td>Pullback RSI(14)&lt;45</td><td>–0.46%</td><td>+0.02%</td><td>–0.13%</td><td>–0.26%</td><td>–0.50%</td><td>–0.33%</td><td>–0.08%</td><td>+0.01%</td><td>+0.39%</td></tr>
<tr><td>Breakout</td><td>–0.38%</td><td>–0.17%</td><td>–0.25%</td><td>–0.10%</td><td>–0.64%</td><td>–0.28%</td><td>–0.38%</td><td>–0.13%</td><td>–0.15%</td></tr>
<tr><td>SPY (whole year)</td><td>–5.2%</td><td>+31.2%</td><td>+18.3%</td><td>+28.7%</td><td>–18.2%</td><td>+26.2%</td><td>+24.9%</td><td>+17.7%</td><td>+7.5%</td></tr>
</table>
Both strategies did worst in 2018 and 2022, the falling markets, which is when capital preservation matters most. The best pullback year, 2020, came from buying the March crash, which a cautious process would probably have avoided.

## Results: as a portfolio vs SPY
Simulation rules: at most 3 open positions, at most 2 new per day, each a third of the account, best-ranked signal first (lowest RSI for pullbacks, highest volume surge for breakouts). Earnings filter on, costs 0.20%.

<table>
<tr><th>Version</th><th>Yearly return</th><th>Worst fall</th></tr>
<tr><td>SPY buy and hold</td><td>+13.4%</td><td>–33.7%</td></tr>
<tr><td>Pullback RSI(14)&lt;40, 2 days</td><td>+0.5%</td><td>–15.6%</td></tr>
<tr><td>Pullback RSI(14)&lt;45, 2 days</td><td>–11.1%</td><td>–76.4%</td></tr>
<tr><td>Pullback 2-day RSI, 5 days, signal close</td><td>–9.4%</td><td>–71.4%</td></tr>
<tr><td>Breakout, 2 days</td><td>–56.8%</td><td>–100%</td></tr>
</table>
Every version trails SPY by a wide margin. The portfolio figures are worse than the per-trade figures because a small loss per trade compounds over hundreds of trades a year. At your 1%-per-trade size the losses would be far smaller in pounds, but the direction is the same: the account would shrink slowly.

## Stops and the +2% target
- **2 x ATR reference stop:** on 1–2 day holds it was rarely hit and moved results by less than 0.05% per trade, sometimes slightly better and sometimes slightly worse. It does not rescue either strategy. Not having a fixed stop is not what is causing the losses.
- **+2% profit target:** it raises the win rate (pullback 2-day hold: 43% to 51%; breakout 5-day hold: 40% to 61%) but caps the winners. For pullbacks, expectancy went down. For breakouts it cut the losses but they stayed negative. A higher win rate does not mean more profit.

## Limits of this test (stated plainly)
1. **Survivorship bias:** only companies listed today are included. Firms that went bust or were delisted since 2018 are missing, which normally flatters long strategies. Results were negative even so, which makes the "reject" conclusion stronger, not weaker.
2. **No historical market cap:** the $100M floor could not be applied day by day. The $15 price and 500,000-share volume floors remove most small companies anyway.
3. **Daily data only:** the scanner works with intraday prices every 30 minutes. This test uses daily bars, so intraday entry timing and the scanner's intraday signals are not tested.
4. **Data source:** Yahoo Finance (free). Occasional bad prices are possible, so moves over 100% were discarded. Earnings dates were available for 2,806 of 2,924 stocks that ever qualified, and stocks without them were left out of the earnings-filtered runs.
5. **Costs** are an assumption. For very liquid large caps the true cost may be nearer 0.05–0.10%. Before costs the breakout was still negative, and the best 1–2 day pullback was about +0.1% per trade, so cheaper trading would not change the conclusion for the 1–2 day mandate.
6. **No fine-tuning:** settings were fixed before testing, apart from adding the two looser pullback variants after the specified version proved too rare. That limits curve fitting but does not rule out chance.

## Suggested next step
If you want to keep looking, the only lead worth a narrow follow-up is the 2-day-RSI pullback held up to 5 days. It would be re-tested on large caps only (for example, market cap of $2B or more), and only when SPY is above its 200-day average. That is a different mandate (a 5-day hold), so it is your decision. Otherwise the orchestrator should keep reporting candidates without an automatic entry rule, and "no trade" stays the default.

## Files
- `bt_data.py`: downloads prices, splits and earnings dates (Yahoo, free).
- `bt_run.py`: signals, trade simulation, portfolio simulation, statistics, chart.
- `results.json`: every one of the 128 variants with per-year and market-regime splits. `equity_curves.csv` and `equity_chart.png` hold the portfolio curves.
- Code is also on GitHub, branch `claude/project-thread-tn0yps` of raybotmail/us-market-scanner (folder backtest/).
