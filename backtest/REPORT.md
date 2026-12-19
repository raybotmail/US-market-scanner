# Backtest report: short-term entry strategies for the 02 Orchestrator (19/12/2026)

This report covers four rounds of tests. Round 4, your hourly rules with 1% ATR sizing and a +2 ATR target held without a stop, is the latest and comes first.

## Round 4: hourly EMA 20/100 + 20-candle breakout, 1% risk per ATR, +2 ATR target, no stop

### Answer first
**My recommendation is not to trade this. Holding without a stop turned an account that looked like it was winning into one carrying large hidden losses.**
- **Headline result:** over 03/02/2025 to 18/12/2026, a $100,000 account ended at $105,300 (+5.3%), while SPY made +24.1%. On the way, the account fell 47% from its peak (low on 13/05/2026).
- **Every closed trade was a winner (123 of 123), but that is misleading.** Trades only close when they win. The 13 trades still open at the end were losing $125,700 between them, more than the account's entire value. They had gone a median 16.7 ATR against the entry (worst 44 ATR), and had been open a median of 101 trading days (oldest 448).
- **Realised gains of +$147,100 were almost cancelled by those open losses.** If those 13 were closed today, the two years would show almost nothing for a 47% drawdown.
- **With the 1 ATR stop enforced (1:2 reward to risk), it was worse:** 69% of 1,737 trades were stopped out, and the account lost 95% by May 2026. With costs, a 1:2 trade on an hourly ATR needs about a 41% win rate to break even. It achieved 31%.
- **Using a daily ATR instead of an hourly one:** with no stop, the account lost 25%, and two margin calls (02/05/2025 and 06/05/2026) force-sold 40 positions at a loss. With a 1 ATR stop it lost 67%.

**Conflict with your mandate:** the mandate caps each trade at 1% of buying power. Risking 1% of the account against a 1-hour ATR (median 0.9% of the share price) means a position of about 110% of the account per trade. These two rules cannot both apply. This test followed your new instruction, capped by the broker's 2× margin limit. Please confirm which rule you want before anything goes live.

### How the test worked
- **Entries:** exactly as in round 3. Large caps only; 1-hour candles; buys only when EMA20 is above EMA100, shorts only when below; signal when a candle closes beyond the previous 20 candles' high or low; entry at the next candle's open. A stock reporting earnings within about a week of the signal was skipped.
- **ATR:** 14-period ATR (average true range) of 1-hour candles, measured on the signal candle. This is the natural choice for a 1-hour system. The daily 14-day ATR was run as a comparison.
- **Size:** shares = 1% of current account value ÷ ATR, rounded down, so a 1 ATR move against the trade costs 1% of the account.
- **Exit:** at +2 ATR (profit target). Main case: no stop, so the trade stays open until the target is hit, however long that takes. Comparison: a stop at 1 ATR against the trade.
- **Account:** starts at $100,000, one position per stock, signals ranked by volume surge. Total positions may not exceed 2× the account (the usual overnight margin limit), and new trades are cut down or skipped when there is no room. If the account falls below 30% of the value of its open positions, the broker sells everything (a margin call).
- **Costs:** 0.20% of position value per round trip; shorts pay a 1% yearly borrow fee; money borrowed on margin costs 6% a year.

### Results

| Version | End value of $100k | Total return | Worst fall | Trades | Hit target | Stopped / forced out | Still open at end |
|---|---|---|---|---|---|---|---|
| **Hourly ATR, no stop (your rules)** | $105,300 | +5.3% | –46.9% | 136 | 123 | 0 | 13 |
| Hourly ATR, 1 ATR stop | $5,000 (simulation stopped May 2026) | –95.0% | –94.9% | 1,737 | 537 | 1,195 stopped | 5 |
| Daily ATR, no stop | $74,800 | –25.2% | –55.3% | 203 | 145 | 40 sold in 2 margin calls | 18 |
| Daily ATR, 1 ATR stop | $33,200 | –66.8% | –70.3% | 1,297 | 440 | 843 stopped | 14 |
| SPY buy and hold | $124,100 | +24.1% | –18.8% | – | – | – | – |

