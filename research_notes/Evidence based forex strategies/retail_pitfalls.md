# Why Retail FX Traders Lose Money, and Backtesting Pitfalls (with Safeguards for a Python Bot)

> Research note, compiled 2026-11-28. Method: web search snippets plus summaries of primary sources (ESMA, FCA, CFTC/NFA, broker disclosures, journal abstracts). Full-text fetches were blocked in this session for esma.europa.eu, wikipedia.org, ideas.repec.org, escholarship.org and clevelandfed.org, so several numbers come from search summaries of those primary pages, not from reading them directly. These are marked "(snippet)". Formulas marked "[from memory of the original paper, not re-verified this session]" need checking against the PDF before they go into code.

## Q1. Hard data on retail FX/CFD trader outcomes

### Takeaway
Regulators in the EU, UK and US, broker disclosures and academic studies all show the same thing. Roughly 2/3 to 9/10 of retail leveraged FX/CFD accounts lose money in a given period. Among people who day trade persistently, only about 1-3% earn a meaningful income over time. Unprofitable traders keep trading anyway, and there is no sign that they learn.

### Cited Findings
**EU (ESMA, 2018 product intervention)**
- ESMA's national regulators found that **74-89% of retail investor accounts typically lose money** on CFDs, with **average losses per client from EUR 1,600 to EUR 29,000** (ESMA press release, 27 March 2018). (snippet) — [ESMA press release](https://www.esma.europa.eu/node/84933); [ESMA notice of PI decisions](https://www.esma.europa.eu/sites/default/files/library/esma35-43-1135_notice_of_pi_decisions_on_cfds_and_binary_options.pdf)
- Measures in Decision (EU) 2018/796, applying from **1 August 2018**:
  - Leverage caps from **30:1 to 2:1**: 30:1 on major FX pairs, 20:1 on non-major pairs, gold and major indices.
  - A standardised risk warning that states the provider's percentage of losing retail accounts. The generic text uses the "74-89%" range.
  - Renewed in 3-month increments, for example from 1 November 2018.
  - (snippet) — [EUR-Lex Decision 2018/796](https://eur-lex.europa.eu/eli/dec/2018/796/oj/eng); [ESMA renewal](https://www.esma.europa.eu/es/node/86076)
- Context not re-verified this session: the final ESMA measures also included a 50% margin close-out rule per account, negative balance protection and a ban on trading incentives. These are widely documented but were not confirmed from a fetched source here.
- In a 2019 survey of 28 CFD providers' mandated disclosures, the share of losing accounts ranged from **54% to 83%, averaging about 76%**. — [BabyPips (secondary)](https://www.babypips.com/news/almost-80-percent-of-retail-traders-are-unprofitable)

**UK (FCA)**
- In CP16/40 (6 December 2016), the FCA's analysis of a representative sample of client accounts found **82% of clients lost money** on CFDs. The overview says "over 80% ... over a year". The consultation closed on 7 March 2017. A law-firm summary reports an average loss of about GBP 2,200 per client, but that figure was not found in the FCA's own text. — [FCA press release](https://www.fca.org.uk/news/press-releases/fca-proposes-stricter-rules-contract-difference-products); [CP16/40 PDF](https://www.fca.org.uk/publication/consultation/cp16-40.pdf)
- The FCA's permanent restrictions (CP18/38) mirrored ESMA's and were implemented in 2019. — [FCA CP18/38](https://www.fca.org.uk/publication/consultation/cp18-38.pdf)

**Broker disclosure (OANDA, UK/EU entity)**
- OANDA's current UK/EU warning: **"76.6% of retail investor accounts lose money when trading CFDs with this provider."** The reporting window is not stated in the snippet. These percentages are typically updated quarterly over a trailing 12 months, which is an inference. — [OANDA UK](https://oanda.com/uk-en); [OANDA CFDs](https://oanda.com/rw-en/trading/cfds)

**US (CFTC/NFA)**
- CFTC Rule 5.5 requires retail forex dealers (RFEDs/FCMs) to disclose, for **each calendar quarter of the most recent five years**, the number of non-discretionary retail forex accounts and the **percentage profitable and unprofitable**. Profitability is computed under §5.18(i). Firms must also file quarterly reports with NFA within 17 business days of quarter end. — [17 CFR 5.5 (Cornell LII)](https://www.law.cornell.edu/cfr/text/17/5.5); [NFA RFED reporting](https://www.nfa.futures.org/members/member-resources/files/rfed-reporting.html); [NFA Forex Regulatory Guide](https://www.nfa.futures.org/members/member-resources/files/forex-regulatory-guide.html)
- Example: IG US, **Q1 2024 (quarter ending 31 March 2024): 7,816 active non-discretionary accounts, 36.23% profitable** (so about 64% unprofitable). — [IG US public disclosures](https://www.ig.com/us/public-disclosures-and-risk-disclaimer)
- Industry aggregate, **Q4 2013: 33.6% of US retail forex accounts profitable, 66.4% unprofitable**. This is old and comes from a trade press compilation. — [Finance Magnates](https://www.financemagnates.com/forex/brokers/exclusive-q4-us-retail-forex-profitability-report-ib-1-again-while-oanda-slipping/amp/)
- Note: US quarterly "profitable" shares (about 30-40%) look better than EU/UK "lose money" shares (74-89%). The measurement differs: a single quarter versus a year or more, and active accounts only. Long-horizon loss rates are therefore higher than one-quarter snapshots suggest. This is an inference.

**Brazil — Chague, De-Losso & Giovannetti, "Day Trading for a Living?" (SSRN 3423101, revised June 2020)**
- Sample: everyone who began day trading **Brazilian equity index mini-futures from 2013 to 2015** and persisted for **at least 300 days**.
- **About 97% lost money.** Only **1.1% earned more than the Brazilian minimum wage**, and only **0.5% earned more than a bank teller's starting salary**. The full text reportedly says 0.4%, so sources differ slightly.
- The top earner made about **US$310 per day with a standard deviation of US$2,560**. There was **no evidence of learning**.
- [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3423101); [FGV repository](https://repositorio.fgv.br/items/e87d04fc-4b4c-4a56-ab5a-1c84c1afde1b); [Quantpedia summary](https://quantpedia.com/retail-day-trading-is-an-uphill-battle/)

**Taiwan — Barber, Lee, Liu, Odean (and Zhang)**
- "Learning, Fast or Slow", *Review of Asset Pricing Studies* 10(1):61-93, 2020; working title "Do Day Traders Rationally Learn About Their Ability?"
  - Aggregate day-trader performance is **negative**.
  - **74% of day-trading volume** comes from traders with a history of losses.
  - The abstract includes a "97% of day traders..." clause that was truncated in the snippet. The commonly quoted version is that 97% of persistent day traders lose money, but this was not verified here.
  - Experienced *unprofitable* traders continue at almost the same rate as profitable ones: **95.3% vs 96.4%** probability of day trading again within 12 months.
  - The authors conclude the evidence fits overconfidence and biased learning, not rational learning.
  - [Working paper PDF](https://faculty.haas.berkeley.edu/odean/papers/day%20traders/day%20trading%20and%20learning%20110217.pdf); [RePEc](https://econpapers.repec.org/RePEc:oup:rasset:v:10:y:2020:i:1:p:61-93.)
- Barber, Lee, Liu, Odean, "The Cross-Section of Speculator Skill", *Journal of Financial Markets* 18 (2014):1-24. Taiwan data 1992-2006: **fewer than 1% of day traders reliably earn abnormal returns net of fees**, and about **15%** earn abnormal returns in some specification. The 15% figure is reported in a secondary summary; the "<1% persistently profitable" framing is from memory of the paper and not re-verified. — [RePEc](https://econpapers.repec.org/RePEc:eee:finmar:v:18:y:2014:i:c:p:1-24)

**Retail FX social-network studies (Heimer)**
- Heimer (2016), "Peer Pressure: Social Interaction and the Disposition Effect", *Review of Financial Studies* 29(11):3177-3209; Cleveland Fed WP 16-18.
  - Data come from **myForexBook**, a social network for retail **forex** traders, linked to brokerage records.
  - Brokerages joined the platform at staggered times, which gives a natural experiment.
  - **Joining the network nearly doubles a trader's disposition effect**, and connected traders develop correlated levels of the bias.
  - Proposed mechanism: impression management.
  - [RePEc](https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:11:p:3177-3209.); [Cleveland Fed WP](https://www.clevelandfed.org/publications/working-paper/2016/wp-1618-peer-pressure-social-interaction-and-the-disposition-effect)
- Heimer & Simon (2015), "Facebook Finance: How Social Interaction Propagates Active Investing", Cleveland Fed WP 15-22.
  - Social communication makes recipients **more likely to trade actively, but not more profitably**.
  - The sample is a network of retail traders. The search snippet did not confirm it is the same myForexBook data, though Heimer's papers use it.
  - [Cleveland Fed WP 15-22](https://www.clevelandfed.org/publications/working-paper/wp-1522-facebook-finance-social-interaction-investing)

### Inferences
- A realistic prior for a new retail FX strategy is "loses money after costs". The burden of proof belongs on the backtest.
- Heavy losses even among *persistent* traders (Brazil, Taiwan) mean survivorship among traders does not rescue the average. Experience alone does not create an edge.

### Gaps
- Exact current OANDA reporting window, and IG UK/EU current percentage: not retrieved.
- An exact aggregate of recent (2023-2026) US NFA quarterly profitability across all RFEDs: no compiled source found.
- Full-text descriptive statistics from Heimer (2016), such as sample size and trader returns: fetch blocked.

## Q2. Mechanisms behind retail losses

### Takeaway
Losses come from a structural negative-sum drag (spread, commission, financing) multiplied by high leverage. Behavioural errors such as the disposition effect, overtrading and overconfidence add to it. Execution frictions (slippage, news spikes, gaps) and broker conflicts of interest (B-book) make it worse. Of these, the regulators' primary sources explicitly name leverage and complexity.

### Cited Findings
- ESMA attributed the significant retail losses to CFDs' **"inherent complexity" and "excessive leverage"**. This is why the remedy was leverage caps (30:1 down to 2:1) and margin and negative-balance rules. (snippet) — [ESMA](https://www.esma.europa.eu/node/84933)
- **Disposition effect:** retail FX traders sell winners too early and hold losers too long, and social exposure **nearly doubles** the effect. — [Heimer 2016, RFS](https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:11:p:3177-3209.)
- **Overtrading and overconfidence:** unprofitable day traders persist at nearly the same rate as profitable ones (95.3% vs 96.4%), and most volume comes from losing traders (74%). — [Barber et al. 2020](https://faculty.haas.berkeley.edu/odean/papers/day%20traders/day%20trading%20and%20learning%20110217.pdf)
- **Social amplification:** communication increases active trading without improving returns. — [Heimer & Simon 2015](https://www.clevelandfed.org/publications/working-paper/wp-1522-facebook-finance-social-interaction-investing)
- **No learning:** no evidence of learning in Brazilian futures day traders. — [Chague et al.](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3423101)
- **Spread costs vary over time:** OANDA publishes historical spread data per instrument. This is useful for modelling time-of-day and news-time widening in a backtest. — [OANDA historical spreads](https://oanda.com/uk-en/trading/historical-spreads)

### Inferences
These follow from the arithmetic of leverage and costs. They were not individually sourced in this session.
- **Cost drag × turnover.** Spread plus commission is a fixed cost per round trip. At high leverage it is a large fraction of equity per trade. Example: a 1-pip EUR/USD spread at 30:1 costs about 0.3% of margin per round trip, so 500 trades per year costs about 150% of margin before any edge.
- **Leverage turns variance into ruin.** At high leverage an ordinary adverse move triggers margin close-out, so losses are realised before mean reversion can happen.
- **B-book (market-maker) dealing.** When the broker internalises retail flow, client losses are broker revenue. That creates a conflict over pricing, requotes and asymmetric slippage. The 74-89% loss statistics make B-booking profitable for brokers. No primary source on asymmetric slippage was retrieved here.
- **News and gaps.**
  - Spreads widen and liquidity thins around releases such as NFP and CPI.
  - Stop orders fill at the next available price, not the stop level.
  - The FX weekend gap (Friday 17:00 to Sunday 17:00 New York time) means stops can fill well beyond their level.
  - A backtest that fills at the stop price understates tail losses.
- **Swap/financing.** Positions held overnight pay or receive the rollover rate differential plus a broker markup. Holding the negative-carry side has a steady cost.

### Gaps
- No primary regulatory source was retrieved quantifying B-book share or slippage asymmetry. Possible leads: FCA "Dear CEO" letter on CFD review findings ([FCA](https://www.fca.org.uk/publication/correspondence/dear-ceo-letter-cfd-review-findings.pdf)) and NFA enforcement cases. Not fetched.
- No academic source was retrieved quantifying news-time slippage for retail FX.

## Q3. Backtesting and statistical pitfalls, with concrete safeguards

### Takeaway
The dominant failure is selection bias from testing many variants and reporting the best (data snooping or overfitting). Tools exist to measure and correct it:
- White's Reality Check and Hansen's SPA test
- The Deflated Sharpe Ratio
- PBO via CSCV
- A Harvey-Liu-Zhu-style t > 3 hurdle

Mechanical biases come next: look-ahead, mid-price fills, ignored swaps, unrealistic fills and regime change. A Python pipeline should log every trial and apply these corrections automatically.

### Cited Findings
**Data snooping and multiple testing**
- **Sullivan, Timmermann & White (1999)**, *Journal of Finance* 54(5):1647-1691.
  - They extended Brock-Lakonishok-LeBaron's 26 rules to a universe of thousands of technical rules (the commonly cited figure is 7,846, from memory and not re-verified).
  - Data: **100 years of daily DJIA data, 1897-1996**. They used **White's Reality Check bootstrap** to adjust for snooping.
  - Commonly reported result, from memory of the paper: the best rule looked significant in-sample, but its superiority did not hold in the 1987-1996 out-of-sample period once snooping was accounted for.
  - [RePEc](https://econpapers.repec.org/RePEc:bla:jfinan:v:54:y:1999:i:5:p:1647-1691); [PDF (K. Sheppard teaching copy)](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)
- **Harvey, Liu & Zhu (2016)**, "...and the Cross-Section of Expected Returns", *Review of Financial Studies* 29(1):5-68.
  - Documents about **316 published factors**; a later paper cites 314.
  - Argues a new factor needs **t > 3.0** rather than 2.0, and that "most claimed research findings in financial economics are likely false."
  - [NBER w20592](https://nber.org/papers/w20592); [Fed FEDS paper citing 316](https://www.federalreserve.gov/econres/feds/files/2019016pap.pdf)
- **Bailey, Borwein, López de Prado & Zhu**, "The Probability of Backtest Overfitting", *Journal of Computational Finance* (2017), DOI 10.21314/JCF.2016.322.
  - Argues that standard hold-out is **"unreliable and inaccurate"** for investment backtests.
  - Proposes **PBO** estimated by **Combinatorially Symmetric Cross-Validation (CSCV)**.
  - [SSRN 2326253](https://papers.ssrn.com/abstract=2326253); [WMich ScholarWorks](https://scholarworks.wmich.edu/math_pubs/42)
- **Bailey & López de Prado (2014)**, "The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality", *Journal of Portfolio Management*.
  - DSR is the Probabilistic Sharpe Ratio with the benchmark raised from 0 to the **expected maximum Sharpe of N zero-skill trials**.
  - It adjusts for track length, skewness and kurtosis, using **Pearson kurtosis (normal = 3)**, not excess kurtosis.
  - [SSRN 2460551](https://papers.ssrn.com/abstract=2460551); [ML4T multiple-testing notebook](https://www.github.com/stefan-jansen/machine-learning-for-trading/blob/main/08_ml4t_workflow/01_multiple_testing); [quantt.co.uk explainer](https://www.quantt.co.uk/resources/deflated-sharpe-ratio)

**Exact equations to implement** [from memory of Bailey & López de Prado 2012/2014, not re-verified this session; structure confirmed by the search snippets above]

Probabilistic Sharpe Ratio. SR̂ is the non-annualised per-period Sharpe, T the number of return observations, γ₃ the skewness and γ₄ the Pearson kurtosis:

```
PSR(SR*) = Φ( (SR̂ − SR*) · sqrt(T − 1) / sqrt(1 − γ₃·SR̂ + ((γ₄ − 1)/4)·SR̂²) )
```

Expected maximum Sharpe under the null, across N independent trials. V[SR_n] is the variance of the trials' Sharpe estimates, γ ≈ 0.5772 (Euler-Mascheroni) and e is Euler's number:

```
SR₀ = sqrt(V[{SR_n}]) · [ (1 − γ)·Φ⁻¹(1 − 1/N) + γ·Φ⁻¹(1 − 1/(N·e)) ]
```

Deflated Sharpe Ratio:

```
DSR = PSR(SR₀)
```

Accept the strategy only if DSR > 0.95. Use the *effective* number of independent trials for N, for example by clustering correlated variants.

Minimum Track Record Length:

```
MinTRL = 1 + (1 − γ₃·SR̂ + ((γ₄−1)/4)·SR̂²) · (Z_α / (SR̂ − SR*))²
```

Minimum Backtest Length (Bailey, Borwein, López de Prado, Zhu 2014, "Pseudo-Mathematics and Financial Charlatanism"), for zero true Sharpe, N trials and target annualised in-sample Sharpe E[max]:

```
MinBTL ≈ 2·ln(N) / E[max_N]²   (years)
```

The paper's often-quoted example is that after about 45 independent trials, a 5-year daily backtest can be expected to show an annualised Sharpe of 1 by chance alone. This example is from memory and should be verified.

**PBO / CSCV algorithm** [from memory of the paper; verify]
1. Build a T×N matrix of per-period returns, one column per trial configuration.
2. Split the rows into S equal blocks (S even, e.g. 16).
3. For each of the C(S, S/2) combinations, use S/2 blocks as in-sample (IS) and the complement as out-of-sample (OOS).
4. Find the best IS configuration n*. Compute its OOS rank ω̄ (relative rank in (0,1)) and λ = ln(ω̄/(1−ω̄)).
5. PBO = fraction of combinations with λ ≤ 0, i.e. the IS-best config is at or below the OOS median.
6. Reject the strategy family if PBO is above about 0.2-0.5. The threshold is a design choice.

**Reality Check / SPA**
- White (2000, *Econometrica*) "Reality Check": a stationary bootstrap of the max over k strategies of the mean excess performance versus a benchmark. The p-value accounts for the full search universe.
- Hansen (2005, *JBES*) "SPA" studentises each strategy's statistic and drops very poor strategies, making it less conservative and more powerful.
- These citations are from memory; no primary source was fetched this session. Python implementation: `arch.bootstrap.SPA` (Kevin Sheppard's `arch` package) supports SPA and the Reality Check. From memory; verify the API.

### Pitfall → safeguard checklist (for the bot's research pipeline)
| Pitfall | Safeguard to implement |
|---|---|
| Data snooping / overfitting | Log **every** parameter set and variant tried, in a trial registry with returns series. Report DSR using N = effective trials. Run PBO/CSCV on the trial matrix. Run SPA/Reality Check versus a buy-and-hold or zero benchmark. Require t > 3 (HLZ) for the headline edge. |
| Single holdout reused | Use **walk-forward (anchored or rolling) optimisation** and a final **untouched holdout** (e.g. the last 20-30% of data, or the most recent 1-2 years), opened once. Use purged/embargoed CV for any ML labels whose horizon overlaps folds (López de Prado). |
| Too few trades / short history | Set a minimum trade count (e.g. ≥ 100-200 OOS trades; heuristic, unsourced). Check MinTRL and MinBTL. Report bootstrap confidence intervals of Sharpe and expectancy. |
| Look-ahead bias | Signals on bar t may only use data to the close of t−1 or the bar t close, with execution at t+1 open. Unit-test with "future-shuffle" checks: scramble future bars and confirm past signals do not change. Use point-in-time macro data with release timestamps, not revised values. Align time zones (FX daily close at 17:00 New York). |
| Survivorship | Less acute for major FX pairs, but it applies to broker or instrument lists, delisted CFDs, EM pegs and de-pegs (e.g. the CHF floor removal, 15 January 2015), and data vendors dropping instruments. Include dead or pegged periods. |
| Mid price instead of bid/ask | Backtest on **bid/ask** quotes: buy at ask, sell at bid. If only mid is available, add half-spread per side using **time-varying** historical spreads (e.g. OANDA historical spreads), widened around news and the 17:00 New York rollover. |
| Ignoring financing/swap | Apply daily rollover (interest differential plus broker markup) to positions held over 17:00 New York, with triple swap on Wednesday. Use broker-specific historical swap rates. |
| Unrealistic fills | Fill stops at the next tick or bar open beyond the stop, not at the stop price. Model **weekend gaps** (Sunday open versus Friday close). Add a slippage distribution (e.g. 0.5-2 pips on majors, wider on news). Do not assume limit fills when price merely touches the level. Cap size by liquidity. |
| Cost sensitivity | **Cost stress test:** rerun at 1.5×, 2× and 3× spread and slippage. Reject strategies whose Sharpe goes below 0 or DSR below 0.95 at 2× cost. Report the break-even cost per trade. |
| Regime change | Test sub-periods: pre/post 2008, the low-volatility 2012-2019 period, 2020 COVID, and the 2022 rate-hike cycle. Require positive performance in most sub-periods. Monitor live versus backtest drift with a CUSUM or sequential-probability test, and add a kill switch. |
| Leverage/ruin | Simulate margin calls and ESMA/FCA 30:1 caps with 50% close-out (or US 50:1 on majors). Use Monte Carlo trade-order reshuffles for drawdown distributions. |
| Expect backtest decay | Haircut the backtest Sharpe by **~50-75%** before sizing (see Q4). Paper-trade or deploy at minimal size for at least the MinTRL period. |

### Inferences
- Because retail FX edges are thin and costs are high, mid-price fills and zero-swap assumptions alone can flip a strategy's sign. Bid/ask modelling and cost stress testing deserve priority equal to the overfitting statistics.
- Computing DSR needs the full trial history. The trial registry is therefore the single most important piece of infrastructure.

### Gaps
- The exact DSR, MinBTL and PBO equations and numerical examples could not be re-verified against the PDFs because escholarship.org and wikipedia.org were blocked. They are written from memory of the original papers and are consistent with the snippet descriptions. **Verify before coding.**
- No primary sources were fetched for White (2000) or Hansen (2005).
- The exact rule count and out-of-sample result in Sullivan-Timmermann-White came from memory, not the fetched text.

## Q4. Typical out-of-sample degradation

### Takeaway
Expect live or out-of-sample Sharpe to be a fraction of the backtest. About **26% decay comes from statistical bias alone, out of sample** (McLean-Pontiff). The **median is about 73% for bank-engineered alternative beta strategies** (Suhonen et al.). More complex strategies decay more.

### Cited Findings
- **Suhonen, Lennkh & Perez (2017)**, "Quantifying Backtest Overfitting in Alternative Beta Strategies", *Journal of Portfolio Management* (Winter 2017).
  - Sample: **215 investment-bank alternative beta strategies**, from about 3,000.
  - **Median Sharpe: 1.20 in backtest versus 0.31 live**, a **median deterioration of about 73%**.
  - Only **18 of 215 (8.4%)** did as well or better live, and **65 (30%) had a negative live Sharpe**.
  - The most complex strategies suffered a Sharpe haircut **more than 30 percentage points greater** than simple ones.
  - **FX carry**, equity volatility and fixed-income curve strategies were relatively more consistent.
  - [Alpha Architect summary](https://alphaarchitect.com/looking-at-alternatives-avoid-complexity-and-magical-backtests/); [Risk.net](https://risk.net/node/5297666); [Aalto news](https://www.aalto.fi/en/news/professor-of-practice-antti-suhonens-paper-accepted-in-the-journal-of-portfolio-management)
- **McLean & Pontiff (2016)**, "Does Academic Research Destroy Stock Return Predictability?", *Journal of Finance* 71(1):5-32.
  - Covers **97 predictors**.
  - Returns are **26% lower out-of-sample**, which the authors call an upper bound on data mining, and **58% lower post-publication**.
  - That implies a **publication (arbitrage) effect of about 32%**.
  - Earlier working-paper versions used 82 characteristics.
  - [Paper PDF](https://www.gwern.net/doc/economics/2016-mclean.pdf); [CFA Institute digest](https://rpc.cfainstitute.org/research/cfa-digest/2016/06/does-academic-research-destroy-stock-return-predictability-digest-summary)
- Harvey-Liu-Zhu suggest "most" published findings are likely false, which supports large haircuts. — [NBER](https://nber.org/papers/w20592)

### Inferences
- For a self-built retail FX bot with no external review and many informal trials, a **50% haircut is a floor**, and 70-75% is a reasonable central planning assumption. A backtest Sharpe of 1.0 should be planned as roughly 0.25-0.5 live.
- These degradation figures come from equities and institutional products. Retail FX, with higher costs and execution frictions, likely degrades at least as much. That is an unverified extrapolation.

### Gaps
- No FX-specific published study of backtest-versus-live Sharpe degradation was found, beyond Suhonen et al.'s note that FX carry held up relatively well.
