# Backtest report: pullback vs breakout, longs and shorts, large caps (19/12/2026, round 2)

## Answer first
**My recommendation is still to use neither strategy, long or short, as an entry rule for the 02 Orchestrator.**
- **Shorts make it worse, not better.** Every mirrored short rule lost money after costs at every hold length from 1 to 10 days, typically –0.1% to –0.7% per trade. The breakdown short was the worst rule in the whole test.
- **Large caps only (estimated market cap of $10 billion or more) did not change the picture.** Breakout longs still lost about –0.2% per trade. Pullback longs still lost at 1–3 day holds.
- **The SPY regime filter did not help.** Longs only when SPY is above its 200-day average changed almost nothing. Shorts only when SPY is below it got worse (for example, the 2-day pullback short fell from –0.25% to –0.48% per trade), because sharp rebounds in falling markets hurt short sellers.
- **Same single weak lead as round 1:** the 2-day-RSI pullback, long only, entered at the close and held 5–10 days, made +0.07% to +0.08% per trade (t-score about 2). It turns negative at 0.40% costs. As a portfolio it still lost money (–1.4% a year at a 5-day hold). The short mirror of the same rule lost –0.18% per trade.
- **Combined long and short books lost money at every hold length.** The shorts dragged down the long side. Nothing came close to SPY buy-and-hold (+13.4% a year, worst fall –33.7%).

A hold of 3, 5 or 7 days, which you said you are open to, helps the pullback long a little: it goes from losing at 1–2 days to roughly break-even at 3 days and a small gain at 5–7 days. That gain is too small and too fragile to trade.

## What changed from round 1
- **Data:** I reused the cached prices and earnings dates. The only new download was today's market cap for the 2,862 stocks (of 2,924) that ever passed the scanner's filters.
- **Large caps:** a stock counts on a given day only if its estimated market cap that day is at least $10 billion. The estimate is today's market cap scaled by the price change, so it assumes today's share count. On a typical day about 566 stocks qualified, and 1,137 different stocks qualified at some point.
- **Mirrored shorts, the same criteria turned upside down:**
  - *Pullback short:* close below the 50-day average; 2 to 4 up days in a row on lighter volume; RSI(14) above 60 (mirror of below 40), above 55 (mirror of 45), or 2-day RSI above 90 (mirror of below 10). Exit when RSI(14) drops below 40 (2-day RSI below 30), on a close above the 50-day average, or at the maximum hold.
  - *Breakdown short:* close below the lowest low of the previous 20 days, on volume at least 1.5 times average, below the 50-day average. Exit on a close back above that old low, or at the maximum hold.
- **Short costs:** the same 0.20% trading cost, plus a borrow fee of 1% a year for each night held. Large caps are normally easy to borrow at well under 1%, so this is cautious. Before any costs, short results ranged from about –0.5% to +0.1% per trade, so cheaper borrowing would not rescue them.
- **Regime filter (tested as a variant):** longs only when SPY closed above its 200-day average on the signal day, shorts only when it closed below.
- **Holds:** 1, 2, 3, 5, 7 and 10 trading days, all reported in full.
- **Unchanged from round 1:** earnings filter, no look-ahead, entry at the next open or the signal-day close, 2×ATR reference stop and +2% target as variants, 3-position portfolio. The tables below use entry at the close (the better of the two) and no stop. The other variants are in results2.json and do not change the conclusion.

### Average result per trade after costs, entry at the signal-day close, no stop (trades in brackets)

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

### Year by year (2-day hold, entry at close, no regime filter, average per trade after costs)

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

### Portfolio vs SPY (3 positions max, a third each, entry at close, no stop)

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

## Stops and targets (combined long + short, 2-day hold)
- **2×ATR stop:** pullback –0.17% per trade becomes –0.18%; breakout stays at –0.29%. The stop barely matters at these hold lengths.
- **+2% target:** raises the win rate (pullback 46% to 52%, breakout 42% to 54%) but expectancy stays negative (pullback –0.17%, breakout –0.17%).

## Baseline: any large cap, long or short
Buying any large cap above its 50-day average for 2 days lost –0.15% per trade after costs, and for 5 days –0.09%. Shorting any large cap below its 50-day average lost –0.31% at 2 days and –0.48% at 5 days. Shorting is a headwind in a market that rose about 13% a year. Some pullback shorts lost less than shorting at random, but none made money, and the breakdown short did worse than random.

## Limits of this test (stated plainly)
1. **Survivorship bias:** only companies listed today are included. This flatters longs and penalises shorts, since companies that later collapsed and were delisted are missing. A true point-in-time database (for example Norgate or CRSP, both paid) would be needed to measure shorts fairly. Even so, the long side, which this bias helps, still did not work.
2. **Estimated market cap:** today's share count is applied to past prices, so firms that bought back or issued many shares are slightly misclassified. The cut-off of $10 billion is my choice; S&P 500 membership history was not available free.
3. **Dividends:** prices are not adjusted for dividends. Shorts are credited the ex-dividend price drop without paying the dividend, which slightly flatters shorts (about 0.01% per trade on average). Shorts still lost.
4. **Daily data only:** intraday entries and the scanner's 30-minute signals are not tested.
5. **Borrow fee** is an assumption (1% a year). Hard-to-borrow stocks would cost more. The mandate requires checking borrow with the broker before any real short.
6. **Free Yahoo data;** 62 stocks lacked a market cap and were left out.

## Round 1 (all stocks of $15 or more, longs only)
The first run, on the full scanner universe, reached the same verdict: breakout lost money in every year and hold length, and pullback lost money at 1–2 day holds. Its tables are kept in results.json.

## Suggested next step
These two families of rules do not give an edge after costs on daily data, in either direction, in small or large stocks. Rather than tuning them further, which risks fitting the past, I suggest:
1. Keep the orchestrator in report-only mode, with "no trade" as the default.
2. If you want another test, pick a different kind of signal, for example post-earnings drift or relative strength against the sector, and decide the rules before seeing results.

## Files (Drive "02 Orchestrator" › "Backtest code and data")
- bt_data.py: downloads prices, splits, earnings dates and market caps (Yahoo, free).
- bt_run.py: round 1 (longs, all stocks). bt_run2.py: round 2 (longs and shorts, large caps, regime filter).
- results2.json: all 1,152 round 2 variants with year splits and portfolio results. results.json: round 1.
- Code is also in PR 1 on GitHub (raybotmail/us-market-scanner, folder backtest/).