**Account value at the end of each quarter (hourly ATR, no stop):** 2025 Q1 $97,400; Q2 $118,200; Q3 $150,600; Q4 $151,800; 2026 Q1 $109,900; Q2 $98,700; Q3 $107,400; Q4 $105,300. The gains came early in 2025. Since then, the stuck trades have been eating them.

### What holding without a stop does (hourly ATR, no stop)
- **Time to target:** median 22 trading hours (about 3 days). Only 7% hit the target the same day. 1 in 10 took 38 trading days or more.
- **Worst point of each trade before it closed:** the median trade went 2.4 ATR against you, about 1% of the account at the size actually taken (the margin limit often cut positions below the planned size). 40% of trades went 3 ATR or more against you. 1 in 10 went 15 ATR or more, about 6% of the account. The worst trade went 57 ATR against you. The largest paper loss on a single position was 39% of the account.
- **Trades still open at the end:** 13 (5 buys, 8 shorts), with a combined paper loss of $125,700. Median 16.7 ATR against, worst 44 ATR, median 101 trading days open.
- **Capital gets locked up:** stuck positions used up the margin, so about 152,000 later signals had to be skipped and only 136 trades were taken in two years. A stuck trade costs you its own loss and also every trade you can no longer take.
- **The "1% risk" no longer means 1%:** without a stop, the most a trade can lose is not capped. For a short, there is no ceiling at all, since a rising share price can keep rising.

In plain terms, removing the stop does not remove losses. It postpones them and keeps them off the closed-trade record. The win rate looks perfect, but the risk sits in a few positions that keep getting worse. With leverage, one bad run can trigger a margin call, as it did twice in the daily-ATR version. The broker then sells at the worst moment instead of you choosing when.

### Why the 1:2 stop version also fails
On a 1-hour chart, 1 ATR is only about 0.9% of the share price, which is within normal hourly noise, so most trades are stopped out quickly. Costs of 0.20% per trade are about 0.22 ATR, which shrinks the reward to about 1.8 ATR and grows the risk to about 1.2 ATR. That raises the break-even win rate from 33% to about 41%. The entry signal only reached 31%. This matches round 3: the breakout entry has no edge to start with.

### Limits of round 4
- Only about 2 years of hourly data (from December 2024), so no 2018/2020/2022-type bear market. The April 2025 sell-off is the only real stress test.
- The no-stop result depends on a handful of trades. A different start date or a couple of different stocks could swing the headline figure by tens of percent either way. The pattern of a perfect closed-trade win rate alongside large open losses does not depend on the start date.
- Fills are assumed at the target or stop price (or the next open if price gapped through). Fast markets would fill worse.
- Large caps that collapsed and left the market are missing (survivorship). With no stop, that hides exactly the cases that would hurt most.

---

# Earlier rounds



## Round 3: 1-hour EMA 20/100 trend filter + 20-candle breakout, fixed holds

### Answer first
**My recommendation is not to trade this strategy. Not one of the 432 variants tested made money after costs.**
- **Your rules as described:** buy only when the 20-hour EMA is above the 100-hour EMA, short only when it is below, and enter when a 1-hour candle closes beyond the previous 20 candles' high or low. They lost about 0.25% per trade on same-day and 1-day holds, and more on longer holds. Shorts lost more than buys.
- **Before any costs it was already slightly negative** (about –0.04% per trade on same-day and 1-day holds). The breakout has no edge to start with, so cheaper trading would not fix it.
- **Every quarter lost money.** For combined buys and shorts on a 1-day hold, all eight quarters from early 2025 to late 2026 were negative (–0.17% to –0.30% per trade).
- **Changing the details didn't help either:** a 20/200 filter, no trend filter, entry at the signal candle's close instead of the next open, an exit on an EMA cross or opposite break, a 2×ATR stop, or switching the earnings filter off.
- **Win rate:** about 45% at a 1-day hold, with average wins (+1.8% to +2.2%) about the same size as average losses. Costs then make it negative.
- **SPY buy-and-hold over the same period** (03/02/2025 to 18/12/2026): +12.2% a year, worst fall –18.8% (April 2025).

