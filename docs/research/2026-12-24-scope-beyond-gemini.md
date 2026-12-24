# Scope beyond the Gemini discussion

Author, 2026-12-24: the conversation is **not exhaustive**; add whatever is relevant to state-of-the-art crypto trading. The goal
is **a good SDK and good studies** on the subject. Rows D extend A to C of `2026-12-24-requirements-from-gemini.md`.

| # | Topic | Candidate content (to be confirmed or dropped by the research) |
|---|---|---|
| D1 | Volatility and tails | HAR-RV family, realised GARCH, jumps, rough volatility, EVT / filtered VaR, correlation breakdown, intraday and weekly seasonality |
| D2 | Price discovery | information share, lead-lag across venues, spot vs perp vs ETF vs CME, regional and stablecoin premia (Korea, BRL), fragmentation |
| D3 | Leverage and liquidations | open interest, liquidation cascades, auto-deleveraging, crowding indicators |
| D4 | Data quality | wash trading, outliers, outages, symbol changes, delistings |
| D5 | DeFi and token events | AMM liquidity provision, lending, staking and liquid-staking basis, unlocks, listings, airdrops, halving; public positions on on-chain perps |
| D6 | Text, attention and AI | news and social sentiment, LLM signals and agents, time-series foundation models, prediction markets |
| D7 | Bet design | triple barrier and meta-labelling, fractional Kelly, strategy allocation, drawdown control, strategy decay monitoring |
| D8 | Studies | a catalogue of falsifiable questions answerable with free data, one notebook each |

## Author's decisions (2026-12-24)

1. Orders are paper by default; real orders need an explicit opt-in, limits and a kill switch.
2. Venues besides IBKR: Binance, Bybit, OKX, Hyperliquid, Deribit.
3. Generic modules of commodities_quant are copied and adapted; there is no dependency on it.
4. Self-custody execution from MetaMask through KyberSwap. First chains: **Base and Polygon**.
5. Every data and execution provider sits behind an interface and a registry: start small, extend later without touching the core.
