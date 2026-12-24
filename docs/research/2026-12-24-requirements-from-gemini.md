# Requirements taken from the Gemini discussion

Source (current version, given by the author): <https://share.gemini.google/iqFlqj4ebEhD>. It replaces
<https://share.gemini.google/DdAGrSOkZf6E>, which held only part A. The text is an AI answer: every number and claim
below is a **claim to verify**, not a fact, until `docs/research/` confirms it from a primary source.

## A. State of the art in crypto trading
| # | Topic | What to cover |
|---|---|---|
| A1 | Market making | Avellaneda-Stoikov with inventory control, order-book imbalance, flow toxicity; cross-venue hedge |
| A2 | MEV / CEX-DEX | loss-versus-rebalancing (LVR) of AMM pools; private order flow (claimed very high entry barrier) |
| A3 | Funding and basis | cash-and-carry, cross-exchange funding arbitrage, funding prediction, multi-leg with options |
| A4 | Volatility | vol carry (implied minus realised), calendar spreads, BTC-ETH vol spread; Deribit |
| A5 | ML on microstructure | light GBDTs, CNN-LSTM / Transformers on L2/L3; fill probability; RL for slippage |
| A6 | StatArb and regimes | cross-sectional momentum / reversal in baskets, HMM switching between trend and reversion |
| A7 | On-chain flow | stablecoin mint / burn, lending utilisation, exchange net flow, tracked wallets; 1-7 day horizon |
| A8 | Operations | counterparty risk, off-exchange custody |

## B. Index methodology
| # | Topic | What to cover |
|---|---|---|
| B1 | Base weights | free-float cap with caps and redistribution, square root of (EWMA) cap, equal weight, total return with staking |
| B2 | Volatility target | `E_t = min(E_max, target / vol_{t-1})`, 365 days, EWMA and Yang-Zhang, dual window / closed-loop control, vol drag, exposure buffer |
| B3 | Risk weights | inverse vol, ERC with shrinkage, HRP and the stability of its tree, position limits |
| B4 | Factors | risk-adjusted momentum, size, value (cap / fees), carry (funding), positioning (OI), supply inflation; smoothed multifactor; trend and crisis-vol overlays |
| B5 | Rules | point-in-time universe, exclusion of stable / pegged assets, MDVT filter, rank buffer at reconstitution, multi-venue reference rate |

## C. Mean reversion and trend with exogenous series
| # | Topic | What to cover |
|---|---|---|
| C1 | Exogenous set | CME futures / options (basis over SOFR, slope, OI, COT), real yields, 2Y, 2s10s, breakevens, MOVE, gold, AUDUSD, AUDJPY, DXY, USDJPY, NQ/ES, VIX, HY spreads |
| C2 | Kalman residual | time-varying betas on orthogonalised factors, predict-only steps when TradFi is closed, OU residual; half-life filter, macro-event blackout, beta-neutral execution, OU bias check (AR(1), variance ratio) |
| C3 | Dislocations | CME basis vs offshore funding, conditioned CME gap, CME vs Deribit IV / risk reversal, COT read together with ETF flows |
| C4 | Macro-gated trend | multi-horizon TSMOM x smooth gate g(z_macro) x vol target, clipped |
| C5 | CME curve | asymmetric reading: moderate contango confirms, extreme contango = crowding, backwardation = stress |
| C6 | Lead-lag and gamma | TVP-VAR / sparse VAR spillovers; dealer net gamma regime |
| C7 | HMM regimes | joint crypto + exogenous inputs; smoothing by majority vote or hysteresis |
| C8 | Architecture | regime engine, orthogonal alphas (MR book + trend book), risk and execution layer with no-trade zone |
| C9 | Traps | 24/7 vs session calendars (strict as-of joins, no blind ffill, filter not smoother), release lags, collinearity (PCA / ridge), data snooping (CPCV, DSR), roll, margin and funding costs |