**Short data period, read with care:** Yahoo only provides about 2 years of 1-hour candles (from 20/12/2024), so this round could not include the 2018, 2020 or 2022 sell-offs. The only real stress period is the April 2025 tariff drop. In general, two years is too short to prove that a strategy works. Here it is enough to reject this one: 65,000+ trades lost money in every quarter, with t-scores between –10 and –50. A result that consistent is very unlikely to be bad luck.

**Across all three rounds, the conclusion is the same.** None of the simple, mechanical entry rules tested (daily pullback, daily breakout, mirrored shorts, large caps, SPY regime filter, hourly EMA trend breakout) beat the 0.20% round-trip cost. The orchestrator should stay in report-only mode with "no trade" as the default. Any future idea should have its rules fixed before testing.

### What was tested
- **Data:** I reused the cached daily data and earnings dates. The only new download was 1-hour candles for the 970 stocks that were large (estimated market cap of $10B or more) and liquid at any point in the last two years. About 700 qualified on a typical day, judged on the previous day's figures.
- **Candles:** regular hours only, 7 a day (09:30, 10:30 … 15:30, the last one half an hour).
- **Trend filter:** exponential moving averages (EMAs) of the hourly close. The voice note said "200 and 100" once but described the rule as 20 against 100, so 20/100 is the main case and 20/200 a variant. "No filter" takes every breakout in either direction, to show whether the filter adds anything.
- **Trigger:** a candle closes above the highest high of the previous 20 candles (buy) or below the lowest low (short), about 3 trading days of candles.
- **Entry:** the next candle's open (main case) or the signal candle's close (variant).
- **Exits:** you set your own stops and targets, so I used reference exits: the same day's close, or the close 1, 2, 3 or 5 trading days later. A sixth exit closes the trade when the EMAs cross the other way or price closes beyond the opposite 20-candle extreme (at most 5 days). Each exit was run with and without a stop at 2× the daily ATR from entry.
- **Costs:** 0.20% per round trip; shorts also pay 1% a year borrow for each night held.
- **Earnings:** trades with earnings between entry and exit were skipped (main case). I also ran a version with no earnings filter.

##### Average result per trade after costs (entry at the next candle's open, no stop, earnings filter on; trades in brackets)

| Version | Side | Same day | 1 day | 2 days | 3 days | 5 days | EMA cross / opposite break |
|---|---|---|---|---|---|---|---|
| EMA 20/100 filter (your rules) | Buy | –0.24% (50,014) | –0.24% (35,974) | –0.29% (30,148) | –0.26% (26,369) | –0.25% (20,957) | –0.31% (22,436) |
| EMA 20/100 filter (your rules) | Short | –0.27% (41,212) | –0.25% (30,073) | –0.35% (25,431) | –0.46% (22,548) | –0.53% (18,166) | –0.71% (19,677) |
| EMA 20/100 filter (your rules) | Combined | –0.25% (91,146) | –0.25% (65,615) | –0.33% (54,336) | –0.36% (46,885) | –0.41% (35,758) | –0.50% (41,976) |
| EMA 20/200 filter | Buy | –0.23% (47,568) | –0.22% (34,119) | –0.26% (28,569) | –0.24% (24,962) | –0.21% (19,849) | –0.28% (21,259) |
| EMA 20/200 filter | Short | –0.26% (37,190) | –0.22% (27,128) | –0.31% (22,880) | –0.41% (20,309) | –0.50% (16,330) | –0.69% (17,684) |
| EMA 20/200 filter | Combined | –0.24% (84,720) | –0.22% (60,991) | –0.29% (50,757) | –0.32% (44,077) | –0.36% (34,131) | –0.47% (38,876) |
| No trend filter | Buy | –0.24% (71,524) | –0.30% (51,741) | –0.33% (43,470) | –0.34% (38,011) | –0.23% (30,009) | –0.25% (51,035) |
| No trend filter | Short | –0.25% (65,984) | –0.23% (48,263) | –0.29% (40,558) | –0.31% (35,729) | –0.40% (28,491) | –0.39% (52,145) |
| No trend filter | Combined | –0.25% (136,780) | –0.29% (94,900) | –0.35% (73,806) | –0.36% (60,040) | –0.41% (42,659) | –0.34% (86,348) |

