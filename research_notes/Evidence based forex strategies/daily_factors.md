# FX Return Factors at Daily-and-Longer Horizons: Trend / TSMOM, Carry, Value, Cross-Sectional Momentum

> **Method note (read first).** All full-text fetches in this session failed: bis.org, aqr.com, stern.nyu.edu, city.ac.uk and columbia.edu were outside the session's allowed network domains. So every figure below comes from search-engine extracts of the primary papers, abstracts, working-paper drafts, or practitioner and blog sources, cited inline. Figures marked **[UNVERIFIED — from memory]** are standard values from the literature that I could NOT confirm in this session. They are kept only in Inferences/Gaps as hints for the developer to check against the PDFs. To fill the gaps, allow those hosts and re-run.

---

## 1. Time-series momentum / trend following in FX (MOP 2012; Hurst-Ooi-Pedersen; MA-crossover rules)

### Takeaway
Trend following is the best-documented FX factor over very long samples (positive in every decade since 1880 across a 67-market universe that includes currencies). But diversified trend did poorly through the 2010s (SG Trend Index about +0.4% to +1.8% p.a.) before a record 2022. A handful of major FX pairs alone is a much narrower bet than the diversified portfolios behind the headline Sharpe of about 0.8-1.0.

### Cited Findings
- **MOP (2012) scope:** significant time-series momentum in equity index, currency, commodity and bond futures for each of 58 liquid instruments. Returns persist for 1-12 months, then partly reverse at longer horizons. A diversified TSMOM portfolio earns abnormal returns with little exposure to standard asset-pricing factors and does best in extreme markets — [SSRN abstract](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2089463); [CBS PDF](https://research.cbs.dk/files/58851003/time_series_momentum_lasse_heje.pdf)
- **12-month profits are positive for every contract**, not just on average — [MOP paper via search extract](https://w4.stern.nyu.edu/facdir/lpederse/papers/TimeSeriesMomentum.pdf)
- **Diversified TSMOM Sharpe about 1.0** (secondary summary, not checked against the tables) — [themenonlab blog](https://themenonlab.blog/blog/time-series-momentum-hedge-fund-strategy-explained)
- **Lookbacks:** 1-, 3- and 12-month lookbacks all had positive average returns, and 12 months was the most profitable and statistically robust (secondary site) — [foxholm summary](https://foxholm.com/q/research/moskowitz-ooi-pedersen-time-series-momentum/)
- **Replication data:** AQR hosts the original MOP data for 1985-2009 — [AQR dataset page](https://www.aqr.com/Insights/Datasets/Time-Series-Momentum-Original-Paper-Data?aqrPDF=1)
- **Hurst, Ooi & Pedersen, "A Century of Evidence":**
  - Covers 1880 onward, 67 markets (commodities, equity indices, bonds, currencies).
  - Positive returns in every decade since 1880, low correlation to traditional assets.
  - Did well in 8 of the 10 largest crisis periods.
  - Exhibits are labelled "gross of fee, gross of cost". Transaction-cost and fee simulations are in Appendix B (not retrieved).
  - Sources: [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2993026); [PDF mirror](https://www.trendfollowing.com/whitepaper/Century_Evidence_Trend_Following.pdf); [JPM version](https://fairmodel.econ.yale.edu/ec439/hurst.pdf)
- **Hurst et al. full-sample figure:** one extract shows a Sharpe-type value of 0.77 for Jan 1880-Dec 2013. Its fee/cost basis is unconfirmed. One CBS record gives a 1903 start date, which conflicts with 1880 — [CBS portal](https://research.cbs.dk/en/publications/a-century-of-evidence-on-trend-following-investing-executive-summ/)
- **SG Trend Index in the 2010s** (decay evidence; sources conflict):
  - About +1.8% p.a. in the 2010s vs a 5.7% p.a. full-record average — [AQR "Trend-Following: Why Now?"](https://www.aqr.com/-/media/AQR/Documents/Whitepapers/Trend-Following-Why-Now-A-Macro-Perspective.pdf?sc_lang=en)
  - Another source: +0.4% annualised "lost decade" with a 21.8% max drawdown — [algotrader.ch](https://algotrader.ch/strategies/trend-following/) / [Price Action Lab](https://www.priceactionlab.com/Blog/2023/02/trend-ctas-momentum/)
  - The two use different date windows.
- **SG Trend Index 2022:** +27.35%, the best year since launch in January 2000. Gains came from short fixed income and long energy, not mainly FX — [alpha-week](https://www.alpha-week.com/2022-cta-index-performance-review); [The Full FX](https://thefullfx.com/year-end-drop-fails-to-dampen-stellar-2022-for-trend-followers/)
- **SG Trend Index construction:** equal-weighted, reconstituted annually, tracks the largest trend CTAs open to investment. One source gives about 4.9% p.a. compounded since 2000 — [alternativefortune](https://alternativefortune.com/blog/trend-following-funds-how-the-strategy-works-why-investors-allocate-to-it)
- **Neely, Weller & Dittmar (1997, JFQA 32(4)):**
  - Genetic-programming technical rules on six exchange rates, out-of-sample 1981-1995.
  - Out-of-sample excess returns of about 1-7% p.a. (as cited by the same authors' later work).
  - A follow-up found significant excess returns for 3 of 4 EMS rates out-of-sample 1986-1996.
  - Sources: [JFQA PDF](https://people.scs.carleton.ca/~dmckenne/5704/Papers/13.pdf); [Neely et al. intraday WP citing it](https://wrap.warwick.ac.uk/id/eprint/1846/1/WRAP_Neely_fwp99-02.pdf); [St. Louis Fed EMS WP](https://ideas.repec.org/p/fip/fedlwp/1997-015.html)
- **Okunev & White (2003, JFQA 38(2), 425-447), "Do Momentum-Based Strategies Still Work in Foreign Currency Markets?":**
  - Ranks currencies by comparing short- vs long-run moving averages, then goes long the strongest and short the weakest.
  - Sample January 1980-June 2000. Robust across base currencies and subperiods.
  - Profits come from the autocorrelation of returns, not a time-varying risk premium.
  - Sources: [JFQA PDF](https://my.liuc.it/MatSup/2006/F86032/Okunev-White_MomentumBasedStrategiesInFXMarkets-JFQA-2003.pdf); [Semantic Scholar](https://www.semanticscholar.org/paper/Do-Momentum-Based-Strategies-Still-Work-in-Foreign-Okunev-White/67e2aa6b41ac1052b535f552c4439d60ee82c25e)
- **Data-mining caveat:** a paper titled "Fooled by Data-Mining: The Real-Life Performance of Market Timing with Moving Average and Time-Series Momentum Rules" questions the real-life performance of MA/TSMOM rules — [ResearchGate](https://www.researchgate.net/publication/256056022_Fooled_by_Data-Mining_The_Real-Life_Performance_of_Market_Timing_with_Moving_Average_and_Time-Series_Momentum_Rules). Also see [Lessons from the evolution of FX trading strategies (JBF 2013)](https://www.sciencedirect.com/science/article/abs/pii/S0378426613002549), which studies how FX technical-rule profitability changed over time. Contents not retrieved.

### Inferences
- **Implementable TSMOM rule** (the MOP spec as given in the assignment; tables not re-verified):
  - Every month-end, signal_i = sign(r_i over the past 12 months, including carry/forward return).
  - Position_i = signal_i × (40% / σ_i), where σ_i is ex-ante annualised volatility. **[UNVERIFIED — from memory]** MOP use an exponentially weighted daily-squared-return estimate with a center of mass of about 60 days.
  - Hold 1 month.
  - For a retail bot, divide the 40% per-asset target by N pairs, or pick a portfolio vol target (for example 10%), to avoid extreme leverage.
- **Return definition:** use returns *including the financing differential* (total-return or forward-implied), not spot alone. Otherwise the trend signal on high-yielders is mis-measured.
- **Decay:** the 2010s weakness was broad-based (zero rates suppressed macro trends). Its FX-specific share is not documented in what I retrieved. 2022 was driven mostly by rates and energy, so a G10-FX-only trend bot should expect a lower Sharpe than the diversified headline. A realistic planning range is ~0.2-0.5 net. This is inference, not a sourced figure.
- **MA-crossover robustness:** Okunev-White's design uses relative MA ranking across currencies, which makes it cross-sectional rather than pure time-series. NWD's rules were genetically searched. Both predate 2000, and published technical-rule FX profits are widely thought to have faded after the 1990s.

### Gaps
- Currency-sub-portfolio Sharpe ratio in MOP (2012). **[UNVERIFIED — from memory]** The diversified TSMOM Sharpe was above 1 gross over 1985-2009, and the currency sector was lower than the diversified portfolio. Check the paper's tables.
- Hurst et al. net-of-2/20 figures and the cost assumptions in Appendix B: not retrieved.
- An FX-only trend index series after 2010: not found.
- Exact NWD/Okunev-White Sharpe ratios and cost levels: not retrieved.

---

## 2. Carry trade (Lustig-Roussanov-Verdelhan 2011; Burnside et al.; Brunnermeier-Nagel-Pedersen 2008; Menkhoff et al. 2012 JF)

### Takeaway
Long high-rate / short low-rate currencies earned a Sharpe of about 0.5 pre-2008 (LRV, 1983-2008, after bid-ask), with negative skewness and crash risk. G10 carry lost roughly 20-30% in 2008. Performance after the GFC was weak for about a decade (peer-reviewed evidence), then G10 carry strongly recovered in 2022-2025 (news-level evidence). At OANDA, the ~2.5% admin fee charged on both legs of the financing rate removes most of the G10 rate differential, so retail "carry" mostly has to come from spot drift.

### Cited Findings
- **LRV (2011, RFS):**
  - Sort currencies into portfolios by forward discount / interest rate. Go long the highest-rate portfolio and short the lowest.
  - Over end-1983 to early-2008, a US investor earned a 4.8% annualised log excess return, Sharpe 0.54.
  - Other drafts report 0.50 after bid-ask spreads, plus 0.39 and 0.32. The differences are versions and samples.
  - HML_FX explains about 60-70% of the variation in average portfolio excess returns, depending on the draft.
  - Sources: [LRV draft](https://static1.squarespace.com/static/5e6033a4ea02d801f37e15bb/t/5f6152b0c295d97626e02ffa/1600213681295/Lustig_Roussanov_Verdelhan_common_risk_currency.pdf); [NBER w14082](https://www.nber.org/system/files/working_papers/w14082/w14082.pdf); [RFS version](https://www3.nd.edu/~nmark/GradMacroFinance/LustigRoussanovVerdelhan_RFS_2011.pdf)
- **Brunnermeier, Nagel & Pedersen (2008, NBER Macro Annual):**
  - Exchange-rate moves between high- and low-rate currencies are negatively skewed.
  - Skewness is more negative the larger the rate differential.
  - JPY (the funding currency) has the most positive skewness.
  - Crashes come from sudden carry unwinds when risk appetite and funding liquidity fall.
  - The skewness of individual crosses also shows up in portfolios.
  - Sources: [NBER w14473](https://www.nber.org/papers/w14473); [Princeton PDF](https://markus.scholar.princeton.edu/document/100); [discussion](https://nber.org/system/files/chapters/c7288/c7288.pdf)
- **Menkhoff, Sarno, Schmeling & Schrimpf (2012, JF 67(2) 681-718):**
  - Innovations in global FX volatility explain over 90% of the cross-section of returns across five carry portfolios (working-paper wording).
  - High-rate currencies co-move negatively with volatility shocks. Low-rate currencies hedge them.
  - Unexpected volatility matters more than expected volatility. Liquidity risk matters less.
  - Sources: [City WP](https://openaccess.city.ac.uk/id/eprint/3391/1/CTVOL_R3_v4_paper.pdf); [RePEc](https://econpapers.repec.org/RePEc:bla:jfinan:v:67:y:2012:i:2:p:681-718); [VoxEU](https://cepr.org/article/risk-carry-trades)
- **Burnside, Eichenbaum, Kleshchelski & Rebelo (RFS 2011, "Do peso problems explain the returns to the carry trade?"):**
  - A carry trade hedged with puts on the foreign currency (immune to peso events) still earns most of the return, so peso problems cannot explain a large share.
  - Carry portfolios have Sharpe ratios substantially above the US stock market's.
  - Sources: [NBER w14054](https://www.nber.org/system/files/working_papers/w14054/w14054.pdf); [Duke](https://dukespace.lib.duke.edu/items/245f5a49-ab66-45ab-8a6d-64b1c5054374/full)
- **Burnside et al. on costs and emerging markets:**
  - Bid-ask spreads in emerging markets are 2-4× those in developed markets. Some EM carry strategies have *negative* Sharpe after spreads.
  - An equally weighted carry portfolio shows an average payoff of about 4.6% (2011 review).
  - Price pressure means marginal Sharpe ratios are about zero even when average Sharpe ratios are positive.
  - Sources: [NBER w12916](https://nber.org/system/files/working_papers/w12916/w12916.pdf); [NBER w16942](https://www.nber.org/papers/w16942.pdf); [NBER w12489](https://www.nber.org/system/files/working_papers/w12489/revisions/w12489.rev0.pdf)
- **Daniel, Hodrick & Lu (Critical Finance Review 2017), G10 carry:**
  - Spread-weighting and risk-rebalancing positions improve performance.
  - Equity, bond, FX, volatility and downside-equity risks cannot explain profitability.
  - Results depend on base currency.
  - Sources: [CFR PDF](https://business.columbia.edu/sites/default/files-efs/pubfiles/6378/Daniel.Hodrick.Lu.Carry%20Trade.Critical%20Finance%20Review.2017.pdf); [NBER w20433](https://www.nber.org/system/files/working_papers/w20433/w20433.pdf)
- **2008 crash drawdown** (blog/newsletter sources; magnitudes conflict):
  - G10-only carry about −29% (SocGen/Barclays G10 carry indices) vs −73% for a broad EM-inclusive index — [halleytech](https://halleytech.substack.com/p/carry-trade-unwinds-1998-2008-2024-when-leverage-breaks)
  - A stylised carry strategy: −30% in the GFC and −12% in the Aug-2024 yen unwind — [halleytech](https://halleytech.substack.com/p/the-carry-trade-getting-paid-to-hold-a-currency)
  - A leveraged G10 carry strategy: about −20% in 2008 — [evidenceinvestor](https://www.evidenceinvestor.com/post/does-carry-trading-work)
- **Aug 2024 unwind:** USD/JPY fell from about 161 to about 144 (≈11% yen appreciation) in about a month — [halleytech](https://halleytech.substack.com/p/carry-trade-unwinds-1998-2008-2024-when-leverage-breaks)
- **Post-GFC decay (peer-reviewed):** "Currency carry trade: The decline in performance after the 2008 GFC" (J. Int. Financial Markets, Inst. & Money, vol. 76, 2022).
  - Carry performance deteriorated over the decade.
  - Factor loadings *rose* after the crisis, which the authors say is hard to square with a pure risk-premium story.
  - A citing paper attributes the decline to the disappearance of downside risk in the post-crisis portfolio.
  - Sources: [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S1042443121001670); [RePEc](https://ideas.repec.org/a/eee/intfin/v76y2022ics1042443121001670.html); [MDPI citing it](https://mdpi.com/1911-8074/18/4/190)
- **Brandes Institute:** the effectiveness of carry "disappeared in the years since 2007" — [Brandes PDF](https://rady.ucsd.edu/_files/brandes/long-term-thinking/currency-carry-trade.pdf)
- **Recent recovery (news aggregator, lower reliability):**
  - A Bloomberg 8-currency carry index gained about 18% in 2025, its best year since 2009.
  - Goldman reportedly said G10 carry conditions were the most favourable since 2000.
  - Source: [KuCoin news flash](https://www.kucoin.com/news/flash/dollar-funded-carry-trades-hit-longest-winning-streak-since-2008)
- **OANDA financing mechanics** (how a retail trader earns or pays carry):
  - Charge/credit = position value (size × 5pm ET price) × funding rate × duration × conversion to account currency, applied daily at 5pm ET.
  - Funding rate = market reference rate ± OANDA admin fee, quoted annualised.
  - Example: OANDA Canada uses an admin fee of 2.5% plus the alternative reference rate.
  - Short side: credited the basis rate minus 2.5%, which can be a net charge when the basis rate is below 2.5%.
  - The admin fee may also be raised by an additional borrowing cost on shorts.
  - Triple financing applies on one weekday (for crypto CFDs: 3 days charged Friday). Day count and fee vary by OANDA entity.
  - Sources: [OANDA US financing](https://oanda.com/us-en/trading/financing-fees); [OANDA Canada FAQ](https://help.oanda.com/ca/en/faqs/financing-costs-ca.htm); [OANDA AU FAQ](https://help.oanda.com/au/en/faqs/financing-costs-au.htm); [OANDA UK](https://oanda.com/uk-en/trading/financing-costs); [OANDA US FAQ](https://help.oanda.com/us/en/faqs/financing-costs-us.htm)

### Inferences
- **Implementable rule** (LRV / Daniel-Hodrick-Lu style, for a handful of majors):
  - Each month-end, rank G10 currencies by the short-term rate differential vs USD (or by forward discount).
  - Go long the top 2-3 and short the bottom 2-3.
  - Weight equally, or by spread and inverse volatility (DHL show spread-weighting and risk-rebalancing help).
  - Rebalance monthly.
- **OANDA economics:** with a ~2.5% admin fee applied to both the long-leg credit and the short-leg debit, a long-AUD/short-JPY position with, for example, a 4% rate gap would net roughly 4% − (fee spread). The exact fee structure per pair must be read from OANDA's live financing table (the API exposes financing rates per instrument).
  - **Implication:** much of the academic carry premium (4-5% p.a. gross across a whole portfolio) is consumed. Retail carry is viable only when rate gaps are large (as in 2022-2025). Use the broker's actual long/short financing rates, not FRED differentials, in the backtest.
- **Crash management:** BNP and Menkhoff et al. imply that carry loses when global FX vol spikes. A practical overlay is to cut carry exposure when realised G10 FX volatility (or VIX) jumps. This rule is motivated by these papers but not tested in them.

### Gaps
- DBCR (Deutsche Bank Currency Returns) index factsheet and drawdowns: not found in this session.
- Exact LRV developed-only HML_FX Sharpe: not found. The 2008-crisis loss for the academic portfolios themselves: not retrieved.
- A precise post-2010 G10 carry Sharpe from a rigorous source: not retrieved. The 2022 JIFMIM paper gives a qualitative decline only, as far as I saw.
- OANDA's current per-pair financing figures for 2026: not checked (pull them live via the API).

---

## 3. Value in FX (PPP / real-exchange-rate deviations; AMP 2013; Menkhoff et al. 2017 RFS "Currency Value")

### Takeaway
Raw real-exchange-rate value is the weakest of the three factors on its own (low Sharpe, slow signal). Adjusted for macro fundamentals, Menkhoff et al. report a Sharpe of about 0.8-0.9, but that adjustment uses data a retail developer cannot easily replicate. Value is useful mainly as a diversifier that is negatively correlated with momentum.

### Cited Findings
- **Menkhoff, Sarno, Schmeling & Schrimpf (2017, RFS 30(2) 416-441, doi 10.1093/rfs/hhw067):**
  - Real exchange rates predict the cross-section of currency excess returns.
  - Purging the RER of expected macro fundamentals (productivity, export quality, net foreign assets, output gap) gives a value strategy with a Sharpe of about 0.8-0.9 p.a.
  - The improvement comes mainly from lower volatility.
  - The information is distinct from carry and momentum.
  - Sources: [RePEc](https://econpapers.repec.org/RePEc:oup:rfinst:v:30:y:2017:i:2:p:416-441.); [City PDF](https://openaccess.city.ac.uk/id/eprint/14851/13/FXVALUE_Rev3_cepr.pdf); [VoxEU](https://cepr.org/article/currency-valuation-and-risk-premia); [DIW](https://www.diw.de/de/diw_01.c.553899.de/publikationen/externe_referierte_aufsaetze/2017_0002/currency_value.html)
- **Asness, Moskowitz & Pedersen (2013, JF), "Value and Momentum Everywhere":**
  - Value and momentum premia appear in eight markets and asset classes, including currencies, and the two are negatively correlated.
  - The 50/50 value-momentum combination across all asset classes has an annual Sharpe of 1.45 (published version). Drafts report 1.42 and 1.93 (rank-weighted).
  - The currency value measure is PPP-based.
  - Sources: [Wiley JF](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12021); [CBS postprint](https://research.cbs.dk/files/44523827/lasse_heje_pedersen_value_and_momentum_postprint.pdf); [NBER SI 2008 draft](https://users.nber.org/~confer/2008/si2008/AP/pedersen.pdf)
- **Practitioner backtest (Verdad):** simple carry, momentum and value models on 21 currency pairs vs USD gave Sharpe ratios of carry 0.21, momentum 0.75, value 0.14. The period is not stated in the extract. Verdad says each of the three had negative returns from 2010 onward — [Verdad](https://verdadcap.com/archive/understanding-systematic-fx-strategies)
- **Nucera, Sarno & Zinna (RFS 2024), "Currency Risk Premiums Redux":**
  - The value premium is statistically significant but economically small.
  - The pricing kernel is dollar plus two "weak but high-Sharpe" factors (carry, momentum).
  - Sources: [RFS PDF](https://academic.oup.com/rfs/article-pdf/37/2/356/56254962/hhad049.pdf); [WU WP](https://www.wu.ac.at/fileadmin/wu/d/ri/isk/VSFX_2022/Paper/Session_V_2a_Sarno_Currency_Risk_Premia_Redux_0629.pdf)
- **Baku et al.** (sample 2000-2018): value contributes little to currency returns, carry explains more, and the G10 risk factor has been flat since 2010 — [Roncalli site PDF](http://thierry-roncalli.com/download/Factor_Investing_Currency.pdf)
- **Third-party long-sample estimates (~2000-2024, unrefereed):** Sharpe about 0.55 carry, 0.45 momentum/trend, 0.35 value, 0.30 dollar. Blending helps because the factors crash at different times — [halleytech Substack](https://halleytech.substack.com/p/fx-as-a-factor-zoo-carry-value-momentum-and-dollar)

### Inferences
- **Implementable rule:**
  - Each month (or quarter), compute log RER_i = log(S_i) + log(CPI_US) − log(CPI_i), with S = USD per foreign unit.
  - Signal = −(RER_i now − its average over the past 5 years). Equivalently, buy currencies whose real value has fallen most over about 5 years.
  - Rank and go long the cheapest 2-3, short the dearest 2-3.
  - **[UNVERIFIED — from memory]** AMP define currency value as the negative of the 5-year change in RER (using spot and CPI, with a lag for CPI publication), but the extracts did not confirm the 5-year horizon.
- **Holding horizon:** value signals move slowly (half-lives of PPP deviations are measured in years), so turnover and costs are low. The cost is long stretches of underperformance.
- **Expected Sharpe:** for a handful of majors without the fundamental adjustment, expect a raw RER value Sharpe nearer 0.1-0.4, not 0.8-0.9. That is an inference from the Verdad 0.14 and Baku findings.

### Gaps
- Exact raw (unadjusted) RER value Sharpe and sample period in Menkhoff et al. (2017), and AMP's currency-only value Sharpe: not retrieved (full text blocked).
- Transaction-cost-adjusted value results: not retrieved.

---

## 4. Cross-sectional currency momentum (Menkhoff, Sarno, Schmeling & Schrimpf 2012 JFE)

### Takeaway
Ranking currencies on past returns and buying winners / selling losers gave up to ~10% p.a. spreads gross. Much of that is in high-cost, less liquid currencies, so bid-ask costs cut it sharply and limits to arbitrage are strong. For G10 majors the effect is materially weaker.

### Cited Findings
- **Menkhoff et al. (2012, JFE 106(3) 660-684):**
  - Up to 10% p.a. cross-sectional spread in excess returns between past winner and loser currencies.
  - Bid-ask spreads significantly lower profitability because momentum portfolios lean towards high-transaction-cost currencies, but costs do not fully explain the returns.
  - "Very effective limits to arbitrage" prevent easy exploitation.
  - Momentum has very different properties from carry and is not highly correlated with benchmark technical trading rules.
  - Behaviour is consistent with under- and over-reaction.
  - Sources: [RePEc](https://econpapers.repec.org/RePEc:eee:jfinec:v:106:y:2012:i:3:p:660-684); [UW PDF](https://faculty.washington.edu/ss1110/IF/Sarno%20Currency%20Momentum%20JFE%20%281%29.pdf); [BIS WP 366](https://www.bis.org/publ/work366.pdf); [City](https://openaccess.city.ac.uk/3296)
- **Okunev & White (2003):** the MA-based cross-sectional momentum described in Section 1 was profitable 1980-2000 across base currencies — [JFQA PDF](https://my.liuc.it/MatSup/2006/F86032/Okunev-White_MomentumBasedStrategiesInFXMarkets-JFQA-2003.pdf)
- **Nucera, Sarno & Zinna:** cross-sectional momentum is a "weak but high-Sharpe" priced factor in currencies — [RFS PDF](https://academic.oup.com/rfs/article-pdf/37/2/356/56254962/hhad049.pdf)

### Inferences
- **Implementable rule** (MSSS convention):
  - At each month-end, rank currencies on the past f-month excess return (spot change plus interest differential), with f = 1, 3, 6, 9 or 12.
  - Go long the top tercile/quintile and short the bottom. Hold h = 1 month.
  - **[UNVERIFIED — from memory]** In MSSS, the 1-month formation / 1-month holding strategy was the strongest, with returns concentrated in less liquid currencies.
  - With only 5-7 majors, use top-2 vs bottom-2.
- **Decay:** Verdad reports negative momentum returns after 2010 across its 21-pair universe (Section 3 source). Treat G10-only cross-sectional momentum as low-confidence.

### Gaps
- MSSS's exact Sharpe ratios before and after costs, the developed-only subsample, and subperiod decay: full text blocked (bis.org, city.ac.uk not allowed).

---

## 5. Combined factor portfolios, recent-decade performance, and data requirements

### Takeaway
Carry, momentum and value have low or negative pairwise correlations, so combining them raises the Sharpe:
- An equal-weight momentum + carry combination reached 0.98 vs 0.79 / 0.63 standalone.
- An AMP all-asset value + momentum combination reached 1.45.

But the rigorous and practitioner evidence agrees that FX factor premia were weak or negative in roughly 2010-2020. Carry rebounded in 2022-2025 and trend in 2022. A realistic net Sharpe for a G10-only retail multi-factor bot is plausibly 0.3-0.6. That range is an inference, not a sourced figure.

### Cited Findings
- **Momentum + carry combination:** FX momentum and carry standalone Sharpe 0.79 and 0.63, equal-weighted combination 0.98 (sample period not in the extract) — [J. Derivatives & Hedge Funds 2013](https://link.springer.com/article/10.1057/jdhf.2013.16)
- **AMP 50/50 value + momentum:** Sharpe 1.45 across all asset classes (not FX-only) — [Wiley JF](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12021)
- **Post-2010 weakness:**
  - Verdad: carry, momentum and value each had negative returns from 2010 onward — [Verdad](https://verdadcap.com/archive/understanding-systematic-fx-strategies)
  - Baku et al.: G10 risk factor flat since 2010 — [Roncalli PDF](http://thierry-roncalli.com/download/Factor_Investing_Currency.pdf)
  - Carry decline paper (2022) — [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S1042443121001670)
  - SG Trend about 0.4-1.8% p.a. in the 2010s — [AQR](https://www.aqr.com/-/media/AQR/Documents/Whitepapers/Trend-Following-Why-Now-A-Macro-Perspective.pdf?sc_lang=en)
- **Very long history counterpoint:** Quantpedia's review of 200+ years of FX carry, value and momentum reports robust long-run carry returns — [Quantpedia](https://quantpedia.com/fx-carry-value-momentum-strategies-over-their-200-year-history/); see also the [WU Vienna "Currency Investing Throughout" slides](https://www.wu.ac.at/fileadmin/wu/d/ri/isk/VSFX_2020/1_2a_Chen_FX_History_20200624.pdf)
- **Factor premia over time:** "How Do Factor Premia Vary Over Time? A Century of Evidence" (JOIM) is relevant but not retrieved — [PDF](http://spinup-000d1a-wp-offload-media.s3.amazonaws.com/faculty/wp-content/uploads/sites/3/2021/08/HowDoFactorPremiaVaryOverTime_JOIM.pdf)
- **Recent:** 2022 trend record (+27.35%) — [alpha-week](https://www.alpha-week.com/2022-cta-index-performance-review). 2025 carry +18% (news) — [KuCoin](https://www.kucoin.com/news/flash/dollar-funded-carry-trades-hit-longest-winning-streak-since-2008)
- **Macro-conditioned carry:** an example of practitioner work on improving carry with macro signals — [Macrosynergy](https://macrosynergy.com/research/macro-quantamental-fx-carry/)

### Inferences
- **Suggested combined bot** (synthesis, not from a single paper):
  - Universe: EUR, GBP, JPY, CHF, AUD, NZD, CAD vs USD on OANDA (7 pairs).
  - Monthly rebalance. Three sleeves, each scaled to equal ex-ante vol and summed:
    - (a) TSMOM sign(12m total return) per pair
    - (b) carry rank on OANDA long/short financing differential
    - (c) value rank on the 5-year RER change
  - Target about 8-10% portfolio vol. Cap gross leverage. Cut the carry sleeve when 1-month realised G10 FX vol exceeds about 1.5× its 1-year median.
- **Costs:** monthly rebalancing of majors at OANDA spreads (~1-2 pips on EUR/USD, wider on crosses and NZD) is small relative to the signals. Financing fees, not spreads, are the main drag for carry and for any long-held position. Model the financing explicitly from OANDA's instrument financing rates.

### Data requirements (free)
- **Daily FX spot:** OANDA v20 API candles (`/v3/instruments/{instrument}/candles`, daily granularity, history back to roughly 2005) or FRED H.10 series (DEXUSEU, DEXJPUS, DEXUSUK, DEXSZUS, DEXUSAL, DEXUSNZ, DEXCAUS).
- **Short-term interest rates:**
  - FRED: 3-month interbank / OECD MEI series (IR3TIB01xxM156N for each country), SOFR/€STR/SONIA.
  - For live trading, use OANDA's own financing rates per instrument (via the API).
- **CPI for PPP:** FRED OECD CPI series (CPALTT01xxM657N / national CPI indices), monthly. Lag 1-2 months for publication.
- *Series IDs are from general knowledge of FRED naming and were not verified in this session; confirm before coding.*

### Gaps
- No rigorous post-2010 *G10-only, net-of-cost* combined-factor Sharpe was found.
- AQR / Man FX-specific factor returns for 2015-2025: not retrieved (aqr.com blocked).
- DBCR index history (it was discontinued; date not confirmed): not retrieved.
- A precise 2023-2026 performance record for the trend and carry indices: only news-level evidence for 2025 carry.
