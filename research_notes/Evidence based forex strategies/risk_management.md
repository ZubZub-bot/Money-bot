# Risk Management for Systematic FX / Futures Trading: Evidence and Implementable Formulas

Research note scope and limits: This note draws on web searches run on 2026-11-28. Direct full-text fetches were blocked by the session network for people.duke.edu, man.com, quantpedia.com, run.unl.pt and stat.berkeley.edu. As a result, several numbers below come from search-result summaries of primary papers, not from the PDFs themselves, and each one says so. Formulas marked "derived" are standard mathematics written out here so they can be coded. They are not quoted from a cited source.

## 1. Volatility targeting / volatility scaling

### Takeaway
Volatility targeting reliably cuts tail risk across asset classes. In FX and other non-equity assets, however, it barely changes the Sharpe ratio: Harvey et al. (2018) report Sharpe gains mainly in risk assets (equities, credit), and a "negligible" effect for bonds, currencies and commodities. For momentum and trend strategies, scaling by recent realised variance produces large Sharpe gains and removes crashes; Barroso & Santa-Clara report a Sharpe ratio that roughly doubles. For an FX bot, the main reasons to vol-target are a stable risk budget and thinner left tails, not extra return on any single pair.

### Cited Findings
- Harvey, Hoyle, Korgaonkar, Rattray, Sargaison & Van Hemert, "The Impact of Volatility Targeting", Journal of Portfolio Management, Fall 2018. The study covers more than 60 assets, with daily data starting as early as 1926. Its result: "volatility targeting consistently reduces the likelihood of extreme returns" — [Harvey et al. PDF (Duke)](https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf); [Man Institute summary](https://www.man.com/maninstitute/the-impact-of-volatility-targeting)
- Same paper: Sharpe gains appear in risk assets (equities, credit). "For other assets, such as bonds, currencies, and commodities, volatility scaling has a negligible effect on realized Sharpe ratios" — [Man Institute summary](https://www.man.com/insights/the-impact-of-volatility-targeting); [Alpha Architect](https://alphaarchitect.com/volatility-targeting-improves-risk-adjusted-returns/)
- Mechanism: volatility clusters, so left-tail events tend to happen when volatility is already high and a vol-targeted portfolio has already cut its notional exposure. The equity and credit Sharpe gains are attributed to the leverage effect (the negative return–volatility link), which works like a momentum overlay — [Harvey et al. via search summary](https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf); [CFA Digest](https://rpc.cfainstitute.org/research/cfa-digest/2019/07/dig-v49-7-2)
- Critique: Bongaerts, Kang & van Dijk argue that a scaling factor built ex post (normalised to the full-sample volatility) adds look-ahead bias. Their implementable alternative reportedly reduces drawdowns and tail risk with lower turnover and leverage — [Quantpedia summary](https://quantpedia.com/the-impact-of-volatility-targeting-on-equities-bonds-commodities-and-currencies)
- Moreira & Muir, "Volatility-Managed Portfolios", Journal of Finance 72(4), 2017 (NBER w22208). Monthly factor returns are scaled by the inverse of the previous month's realised variance. For the market factor this gives an annualised alpha of 4.9%, an appraisal ratio of 0.33 and a roughly 25% higher Sharpe ratio than buy-and-hold. The abstract says the effect also holds for the currency carry trade — [NBER w22208](https://www.nber.org/papers/w22208); [published PDF](https://amoreira2.github.io/alan-moreira.github.io/VolPortfolios_published.pdf)
- Moreira–Muir weight: w_t = c / σ̂²_{t-1}, where c is a constant chosen so the managed and unmanaged series have the same full-sample variance. This normalisation is itself in-sample, which is the look-ahead issue raised in the critiques — [Lehigh follow-up paper (Cederburg, O'Doherty, Wang, Yan)](https://www.lehigh.edu/~xuy219/research/COWY.pdf)
- Replication caveat: Cederburg et al. report that, in out-of-sample head-to-head comparisons, volatility-managed portfolios do not systematically outperform their unmanaged versions across many factors — [Lehigh COWY paper](https://www.lehigh.edu/~xuy219/research/COWY.pdf)
- Barroso & Santa-Clara, "Momentum Has Its Moments", JFE 116(1), 2015, pp. 111–120. Momentum is scaled by realised variance of daily returns over the prior 6 months. Over 1927–2011, the Sharpe ratio of risk-managed equity momentum rises from 0.53 to 0.97, and the method "virtually eliminates crashes". It also works in the UK, France, Germany and Japan — [RePEc listing](https://econpapers.repec.org/RePEc:eee:jfinec:v:116:y:2015:i:1:p:111-120); [CFA Institute blog](https://blogs.cfainstitute.org/blog/2018/01/17/timing-the-market-momentum-and-beyond); [UNSW BusinessThink](https://www.businessthink.unsw.edu.au/articles/next-wave-yes-momentum-investing-can-be-rewarding)
- Futures trend following: Clare, Seaton, Smith & Thomas find that investors in commodity futures "would be better served by volatility weighting" — [City Univ. repository](https://openaccess.city.ac.uk/id/eprint/17846/1/COMMODITY%20pAPER.pdf)

### Inferences
- Implementable formula (derived; it follows the Harvey et al. / Barroso–Santa-Clara design, with ex-ante estimation only):
  - Daily log return per instrument: r_t.
  - EWMA variance: σ²_t = λ·σ²_{t-1} + (1−λ)·r_t², with λ around 0.94 (RiskMetrics daily convention), or a half-life of about 20–60 days, using λ = 0.5^(1/HL).
  - Annualised volatility: σ_ann,t = sqrt(252·σ²_t). Use 260 for FX trading days if preferred.
  - Position scale: s_t = min(σ_target / σ_ann,t, L_max). Apply it on the next bar, so σ is estimated with data up to t−1 only.
  - Notional_t = s_t × Equity_t × signal_t, where signal ∈ [−1, 1].
  - Typical parameters: σ_target of 10% annualised per strategy (Barroso–Santa-Clara used 12% for momentum; this figure is from memory and was not verified in this session). L_max is a hard cap; set it below the broker or regulatory leverage limit.
- Barroso–Santa-Clara variant: σ̂²_t = 21·Σ_{j=0}^{125} r²_{t−j}/126 (6-month window of daily returns). Weight = σ_target/σ̂_t, rebalanced monthly. The 126-day window and monthly rebalancing come from the search descriptions; the exact constants should be checked against the paper.
- Add a rebalancing buffer to limit turnover, for example trading only when |s_t − s_current|/s_current > 10–20%. Costs matter most in FX at short horizons.
- For single FX pairs, expect tail reduction (lower kurtosis, smaller worst day and worst month) and little Sharpe change. For an FX momentum or trend portfolio, the Barroso–Santa-Clara result suggests a larger improvement.

### Gaps
- Could not read the Harvey et al. PDF (domain blocked). Exact currency-level Sharpe before and after, kurtosis figures and their lookback choice (reportedly a blend of short and long EWMA windows) are unconfirmed.
- No Moreira–Muir currency-carry alpha numbers were retrieved.
- No currency-momentum version of Barroso–Santa-Clara was confirmed. Barroso & Santa-Clara's "Beyond the Carry Trade" (JFQA 2015) is the likely FX source but was not retrieved.

## 2. Stop-loss rules (fixed, ATR-based, trailing)

### Takeaway
Theory (Kaminski & Lo 2014) shows that stop-losses always lower expected return if prices follow a random walk. They can add value only when returns show momentum or regime persistence. Empirical support is strongest for momentum crash protection (Han, Zhou & Zhu: a 10% stop cut the worst monthly momentum loss from about −49.8% to about −11.4%). For trend-following systems, Clare et al. find that separate stop rules add little beyond a well-designed trend exit: the trend signal itself is the stop. ATR or volatility-scaled stops (e.g. the Turtle 2N rule) are the norm in practice, but I found no rigorous head-to-head evidence that ATR stops beat fixed-percentage stops.

### Cited Findings
- Kaminski & Lo, "When do stop-loss rules stop losses?", Journal of Financial Markets 18 (2014), 234–254. Under a random walk, simple 0/1 stop-loss rules always lower a strategy's expected return. Under momentum or regime-switching processes, explicit conditions exist where stops add value — [MIT DSpace](https://dspace.mit.edu/handle/1721.1/114876); [RePEc](https://econpapers.repec.org/RePEc:eee:finmar:v:18:y:2014:i:c:p:234-254)
- Kaminski & Lo empirical results: on monthly US equity data from 1950–2004, some stop-loss rules (switching from equities to long-term bonds) add 50–100 bps per month during stop-out periods. On daily futures data, some stop-loss policies raise expected return while substantially cutting volatility at longer sampling frequencies — [MIT DSpace](https://dspace.mit.edu/handle/1721.1/114876); [IDEAS](https://ideas.repec.org/p/hhs/sifrwp/0063.html)
- Han, Zhou & Zhu, "Taming Momentum Crashes: A Simple Stop-Loss Strategy" (2014/2016 SSRN). With a 10% stop on 1926–2013 US data, the worst monthly loss falls from −49.79% to −11.36% for equal-weighted momentum and from −64.97% to −23.28% for value-weighted. Average return is roughly unchanged or higher, and skewness turns positive. Results are gross of trading costs — [Alpha Architect review](https://alphaarchitect.com/taming-the-momentum-roller-coaster-fact-or-fiction/); [CXO Advisory](https://www.cxoadvisory.com/technical-trading/stop-losses-to-avoid-stock-momentum-crashes/)
- Critique of Han–Zhou–Zhu: stop thresholds were chosen from a range of options (data-snooping risk), and costs in illiquid stocks could erode the gains. Alpha Architect's replication found lower drawdowns and higher Sortino ratios but weaker growth and Sharpe than the unconstrained portfolio — [Alpha Architect](https://alphaarchitect.com/2016/08/taming-the-momentum-roller-coaster-fact-or-fiction/)
- Clare, Seaton, Smith & Thomas, "Breaking into the Blackbox: Trend Following, Stop Losses and the Frequency of Trading" (S&P 500). Stop-loss rules meant to limit drawdowns over time or by size "do not appear to be advantageous". The best stop-loss is "a change in the trend signal itself". End-of-month decision rules beat higher-frequency trading — [City repository PDF](https://openaccess.city.ac.uk/17842/8/BLACKBOX%20%20%20SSRN-id2126476.pdf); [Alpha Architect](https://alphaarchitect.com/trend-following-the-sp-500-some-practical-advice/)
- Turtle rules (practitioner, not peer-reviewed): N = 20-day ATR (Wilder-smoothed in the original; some versions use an EMA). The initial stop is 2N from entry. Units are added every ½N in favour, up to 4 units per market and direction. Each time a unit is added, all stops move to 2N from the newest entry — [MQL5 article on the original Turtle rules](https://www.mql5.com/en/articles/23448); [Turtle rules document (Google Docs export)](https://docs.google.com/document/d/1UwkToG7ucqipGVAI5yDi2PiFqJYa_2yDNZEgYosh-M4/export?format=pdf)

### Inferences
- When stops help: when the strategy's returns show positive serial correlation after losses (momentum or trend regimes), or when a stop moves capital into a positively-yielding alternative. When stops hurt: mean-reverting strategies (stops lock in losses just before reversion) and random-walk P&L (pure drag plus transaction costs and slippage, which is worse in FX when spreads widen at stop levels).
- Practical design for a trend or momentum FX bot (derived from the sources above):
  - Prefer the signal-reversal exit as the primary stop.
  - Add a catastrophic volatility-scaled stop at k·ATR_20, with k in [2, 3] (Turtle k = 2), as protection against gaps or events.
  - Trailing stop (Chandelier style): stop_long = max(stop_prev, HighestHigh_since_entry − k·ATR).
  - ATR_t = Wilder smoothing of TR, where TR = max(H−L, |H−C_{t−1}|, |L−C_{t−1}|), and ATR_t = ATR_{t−1} + (TR_t − ATR_{t−1})/20.
- For mean-reversion strategies, use time-based exits and position-size limits rather than tight price stops, which follows from Kaminski & Lo's theory.
- Backtest stops with realistic slippage: assume execution at the worse of the stop price and the next bar's open.

### Gaps
- No rigorous peer-reviewed study comparing ATR-based against fixed-percentage stops in FX specifically was found.
- Clenow's trailing-stop rules (e.g. a 3×ATR trailing stop in *Following the Trend*) were not retrieved or verified in this session.
- Exact Turtle correlated-market limits could not be confirmed. Commonly cited figures are 6 units for closely correlated markets, 10 for loosely correlated, 12 per direction in total, and 4 per single market; sources returned in this session disagreed.

## 3. Position sizing: fixed-fractional, Kelly / fractional Kelly, risk of ruin, leverage

### Takeaway
Full Kelly maximises long-run growth but produces deep drawdowns and very large short-term bets, especially when the edge is estimated with error. MacLean, Thorp & Ziemba recommend fractional Kelly for most investors. A practical retail FX rule is fixed-fractional risk of about 0.25–1% of equity per trade, sized by stop distance or volatility, with total portfolio leverage well below regulatory caps.

### Cited Findings
- MacLean, Thorp & Ziemba, "Long-term capital growth: the good and bad properties of the Kelly and fractional Kelly capital growth criteria", Quantitative Finance 10(7), 2010. Kelly asymptotically maximises the growth rate of wealth. Its bad properties include very large bets in short-term favourable situations and the possibility of losing most of one's wealth through bad scenarios even when every bet is favourable. Fractional Kelly corresponds to greater risk aversion (negative-power utility) — [Berkeley-hosted PDF](https://www.stat.berkeley.edu/~aldous/157/Papers/Good_Bad_Kelly.pdf); [IDEAS](https://ideas.repec.org/h/wsi/wschap/9789814293501_0039.html); [eScholarship](https://escholarship.org/content/qt5mr5k8qj/qt5mr5k8qj.pdf)
- Full Kelly's suggested wagers "may be very large, which makes it relatively risky in the short term", which is the motivation for fractional Kelly — [Ziemba chapter, Edinburgh](https://www.maths.ed.ac.uk/mckinnon/blackouts/StochOptFinanceAndEnergySpringer/Chap1_KellyZiemba.pdf)
- Turtle sizing (practitioner): Unit = (1% × Equity) / (N × $ value per point), so a 1N move equals about 1% of equity. With a 2N stop, risk per unit is about 2% of equity — [MQL5 Turtle article](https://www.mql5.com/en/articles/23448); [Turtle rules doc](https://docs.google.com/document/d/1UwkToG7ucqipGVAI5yDi2PiFqJYa_2yDNZEgYosh-M4/export?format=pdf)

### Inferences (derived formulas, standard mathematics)
- Continuous-time Kelly leverage for one strategy: f* = (μ − r)/σ², where μ and σ are annualised mean and volatility of the strategy's excess return. At f*, the growth rate is g* = SR²/2, and the strategy's volatility equals its Sharpe ratio (σ_p = SR).
  - Example: SR = 0.5 gives a full-Kelly portfolio volatility of 50%, which is far too high for retail. Half-Kelly gives 25% volatility.
- Fractional Kelly with fraction k: growth g(k) = (2k − k²)·g*. Half-Kelly (k = 0.5) gives 75% of the maximum growth rate at half the volatility, i.e. one quarter of the variance. Over-betting above 2× Kelly gives negative growth.
- Multi-asset Kelly: f* = Σ⁻¹(μ − r). This is highly sensitive to estimation error in μ, so shrink heavily. Realistic out-of-sample Sharpe ratios are often half the backtest value, so effective Kelly is lower still.
- Discrete Kelly for a win/loss system: f* = p − (1−p)/b, where p is the win rate and b the win/loss payoff ratio.
- Fixed-fractional position size (FX):
  - units = (risk_pct × Equity) / (stop_distance_in_price × pip_value_per_unit_in_account_ccy).
  - Typical risk_pct is 0.25–1%. With 1% risk, 10 consecutive losses cost about 9.6% (1 − 0.99¹⁰). With 2% risk, they cost about 18.3%.
- Volatility-based sizing (preferred for systematic portfolios): notional_i = (σ_target_i × Equity) / σ_ann,i, where σ_target_i = portfolio target / (√n × diversification adjustment).
- Risk of ruin (approximation for fixed-fractional betting with edge): RoR ≈ exp(−2·μ·D/σ²), where D is the drawdown fraction treated as "ruin" and μ, σ are per-period mean and volatility of the strategy at the chosen leverage. This is the Brownian-motion first-passage result.
  - Implication: halving leverage roughly squares the ruin probability (makes it far smaller), because μ/σ² doubles.
- Reasonable retail leverage: a portfolio volatility target of 8–15% annualised. FX majors have about 6–10% annual volatility, so this usually implies gross notional leverage of about 1–3× equity, far below the 30:1 or 50:1 regulatory caps.

### Gaps
- Could not fetch the MacLean–Thorp–Ziemba PDF to quote their simulation numbers (e.g. drawdown probabilities under full versus half Kelly). The half-Kelly 75%/50% figures above come from the derivation, not from that paper.
- I found no peer-reviewed evidence for a specific optimal per-trade risk percentage. The 0.25–2% range is practitioner convention, including the Turtles' 1% per N.

## 4. Drawdown control, daily loss limits, circuit breakers

### Takeaway
Grossman & Zhou (1993) give the theoretical rule: keep risky exposure proportional to the cushion above a floor set at a fixed fraction of peak equity. This allows a hard maximum-drawdown limit, but exposure shrinks toward zero near the floor, and the rule's optimality fails in discrete time with costs. Empirical evidence for ad hoc daily loss limits or drawdown circuit breakers in systematic strategies is thin. For trend strategies, Clare et al. find that drawdown-triggered stops did not help.

### Cited Findings
- Grossman & Zhou, "Optimal Investment Strategies for Controlling Drawdowns", Mathematical Finance 3(3), 1993, 241–276. The constraint is W_t ≥ α·M_t, where M_t is the running maximum of wealth and α ∈ (0,1). Under CRRA utility, the optimal risky allocation is proportional to the surplus W_t − α·M_t — [IDEAS](https://ideas.repec.org/a/bla/mathfi/v3y1993i3p241-276.html); [ar5iv follow-up paper](https://ar5iv.arxiv.org/html/1110.6289)
- Klass & Nowicki (2005) show that the Grossman–Zhou strategy loses its optimal long-run growth property in discrete time — [Lund Univ. record](https://lup.lub.lu.se/record/223851); [RePEc](https://econpapers.repec.org/RePEc:eee:stapro:v:74:y:2005:i:3:p:245-252)
- Grossman–Zhou assumes continuous rebalancing without costs. With costs, the policy is hard to implement near the drawdown limit — [arXiv 1801.01948](https://arxiv.org/pdf/1801.01948)
- Clare et al. find that stop-loss rules limiting drawdown by duration or size were not advantageous for trend following on the S&P 500 — [City repository](https://openaccess.city.ac.uk/17842/8/BLACKBOX%20%20%20SSRN-id2126476.pdf)

### Inferences (derived)
- Grossman–Zhou-style exposure scaler: exposure_t = base_exposure × clip((W_t − α·M_t)/((1−α)·M_t), 0, 1). For example, α = 0.8 means a hard 20% maximum drawdown, and exposure falls linearly to zero as drawdown approaches 20%.
- Drawback: after a drawdown, exposure is cut, so recovery is slow ("sticky" drawdowns). Consider a floor such as a minimum of 25% of base exposure, or resetting M_t slowly.
- Daily loss limit or circuit breaker: halt new entries for the day if intraday P&L < −k·σ_daily_portfolio (e.g. k = 3). This is mainly operational protection against bugs, data errors and flash events, such as the January 2015 CHF de-peg (see section 6). No academic evidence was found that it improves Sharpe.
- A volatility target (section 1) already de-levers automatically in turbulent periods, which covers much of what discretionary drawdown rules try to do.

### Gaps
- No rigorous empirical study of daily loss limits or trading halts for systematic FX was found within the search budget.
- The exact Grossman–Zhou closed form (including the role of the risk-aversion parameter) was not retrieved from full text.

## 5. Diversification across pairs, correlation and USD concentration; portfolio caps

### Takeaway
Diversification is the most reliable risk reducer, but FX pairs share base currencies. A book of EURUSD, GBPUSD, AUDUSD and NZDUSD is largely one USD bet. Portfolio-level risk should be measured on the covariance matrix and on net currency exposures, not by counting pairs. Combining trend and momentum signals and volatility-weighting across assets cut volatility and drawdowns in the multi-asset trend literature.

### Cited Findings
- Clare, Seaton, Smith & Thomas, "The Trend is Our Friend" (global asset allocation): combining momentum with trend following kept momentum-like returns "with much reduced volatility and drawdowns" — [Academia.edu copy](https://www.academia.edu/123490430/The_Trend_is_Our_Friend_Global_Asset_Allocation_Using_Trend_Following); [White Rose eprints](https://eprints.whiterose.ac.uk/id/eprint/94215/1/Multi_Asset_Paper_v11.2.docx)
- Turtle rules impose unit caps across correlated markets as well as per market (4 units per market; reported aggregate limits of 12 units) — [MQL5](https://www.mql5.com/en/articles/23448); [TradingView summary](https://www.tradingview.com/symbols/USDJPY/ideas/page-58)

### Inferences (derived)
- Portfolio volatility: σ_p = sqrt(wᵀΣw)·√252, using an EWMA covariance (λ ≈ 0.94–0.97). Scale all positions by σ_target/σ_p (portfolio-level vol targeting), with a gross leverage cap.
- Diversification multiplier (Carver-style): DM = 1/sqrt(wᵀρw), capped at about 2–2.5 to avoid over-levering on unstable correlations.
- Currency-exposure decomposition: convert each pair position into a net exposure per currency (e.g. long EURUSD 100k means +100k EUR and −100k USD-equivalent). Cap |net exposure| per currency, for example at ≤ 1× equity or a vol-based risk share. USD will dominate most retail books.
- Concentration caps: risk contribution per pair ≤ 20–25% of total portfolio risk, and per currency ≤ 40%. These are practitioner heuristics, not tested in the cited literature.
- Correlations rise in crises (risk-on/risk-off), so stress-test with correlations set to about 0.8–1.0 among risk currencies (AUD, NZD, CAD, EM) versus funding currencies (JPY, CHF, USD).

### Gaps
- No primary FX-specific study on optimal currency-exposure caps was retrieved.
- No quantitative estimate of how much diversification across G10 pairs raises Sharpe was retrieved in this session.

## 6. Regulatory leverage limits for retail FX

### Takeaway
Regulatory caps are a ceiling, not a target. In the EU (ESMA, now mirrored by national regulators) retail leverage is 30:1 on major pairs and 20:1 on non-majors and gold, with a 50% margin close-out and negative balance protection. In the US, CFTC rules set minimum deposits of 2% for majors (50:1) and 5% for others (20:1). The NFA designates the majors and can raise deposits, as it did for CHF in January 2015.

### Cited Findings
- ESMA product intervention (2018) on retail CFDs:
  - Leverage limits from 30:1 down to 2:1 depending on the underlying: 30:1 for major currency pairs; 20:1 for non-major pairs, gold and major indices.
  - Margin close-out at 50% of required margin, per account.
  - Negative balance protection; a ban on incentives; standardised risk warnings.
  - Adopted under MiFIR Art. 40 with 3-month renewals.
  - [ESMA press release](https://www.esma.europa.eu/press-news/esma-news/esma-adopts-final-product-intervention-measures-cfds-and-binary-options); [EUR-Lex Decision (EU) 2018/796](https://eur-lex.europa.eu/eli/dec/2018/796/oj/eng)
- National regulators took over the ESMA measures permanently (e.g. EUR-Lex 2019/679 and FCA statements) — [EUR-Lex 2019/679](https://eur-lex.europa.eu/eli/dec/2019/679/oj/eng/pdf); [FCA statement](https://www.fca.org.uk/news/statements/fca-statement-esma-temporary-product-intervention-retail-cfd-binary-options/printable/print)
- In February 2026, ESMA restated that derivatives meeting the CFD definition (raised in the context of perpetual futures) are subject to leverage limits, risk warnings, margin close-out and negative balance protection — [ESMA](https://www.esma.europa.eu/node/228326)
- US: 17 CFR 5.9 sets the minimum security deposit at 2% of notional for major currencies and 5% for others, i.e. maximum leverage of 50:1 and 20:1. The NFA designates the majors and reviews them at least annually — [eCFR 17 CFR 5.9](https://www.ecfr.gov/current/title-17/chapter-I/part-5/section-5.9); [CFTC final-rule Q&A](https://cftc.gov/CFTC/PressRoom/PressReleases/forexfinalrule_qa); [CFTC fact sheet](https://cftc.gov/CFTC/PressRoom/PressReleases/forexfinalrulefactsheet)
- The CFTC dropped its originally proposed 10:1 limit in favour of deposit parameters set by the Commission, with the NFA setting the levels — [CFTC Q&A](https://cftc.gov/CFTC/PressRoom/PressReleases/forexfinalrule_qa); [Federal Register 2010-21729](https://www.federalregister.gov/documents/2010/09/10/2010-21729/regulation-of-off-exchange-retail-foreign-exchange-transactions-and-intermediaries)
- After the January 2015 SNB franc de-peg, the NFA raised CHF-pair deposits to 5% — [Wikipedia: Retail forex](https://en.wikipedia.com/wiki/Retail_forex)

### Inferences
- Bot constraints:
  - Gross notional per position must stay at or below Equity × regulatory leverage. Keep a buffer so a 2–3σ move (or a gap like CHF 2015, roughly 30% intraday) does not trigger the 50% margin close-out.
  - With the vol-targeting design in sections 1 and 3, leverage of about 1–3× gross on G10 majors sits far inside every cap.
- Encode the broker's per-instrument margin rates in configuration, since brokers can set them stricter than the regulator, and enforce: used_margin/equity < 50% (operational ceiling, well before close-out).

### Gaps
- Could not confirm the current NFA list of major currencies, or whether the effective date was 2010 or later (sources disagreed).
- Did not verify other regimes (e.g. ASIC 30:1, Japan 25:1) in this session.