Before costs (same rows as above, EMA 20/100 filter): buy Same day –0.04%, 1 day –0.04%, 2 days –0.09%; short Same day –0.07%, 1 day –0.04%, 2 days –0.15%.

##### Win rate and average win/loss (EMA 20/100 filter, 1-day hold, entry next candle)

| Side | Trades | Win rate | Average win | Average loss | Expectancy |
|---|---|---|---|---|---|
| Buy | 35,974 | 45% | +1.80% | –1.91% | –0.24% |
| Short | 30,073 | 45% | +2.16% | –2.18% | –0.25% |
| Combined | 65,615 | 45% | +1.96% | –2.03% | –0.25% |

##### Quarter by quarter (EMA 20/100 filter, combined buy and short, 1-day hold)

| 2025Q1 | 2025Q2 | 2025Q3 | 2025Q4 | 2026Q1 | 2026Q2 | 2026Q3 | 2026Q4 |
|---|---|---|---|---|---|---|---|
| –0.29% | –0.19% | –0.23% | –0.27% | –0.27% | –0.17% | –0.30% | –0.28% |

##### Portfolio vs SPY, 03/02/2025 to 18/12/2026 (3 positions max, a third each, EMA 20/100 filter)

| Version | Yearly return | Worst fall |
|---|---|---|
| SPY buy and hold | +12.2% | –18.8% |
| Same day, buy only | –38.42% | –61.79% |
| Same day, short only | –25.58% | –51.09% |
| Same day, combined | –42.23% | –66.74% |
| 1 day, buy only | –24.01% | –40.70% |
| 1 day, short only | +1.97% | –34.47% |
| 1 day, combined | –40.14% | –62.97% |
| 2 days, buy only | –22.57% | –40.51% |
| 2 days, short only | –16.07% | –48.90% |
| 2 days, combined | –28.27% | –49.76% |
| 3 days, buy only | –19.39% | –36.06% |
| 3 days, short only | –15.40% | –47.64% |
| 3 days, combined | –33.53% | –54.88% |
| 5 days, buy only | +6.68% | –22.69% |
| 5 days, short only | –15.04% | –38.25% |
| 5 days, combined | –19.03% | –40.75% |
| EMA cross / opposite break, buy only | +6.41% | –33.71% |
| EMA cross / opposite break, short only | –20.51% | –56.24% |
| EMA cross / opposite break, combined | –5.79% | –34.58% |

Notes on round 3:
- Losses per trade are much the same with the 20/100 filter, the 20/200 filter or no filter at all, so the EMA trend filter does not add an edge here.
- The 2×ATR stop changed results by 0.01–0.02% per trade. It rarely triggers within 1–2 days.
- The portfolio's worst fall is measured on closed trades only, so the true worst fall would be a little larger.
- One stock can trigger several times in a row. The trade counts allow one open position per stock at a time.


## Round 2 (daily candles): pullback vs breakout, longs and shorts, large caps

#### Answer first
**My recommendation is still to use neither strategy, long or short, as an entry rule for the 02 Orchestrator.**
- **Shorts make it worse, not better.** Every mirrored short rule lost money after costs at every hold length from 1 to 10 days, typically –0.1% to –0.7% per trade. The breakdown short was the worst rule in the whole test.
- **Large caps only (estimated market cap of $10 billion or more) did not change the picture.** Breakout longs still lost about –0.2% per trade. Pullback longs still lost at 1–3 day holds.
- **The SPY regime filter did not help.** Longs only when SPY is above its 200-day average changed almost nothing. Shorts only when SPY is below it got worse (for example, the 2-day pullback short fell from –0.25% to –0.48% per trade), because sharp rebounds in falling markets hurt short sellers.
- **Same single weak lead as round 1:** the 2-day-RSI pullback, long only, entered at the close and held 5–10 days, made +0.07% to +0.08% per trade (t-score about 2). It turns negative at 0.40% costs. As a portfolio it still lost money (–1.4% a year at a 5-day hold). The short mirror of the same rule lost –0.18% per trade.
- **Combined long and short books lost money at every hold length.** The shorts dragged down the long side. Nothing came close to SPY buy-and-hold (+13.4% a year, worst fall –33.7%).

A hold of 3, 5 or 7 days, which you said you are open to, helps the pullback long a little: it goes from losing at 1–2 days to roughly break-even at 3 days and a small gain at 5–7 days. That gain is too small and too fragile to trade.

#### What changed from round 1
- **Data:** I reused the cached prices and earnings dates. The only new download was today's market cap for the 2,862 stocks (of 2,924) that ever passed the scanner's filters.
- **Large caps:** a stock counts on a given day only if its estimated market cap that day is at least $10 billion. The estimate is today's market cap scaled by the price change, so it assumes today's share count. On a typical day about 566 stocks qualified, and 1,137 different stocks qualified at some point.
- **Mirrored shorts, the same criteria turned upside down:**
  - *Pullback short:* close below the 50-day average; 2 to 4 up days in a row on lighter volume; RSI(14) above 60 (mirror of below 40), above 55 (mirror of 45), or 2-day RSI above 90 (mirror of below 10). Exit when RSI(14) drops below 40 (2-day RSI below 30), on a close above the 50-day average, or at the maximum hold.
  - *Breakdown short:* close below the lowest low of the previous 20 days, on volume at least 1.5 times average, below the 50-day average. Exit on a close back above that old low, or at the maximum hold.
- **Short costs:** the same 0.20% trading cost, plus a borrow fee of 1% a year for each night held. Large caps are normally easy to borrow at well under 1%, so this is cautious. Before any costs, short results ranged from about –0.5% to +0.1% per trade, so cheaper borrowing would not rescue them.
- **Regime filter (tested as a variant):** longs only when SPY closed above its 200-day average on the signal day, shorts only when it closed below.
- **Holds:** 1, 2, 3, 5, 7 and 10 trading days, all reported in full.
- **Unchanged from round 1:** earnings filter, no look-ahead, entry at the next open or the signal-day close, 2×ATR reference stop and +2% target as variants, 3-position portfolio. The tables below use entry at the close (the better of the two) and no stop. The other variants are in results2.json and do not change the conclusion.

##### Average result per trade after costs, entry at the signal-day close, no stop (trades in brackets)

**No regime filter**

| Rule | Side | 1 day | 2 days | 3 days | 5 days | 7 days | 10 days |
|---|---|---|---|---|---|---|---|
| Pullback, 2-day RSI | Long | –0.18% (13,021) | –0.10% (12,364) | –0.02% (12,072) | +0.07% (11,413) | +0.08% (10,861) | +0.08% (10,285) |
| Pullback, 2-day RSI | Short | –0.27% (11,560) | –0.25% (10,890) | –0.19% (10,612) | –0.18% (9,837) | –0.21% (9,273) | –0.19% (8,609) |
| Pullback, 2-day RSI | Combined | –0.22% (24,581) | –0.17% (23,254) | –0.10% (22,684) | –0.05% (21,250) | –0.05% (20,134) | –0.04% (18,894) |
| Pullback, RSI(14) 45/55 | Long | –0.18% (2,190) | –0.18% (2,144) | –0.17% (2,112) | –0.14% (2,016) | –0.13% (1,945) | –0.17% (1,862) |
| Pullback, RSI(14) 45/55 | Short | –0.14% (2,322) | –0.15% (2,251) | –0.11% (2,171) | –0.29% (1,998) | –0.22% (1,888) | –0.11% (1,722) |
| Pullback, RSI(14) 45/55 | Combined | –0.16% (4,512) | –0.17% (4,395) | –0.14% (4,283) | –0.21% (4,014) | –0.17% (3,833) | –0.14% (3,584) |
| Breakout / breakdown | Long | –0.16% (15,804) | –0.19% (14,805) | –0.18% (14,166) | –0.21% (13,296) | –0.24% (12,734) | –0.17% (11,921) |
| Breakout / breakdown | Short | –0.38% (16,101) | –0.39% (14,921) | –0.46% (14,134) | –0.58% (13,150) | –0.57% (12,505) | –0.72% (11,688) |
| Breakout / breakdown | Combined | –0.27% (31,901) | –0.29% (29,722) | –0.32% (28,290) | –0.39% (26,433) | –0.40% (25,224) | –0.44% (23,586) |

**With SPY 200-day regime filter**

| Rule | Side | 1 day | 2 days | 3 days | 5 days | 7 days | 10 days |
|---|---|---|---|---|---|---|---|
| Pullback, 2-day RSI | Long | –0.20% (11,012) | –0.14% (10,461) | –0.08% (10,217) | +0.02% (9,640) | +0.03% (9,169) | +0.04% (8,666) |
| Pullback, 2-day RSI | Short | –0.39% (3,414) | –0.48% (3,205) | –0.41% (3,092) | –0.28% (2,836) | –0.31% (2,651) | –0.22% (2,438) |
| Pullback, 2-day RSI | Combined | –0.25% (14,426) | –0.22% (13,666) | –0.16% (13,309) | –0.05% (12,476) | –0.05% (11,820) | –0.02% (11,104) |
| Pullback, RSI(14) 45/55 | Long | –0.19% (1,814) | –0.19% (1,776) | –0.18% (1,751) | –0.14% (1,666) | –0.13% (1,606) | –0.17% (1,534) |
| Pullback, RSI(14) 45/55 | Short | –0.01% (731) | –0.15% (704) | –0.09% (670) | –0.51% (601) | –0.36% (548) | –0.22% (482) |
| Pullback, RSI(14) 45/55 | Combined | –0.14% (2,545) | –0.18% (2,480) | –0.15% (2,421) | –0.24% (2,267) | –0.19% (2,154) | –0.18% (2,016) |
| Breakout / breakdown | Long | –0.15% (13,802) | –0.17% (12,930) | –0.19% (12,383) | –0.22% (11,643) | –0.27% (11,163) | –0.18% (10,448) |
| Breakout / breakdown | Short | –0.67% (5,473) | –0.52% (5,100) | –0.54% (4,795) | –0.65% (4,497) | –0.71% (4,297) | –0.77% (4,002) |
| Breakout / breakdown | Combined | –0.29% (19,275) | –0.27% (18,030) | –0.28% (17,178) | –0.34% (16,140) | –0.40% (15,460) | –0.35% (14,450) |

##### Year by year (2-day hold, entry at close, no regime filter, average per trade after costs)

| Rule | Side | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| Pullback, 2-day RSI | Long | –0.50% | –0.03% | +0.38% | –0.23% | –0.37% | –0.00% | –0.18% | +0.10% | –0.10% |
| Pullback, 2-day RSI | Short | +0.09% | –0.56% | –0.73% | –0.45% | +0.25% | –0.24% | –0.42% | –0.26% | –0.28% |
| Pullback, 2-day RSI | Combined | –0.18% | –0.27% | –0.09% | –0.32% | –0.02% | –0.13% | –0.26% | –0.08% | –0.19% |
| Pullback, RSI(14) 45/55 | Long | –0.70% | –0.06% | –0.22% | –0.11% | –0.64% | –0.27% | –0.15% | –0.02% | +0.11% |
| Pullback, RSI(14) 45/55 | Short | +0.28% | –0.63% | +0.80% | –0.58% | +0.49% | –0.22% | –0.25% | –0.57% | –0.54% |
| Pullback, RSI(14) 45/55 | Combined | –0.19% | –0.40% | +0.40% | –0.33% | +0.03% | –0.24% | –0.18% | –0.32% | –0.19% |
| Breakout / breakdown | Long | –0.41% | –0.11% | –0.24% | –0.04% | –0.43% | –0.16% | –0.16% | –0.09% | –0.22% |
| Breakout / breakdown | Short | –0.21% | –0.36% | –0.50% | –0.84% | –0.19% | –0.35% | –0.21% | –0.02% | –0.79% |
| Breakout / breakdown | Combined | –0.29% | –0.21% | –0.38% | –0.43% | –0.27% | –0.25% | –0.18% | –0.06% | –0.51% |
| SPY (whole year) | – | –5.2% | +31.2% | +18.3% | +28.7% | –18.2% | +26.2% | +24.9% | +17.7% | +7.5% |

##### Portfolio vs SPY (3 positions max, a third each, entry at close, no stop)

| Version | Yearly return | Worst fall |
|---|---|---|
| SPY buy and hold | +13.4% | –33.7% |
| Pullback, 2-day RSI, long, 2 days | –15.4% | –80.4% |
| Pullback, 2-day RSI, long, 2 days, regime filter | –15.0% | –76.2% |
| Pullback, 2-day RSI, short, 2 days | –18.2% | –84.5% |
| Pullback, 2-day RSI, short, 2 days, regime filter | –8.2% | –53.8% |
| Pullback, 2-day RSI, combined, 2 days | –18.8% | –88.3% |
| Pullback, 2-day RSI, combined, 2 days, regime filter | –21.6% | –88.9% |
| Pullback, 2-day RSI, long, 5 days | –1.4% | –53.5% |
| Pullback, 2-day RSI, long, 5 days, regime filter | –1.3% | –46.1% |
| Pullback, 2-day RSI, short, 5 days | –11.1% | –69.5% |
| Pullback, 2-day RSI, short, 5 days, regime filter | –6.6% | –47.0% |
| Pullback, 2-day RSI, combined, 5 days | –8.6% | –69.1% |
| Pullback, 2-day RSI, combined, 5 days, regime filter | –7.6% | –60.4% |
| Pullback, RSI(14) 45/55, long, 2 days | –7.9% | –56.5% |
| Pullback, RSI(14) 45/55, long, 2 days, regime filter | –8.2% | –54.4% |
| Pullback, RSI(14) 45/55, short, 2 days | –12.3% | –70.0% |
| Pullback, RSI(14) 45/55, short, 2 days, regime filter | –4.2% | –31.9% |
| Pullback, RSI(14) 45/55, combined, 2 days | –19.9% | –87.1% |
| Pullback, RSI(14) 45/55, combined, 2 days, regime filter | –11.8% | –68.1% |
| Pullback, RSI(14) 45/55, long, 5 days | –4.0% | –55.3% |
| Pullback, RSI(14) 45/55, long, 5 days, regime filter | –3.3% | –43.8% |
| Pullback, RSI(14) 45/55, short, 5 days | –8.8% | –57.4% |
| Pullback, RSI(14) 45/55, short, 5 days, regime filter | –1.0% | –17.9% |
| Pullback, RSI(14) 45/55, combined, 5 days | –12.8% | –73.9% |
| Pullback, RSI(14) 45/55, combined, 5 days, regime filter | –4.1% | –48.5% |
| Breakout / breakdown, long, 2 days | –27.8% | –95.9% |
| Breakout / breakdown, long, 2 days, regime filter | –20.4% | –89.5% |
| Breakout / breakdown, short, 2 days | –24.6% | –94.0% |
| Breakout / breakdown, short, 2 days, regime filter | –5.4% | –60.5% |
| Breakout / breakdown, combined, 2 days | –22.8% | –92.5% |
| Breakout / breakdown, combined, 2 days, regime filter | –23.7% | –93.8% |
| Breakout / breakdown, long, 5 days | –27.3% | –95.6% |
| Breakout / breakdown, long, 5 days, regime filter | –19.8% | –87.2% |
| Breakout / breakdown, short, 5 days | –14.7% | –84.3% |
| Breakout / breakdown, short, 5 days, regime filter | +0.2% | –41.1% |
| Breakout / breakdown, combined, 5 days | –17.1% | –90.5% |
| Breakout / breakdown, combined, 5 days, regime filter | –21.8% | –90.6% |

Regime-filtered shorts show smaller yearly losses only because they trade on far fewer days (SPY was below its 200-day average about a fifth of the time). Per trade they lost more. The one +0.2% figure (5-day breakdown short with the filter) comes from rare trades and is not a usable edge: per trade it averaged –0.65%, and the result depends on a few large wins in 2020.

#### Stops and targets (combined long + short, 2-day hold)
- **2×ATR stop:** pullback –0.17% per trade becomes –0.18%; breakout stays at –0.29%. The stop barely matters at these hold lengths.
- **+2% target:** raises the win rate (pullback 46% to 52%, breakout 42% to 54%) but expectancy stays negative (pullback –0.17%, breakout –0.17%).

#### Baseline: any large cap, long or short
Buying any large cap above its 50-day average for 2 days lost –0.15% per trade after costs, and for 5 days –0.09%. Shorting any large cap below its 50-day average lost –0.31% at 2 days and –0.48% at 5 days. Shorting is a headwind in a market that rose about 13% a year. Some pullback shorts lost less than shorting at random, but none made money, and the breakdown short did worse than random.

#### Limits of this test (stated plainly)
1. **Survivorship bias:** only companies listed today are included. This flatters longs and penalises shorts, since companies that later collapsed and were delisted are missing. A true point-in-time database (for example Norgate or CRSP, both paid) would be needed to measure shorts fairly. Even so, the long side, which this bias helps, still did not work.
2. **Estimated market cap:** today's share count is applied to past prices, so firms that bought back or issued many shares are slightly misclassified. The cut-off of $10 billion is my choice; S&P 500 membership history was not available free.
3. **Dividends:** prices are not adjusted for dividends. Shorts are credited the ex-dividend price drop without paying the dividend, which slightly flatters shorts (about 0.01% per trade on average). Shorts still lost.
4. **Daily data only:** intraday entries and the scanner's 30-minute signals are not tested.
5. **Borrow fee** is an assumption (1% a year). Hard-to-borrow stocks would cost more. The mandate requires checking borrow with the broker before any real short.
6. **Free Yahoo data;** 62 stocks lacked a market cap and were left out.

#### Round 1 (all stocks of $15 or more, longs only)
The first run, on the full scanner universe, reached the same verdict: breakout lost money in every year and hold length, and pullback lost money at 1–2 day holds. Its tables are kept in results.json.

#### Suggested next step
These two families of rules do not give an edge after costs on daily data, in either direction, in small or large stocks. Rather than tuning them further, which risks fitting the past, I suggest:
1. Keep the orchestrator in report-only mode, with "no trade" as the default.
2. If you want another test, pick a different kind of signal, for example post-earnings drift or relative strength against the sector, and decide the rules before seeing results.

#### Files (Drive "02 Orchestrator" › "Backtest code and data")
- bt_data.py: downloads prices, splits, earnings dates and market caps (Yahoo, free).
- bt_run.py: round 1 (longs, all stocks). bt_run2.py: round 2 (longs and shorts, large caps, regime filter).
- bt_hourly_atr.py: round 4 (ATR sizing, +2 ATR target, no stop vs 1 ATR stop). results4.json plus one trade list per version (trades_*.csv).
- bt_hourly_data.py and bt_hourly.py: round 3 (1-hour EMA trend + 20-candle breakout). results3.json: all 432 round 3 variants with quarter splits.
- results2.json: all 1,152 round 2 variants with year splits and portfolio results. results.json: round 1.
- Code is also in PR 1 on GitHub (raybotmail/us-market-scanner, folder backtest/).
