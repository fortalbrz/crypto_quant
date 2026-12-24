# Brazil access, data terms, alerts and unattended operation

Research date 2026-12-24; every page was read on that date. Design stage, no package code. Public pages only; not
legal or tax advice. Evidence tags: **[run]** measured here; **[code]** source read (none used here); **[doc]**
technical documentation; **[page]** terms, law, notice or news page opened; **[snippet]** seen only in a search
result. A fact taken from a sister note says so and was not checked again. "Design" is
`docs/superpowers/specs/2026-12-24-crypto-quant-design.md`.

## 1. Verdict

- **Spot is the only product 0.2 can assume for a resident of Brazil.** Binance states that it does not and cannot
  offer derivatives to residents. Bybit restricts products "not permitted locally" and, according to the press, that
  means derivatives. OKX names Brazil among the places where it may restrict derivatives. Perpetuals stay in research,
  simulation and paper until the author's own account proves otherwise.
- **The runner needs a product gate per account**, fed by the venue's answer at runtime: legal entity, country,
  products. "The venue has perpetuals" says nothing about this account.
- **Spot changes the strategy set**: no shorts, no carry, no market-neutral book. A protective stop is a spot stop
  order, and the order type in design 11.1 has no stop.
- **The IBKR micro bitcoin future does not fit the limits.** One MBT is about 4,830 USD, against 25 USD per order and
  100 USD gross.
- **B3 expressly bans automated collection for any purpose.** No B3 provider, no committed B3 rows, no published B3
  chart without written permission. This conflicts with the author's answer to include B3 rows.
- **Kraken's terms ban scripts and data extraction.** By the design's own rule the swap guard loses that source and
  needs another; section 3.6 proposes one.
- **BCB (SGS and PTAX), NY Fed and US Treasury are open** and may feed committed notebooks, with attribution.
- **DeCripto replaced IN 1.888 on 2026-07-01.** The package records what the form asks, in BRL at the PTAX closing
  sell rate, and warns near 35,000 BRL a month. It computes no tax.
- **The target PC is not yet fit for unattended operation**, because it does not stay on day and night (4.3) [run]. The software side is feasible, but only on a machine that stays on.
  Until the author changes that habit or the machine, live trading and the hourly recorder have holes by design.
- **Silence must raise the alarm from outside.** Use Healthchecks.io for the heartbeat, and Telegram, e-mail and ntfy
  for events. A planned shutdown also raises that alarm. Assume restarts at any hour.

## 2. Findings A: access and rules for a resident of Brazil

### 2.1 Venues

| Venue | Brazil in the venue's own terms | Derivatives for a Brazilian retail user | Default |
|---|---|---|---|
| Binance | served by local entities | not offered locally; separate ADGM account on own initiative | spot |
| OKX | served; entity ambiguous for a new account | "may restrict" derivatives and P2P | spot, gate at runtime |
| Bybit | not a restricted country; local entity since 2026-09 | restricted; forced closure announced | spot |
| Hyperliquid | not named as restricted | open by its terms; no Brazilian authorisation found | off, author decides |
| Deribit | not in the restricted list | through Deribit Panama for eligible retail | off, author decides |
| IBKR | residents accepted | not in the list barred from US crypto futures | paper, experimental |

**Binance.** Source: the Portuguese FAQ on the changes of October 2026 [page, A1]. It was read on `binance.info`,
because `binance.com/en/terms` answered with a browser challenge, which was not bypassed. A secondary page agrees
[page, A2].

- Q13 and Q15: "não pode oferecer e não oferece serviços de derivativos (incluindo futuros) a residentes no Brasil".
- Since 2026-10-27 residents also lose margin, loans, Launchpool, Alpha 2.0 and other products. 22 tokens were
  delisted for Brazil: XVG, USDE, USTC, DCR, DUSK, PIVX, BB, MANTRA, ONE, GMT, TFUEL, ZIL, ONT, RVN, ACX, HIT, PYR,
  VANRY, VIC, ICX, SCRT, STORJ.
- Local entities: BBrasil Sociedade Prestadora de Serviços de Ativos Virtuais Ltda. (crypto) and Binance Brasil
  Corretora de Câmbio e Valores Mobiliários S.A. (payment account).
- Futures exist only in a **separate international account** (ADGM, Nest Exchange Limited), opened "por iniciativa
  própria". It cannot be the only account. Transfers between the two accounts are reported to the BCB.
- Since 2026-11-01 an international crypto transfer needs its purpose and the counterparty before release.
- **Custody stays abroad**: the custodian is still Nest Clearing and Custody Ltd. in Abu Dhabi (Q9), while the same FAQ
  calls the local account a domestic investment for tax from 2026-10-29 (Q23). Venue entity and custodian are therefore
  two different facts, see 2.4.
- A risk questionnaire must be answered within 30 days, or new trades are blocked.
- API: agent (MCP) sub-account permissions are not available to users in Brazil after 2026-10-27. The FAQ does not
  mention ordinary API keys or endpoints, and it does not mention options. Not verified: whether demo futures accept a
  Brazil account.
- [run] Public spot and `fapi` endpoints answer from this PC. That shows reachability, not permission.

**OKX.**

- The Risk and Compliance Disclosure, updated 2026-11-14, says that OKX "may restrict services in other jurisdictions
  including but not limited to [...] Brazil (specifically regarding our derivatives-related and P2P services)" [page,
  A3].
- **Two entities claim new Brazilian users.** The terms updated 2026-12-16 list OKX Sociedade Prestadora de Serviços
  de Ativos Virtuais Ltda. for residents "who registered on or after June 15, 2023", and OKX Fintech, S.A. de C.V. (El
  Salvador) for users registered on or after 2026-02-19 who reside in a list that ends "and Brazil". The Portuguese
  text says the latter covers residents "que possam acessar produtos e serviços específicos" [page, A4]. An account
  opened now matches both. A secondary page gives "Spot; no derivatives or P2P" for the local entity and "Spot,
  derivatives" for El Salvador [page, A5]. The El Salvador local terms were not read.
- Spot margin ended for the Brazil entity by 2026-10-30 "across Web, App, and API, including sub-accounts"; spot is
  not affected [page, A6].
- So "spot only" is the safe default, not a proven fact for a new account.

**Bybit.** Brazil is not in the service-restricted list [page, A7]. The notice of 2026-07-20 restricts products not
permitted locally and moves users to a local entity on 2026-09-24, with one account per CPF. Under "Enforcement
Actions" it announces that "any open positions will be force-liquidated" on 2026-09-21; it does not say whether this
meant every account or only those that failed the checks, and it **never names derivatives** [page, A8]. It is an
announcement; that it was carried out was not verified. Press quoting Bybit lists derivatives, margin, copy trading,
bots and loans as closed [page, A9]. A CVM stop order from 2022 exists: Ato Declaratório 20.123 [page, A10]. Ask Bybit
whether "bots" covers API trading.

**Hyperliquid.** The terms of 2026-06-15 restrict the US, Ontario and sanctioned territories; Brazil is not named. The
user is solely responsible for legality, including "laws governing leveraged or derivative trading". Automated use is
barred only beyond reasonable usage [page, A11]. These terms govern the web **Interface** at `app.hyperliquid.xyz`; no
separate terms for the API were found. No local entity and no CVM order were found.

**Deribit.** The restricted list of 2026-10-06 does not name Brazil [page, A12]. Eligible retail investors are
onboarded with Deribit Panama; a direct account needs qualified status [page, A13]. No local entity was found.

**IBKR.** Residents cannot trade B3 through IBKR [page, A14]. Clients barred from US crypto futures are residents of
Japan, Belgium, China or India, UK retail, and clients of some affiliates; Brazil is not listed [page, A15]. Absence
from that list is not a confirmation: availability "varies by affiliate and country of residence". Residents of Brazil
"might be eligible" for spot crypto [page, A19]. [run] BTC at 48,301 USD makes one MBT 4,830 USD; its size of 0.1 BTC
is [doc], via the connectors note.

**KyberSwap.** The FAQ excludes places that "include but are not limited to" Iran, North Korea, Myanmar, Cuba,
Venezuela, Belarus, Russia, Viet Nam, British Virgin Islands, Crimea, Sevastopol, Donetsk, Luhansk, Kherson and
Zaporizhzhia [page, A16]. **Brazil is not named.** The terms of 2026-09-01 also exclude residents of a country whose
laws prohibit the use [page, A17].

**Kraken**, for comparison: margin and futures are hidden for Brazil since 2026-10-30 and reachable only at the
client's initiative through foreign entities [page, A18].

### 2.2 Minimum sizes against the author's limits [run]

| Instrument | Minimum order | Fits 25 USD per order |
|---|---|---|
| Binance spot BTCUSDT, ETHUSDC | 5 USD | yes |
| Binance spot ETHBRL | 10 BRL | yes |
| Binance futures BTCUSDT | 50 USD, step 0.001 BTC: in practice 0.002 BTC, about 97 USD | **no** |
| Binance futures ETHUSDT | 20 USD | yes, with little room |
| Binance futures SOLUSDT | 5 USD | yes |
| OKX BTC-USDT-SWAP | 0.01 contract of 0.01 BTC, about 4.8 USD | yes |
| IBKR MBT | 0.1 BTC, about 4,830 USD | **no**, also above 100 USD gross |

Binance spot accepts `STOP_LOSS` and `STOP_LOSS_LIMIT`, and OCO is allowed on the pairs checked. Rules for a stop there:

- The minimum applies to the **stop's own** `price * quantity` [doc, E16]. A position of 5.20 USD with a limit 10 %
  lower gives 4.68 and is refused; it needs 5.56 USD at entry [calc]. For a market stop the 5-minute average price
  counts.
- A sell price below 0.8 times the average price fails the filter [doc], and at most 5 stop or take-profit orders may
  be open per symbol [run, doc]. So keep the limit of a stop within 20 % of the market. Whether the filter runs at
  placement, at the trigger or both is not stated: test on the testnet.
- The stop is sized from the **free balance after the fee**, rounded down to the lot. With a fee in the bought coin the
  filled quantity is more than the wallet holds [inference].

OKX has the same tool [doc, E12]: `order-algo` with `ordType=conditional`, `slTriggerPx`, and `slOrdPx=-1` for a market
exit, on spot too. It "will **not freeze**" the balance in advance, so an exit can be sent while the stop rests, but a
stop can also trigger after the coins are gone. Whether a resting stop locks coins at Binance was not found in its
documentation; test it on the testnet before relying on an exit beside a resting stop.

### 2.3 CVM and BCB rules in force

| Rule | Effect here | Evidence |
|---|---|---|
| Law 14.478/2022 | legal basis for virtual asset service providers | [page] |
| Res. BCB 519, 520, 521 (2025-11-10) | in force since 2026-02-02, parts of 521 since 2026-05-04 | [page, B1] |
| Res. 520, art. 23 | foreign providers move clients to an authorised entity within 270 days (2026-10-30) | [page, B1] |
| Res. 520, art. 91, new text by Res. 589 | see below; applies since 2026-11-06 | [page, B2] |
| Res. 277, art. 76-A | which crypto operations belong to the FX market | [page, B3] |
| Res. 561/2026 | since 2026-10-01 an eFX provider may not settle with virtual assets | [page, B4] |
| Res. 584 (2026-08-07) | from 2027-01-01, a hold of 24 hours on some transfers out; see below | [page, B9] |
| Res. 637 and 638 (2026-12-17) | process and capital changes from 2027-02-15; no effect on the package | [page] |

- **Art. 91** forbids institutions authorised by the BCB to "realizar ou viabilizar operações no mercado de ativos
  virtuais que tenham como contrapartes" providers "não [...] autorizadas a funcionar no país", except in the forms
  the resolution allows. Its sole paragraph extends the ban to FX operations, payment accounts and payment transactions
  "quando praticados para viabilizar as operações". The text in force also drops the earlier exception for providers "em
  processo de autorização". It binds the institution, not the investor. My reading: funding an offshore venue from a
  Brazilian bank or local provider may be refused at any time.
- **Art. 76-A, IV and paragraph 2**: at a Brazilian provider "compra, venda ou troca de ativos virtuais referenciados
  em moeda fiduciária" is an FX-market service, and payment in foreign currency is barred. Whether a client's BTC/USDT
  order in the order book falls there is **not settled**: § 1 defines "compra ou venda" as the provider itself being
  buyer or seller, and a stablecoin is not foreign currency by that text. A lawyer's question. BRL pairs avoid it:
  `BTCBRL` and `ETHBRL` trade at Binance with a minimum of 10 BRL and stops [run]; OKX lists both pairs too [run].
- **Res. BCB 584 of 2026-08-07, in force on 2027-01-01** [page, B9], was missing here. Local providers, also those still
  awaiting authorisation, may send coins to a foreign provider or a **self-custody wallet** only 24 hours after the
  funds arrived, when the day's total is above 10,000 USD **or their risk policy asks for it**. The BCB may lower the
  amount or lengthen the time for one institution, and a provider may release early with a written reason (§ 5). At the
  author's sizes only the risk-policy branch applies. So funding the MetaMask wallet **may be held** for a day, and no
  plan may depend on moving money quickly.
- **Art. 76-A** puts in the FX market: international payment or transfer in virtual assets; card settlement; transfer
  to or from a **self-custody wallet**; purchase, sale or swap of **fiat-referenced assets** (stablecoins). The local
  provider must identify the wallet's owner. Self-custody is not banned. A 100,000 USD cap per international transfer
  applies at a provider that is not an FX institution.
- **CVM.** In answers to the press (July 2026), a BCB licence does not authorise crypto derivatives; the derivatives
  rules apply in full to virtual-asset underlyings; stop orders against foreign offers continue [page, B5]. The
  official CVM text was not found. These measures address who **offers**. No rule that penalises a resident who trades
  abroad was found, and this was not verified with a lawyer.
- **CVM orders on record.** Bybit 2022 [page, A10]. Binance 2020: stop order over derivatives [snippet, number not
  verified]. June 2026: 24 platforms, none of the venues here [page, secondary, B8]. The CVM's general guide on
  crypto-assets is still Parecer de Orientação 40 of 2022 [page, B5]. The full CVM list was not searched.
- **Pending.** PL 4.932/2023 passed the Senate on 2026-12-15 and awaits sanction. It bars virtual asset providers from
  offering derivatives without CVM authorisation [page, B6]. It is not law on 2026-12-24.
- **IOF.** Solução de Consulta Cosit 218 of 2026-11-05: buying, selling or swapping stablecoins **abroad** "por si sós,
  não caracterizam operação de câmbio" and is not an IOF event; an FX contract used to fund it is [page, mirror copy,
  B7]. It answers for operations abroad only; the same trade at a Brazilian provider is not covered. No decree that
  sets IOF on stablecoins was found.

### 2.4 Tax facts that affect records

**DeCripto**, IN RFB 2.291/2025 [page, mirror copy, C1]. It revokes IN 1.888/2019 from 2026-07-01.

- A resident individual reports operations made through a **foreign** provider, a **decentralised platform**, or no
  provider. The duty arises when the monthly total, alone or combined, is **greater than 35,000 BRL** (art. 5, §3).
- Fields (art. 9): date, operation type, asset, quantity "até a décima casa decimal", value in BRL **without fees**,
  fees in BRL, and the foreign provider or platform. A composite DeFi transaction may be reported by its hash.
- Conversion (art. 11): other currency to USD, then to BRL at the **PTAX closing sell rate** of the operation date.
  The text gives no rule for a day without PTAX, and crypto trades at weekends. [run] The BCB service returned no row
  for 2026-12-19 and 20. On working days the closing row was stamped 13:02 to 13:13, so the BRL value of a trade made
  earlier that day is pending until then.
- **A BTC/USDT trade is a swap** between two crypto-assets (art. 6, II), not a purchase in dollars. The user states the
  fair value from a specialised quote source, a recent valuation or a reasonable estimate (art. 10, §§ 3 and 4). A
  purchase in BRL is stated at the BRL paid (§ 1). So USDT must be valued with its own price, never at 1 USD by default.
- Filing may need an ICP-Brasil digital certificate (art. 4).
- Deadline (art. 12): last business day of the next month, 23:59:59 Brasília. Supporting documents must be kept.
- Fines for individuals (art. 13): 100 BRL per month late; 1.5 % of an omitted or wrong value.
- Wallet addresses are given only on a tax summons (art. 17).

**Income tax.** Two rules, chosen by where the asset is held or traded. Source: Receita Federal Q&A 2026, questions
473 and 653 [page, mirror copy, C2]. It covers calendar 2025, so it still cites IN 1.888 and its old 30,000 BRL
threshold.

- **Abroad**: assets are abroad "quando forem custodiados ou negociados por instituições localizadas no exterior". Law
  14.754/2023 taxes them at 15 % in the annual return, with loss offset and no monthly exemption [page, C3].
- **Brazil**: gains are exempt when total monthly sales are at most 35,000 BRL. This is a **different test** from the
  DeCripto one, although the figure is the same. The Q&A counts all assets sold "no Brasil ou no exterior"; Binance's
  FAQ (Q25) counts only those sold "no Brasil". The Q&A is the authority. A swap counts as a sale. Above the limit the
  whole gain is taxed at progressive rates and is due **monthly**, on the last business day of the next month.
- **Goods**: declare each asset type with acquisition cost of 5,000 BRL or more, with its custodian or "custódia
  própria".
- Binance's FAQ applies the same split: local entity domestic, ADGM account abroad [page, A1].
- Not settled: the location of an asset in self-custody. The Q&A speaks only of institutions.
- Not settled: an asset **traded** in Brazil but **held** by a custodian abroad, which is Binance's case. The Q&A
  defines both sides with "custodiados **ou** negociados", so such an asset fits both definitions; Binance's FAQ calls
  it domestic. The package must record both facts and let the author set the regime; it must not derive it.
- For assets held or traded abroad the same Q&A gives both 15 % (question 473) and, in a boxed note on swaps,
  progressive rates (question 653). Ask the accountant.

**What the package should record**, for each fill, swap, transfer, funding payment, fee and reward:

| Field | Reason |
|---|---|
| UTC time and Brasília calendar date | the tax day and month are Brazilian |
| venue, legal entity and country, **custodian and its country**, or `self` | the facts behind the regime |
| `tax_regime`, set by the author per account, never derived | the sources disagree (above) |
| operation type mapped to art. 6 of the IN | form field |
| asset out, asset in, exact decimal quantities | the form takes 10 decimals; tokens can have 18: keep all |
| price, gross value, fee and fee asset kept apart | the value excludes fees |
| USD value and its source, stablecoins included | first conversion step; 1 USDT is not 1 USD |
| PTAX sell rate, its date, `rate_rule` | makes the weekend choice visible |
| BRL value and BRL fee | form fields |
| trade id, order id, transaction hash | evidence |
| own address and counterparty address, local only | needed only on summons |
| derivatives: realised P&L and funding, as separate rows | annual return |

A monthly report gives two totals: reportable operations, and disposals. It warns from 80 % of 35,000 BRL and states
that it is a record, not a tax calculation.

## 3. Findings B: terms of the data sources

### 3.1 Licence records for design 7.1

| Source | storage | redistribute | publish_charts | allow_ml | allow_index | commercial | Remark |
|---|---|---|---|---|---|---|---|
| B3 daily files | local | no | no | no | no | no | manual download only |
| Mercado Bitcoin API | none | no | no | no | no | no | terms not read |
| Upbit API | local | no | no | no | no | no | local class |
| BCB SGS and PTAX | allowed | yes | yes | yes | yes | yes | open; ODbL |
| Bitstamp API | none | no | no | no | no | no | terms not read; live quote only |
| Kraken API | none | no | no | no | no | no | no use, live quote included |
| NY Fed rates | allowed | yes | yes | yes | yes | yes | open; notice required |
| US Treasury yields | allowed | yes | yes | yes | yes | yes | open; CC0 |

`no` covers both "forbidden" and "not stated". Only B3 rules out an index in words. The ML column of B3, Upbit and
Kraken is "not stated". The Upbit record is my reading of "unauthorised use": an API offered for personal use is taken
as authorised for local use. The record type has no field for "no automation"; B3 needs one, `automated: bool`.

### 3.2 B3

- Page of the daily files [page, D1]: "é expressamente vedada a coleta automatizada, inclusive por meio de ferramentas
  de inteligência artificial, para quaisquer finalidades, comerciais ou não, próprias ou de terceiros."
- Site terms [page, D2], general clause: data "para uso exclusivamente pessoal"; "Não é permitida a reprodução,
  modificação, transmissão, comercialização, locação, publicação, distribuição ou quaisquer outras formas de utilização
  **para fins comerciais** [...] sem autorização prévia e por escrito da B3." The first version of this note left out
  "para fins comerciais", so this clause alone does not bar a non-commercial publication.
- Site terms, market data clause ("Cotações, índices"): "É vedada a distribuição, redistribuição, transferência,
  transmissão, retransmissão, [...] reformatação, publicação [...] exceto mediante prévio e expresso consentimento da
  B3." It has **no** commercial limit and is the one that bars published rows. It also excludes building any index.
- A few rows in a public repository are a publication. The terms contain no small-extract exception that I found.
- The second reader opened the two B3 pages once each, by script, to read these texts, and no data file.
- The only clean paths: the author downloads by hand and uses the `csv` drop; tests use invented rows; B3 grants
  permission in writing. My own automated access to B3 stopped once this text was read. Sister notes that describe
  automatic downloads of these files are superseded on this point.

### 3.3 Mercado Bitcoin and Upbit

- Mercado Bitcoin: its site answered 403 and 404 on the terms pages [run, D10]. Nothing can be quoted, so every
  permission is `no`.
- Upbit Open API agreement, version effective 2026-12-10, art. 5 [page, D3]: "Open API 서비스, Open API Docs상에서 제공되는 모든
  데이터 및 내용에 대한 저작권은 두나무에 있으므로 사용자가 이를 무단으로 사용, 복제, 배포, 변경하거나 영리목적으로 이용하는 것은 금지됩니다." In English: Dunamu owns the
  copyright in all data; unauthorised use, copying, distribution, alteration or use for profit is prohibited.

### 3.4 BCB

The open-data portal shows "Licença: Open Data Commons Open Database License (ODbL)" on the PTAX dataset and on SGS
series 1 and 11 [page, D4]. Attribution is required, and a public database derived from it stays under ODbL. Other SGS
series need their own check: the licence is shown per dataset.

### 3.5 NY Fed and US Treasury

- NY Fed terms [page, D5] grant a licence "to use, copy, and distribute Content for your personal or business
  purposes", to "Access the Content, manually or through an automated process" and to "Modify and create derivative
  works". Required for reference rates: "The [NAME OF DATA or CONTENT]* is subject to the Terms of Use posted at
  newyorkfed.org. The New York Fed is not responsible for publication of the [DATA NAME] by [NAME OF PUBLISHER], does
  not [sanction] or [endorse] any particular republication, and has no liability for your use." Changed content must
  be labelled as changed.
- Treasury: the site policies carry no licence text [page]. The data.gov record of "Daily Treasury Yield Curve Rates"
  gives the licence http://creativecommons.org/publicdomain/zero/1.0/ (CC0) [page, D6]. Fiscal Data says "offered
  free, without restriction, and available to copy, adapt, redistribute, or otherwise use for non-commercial or
  commercial purposes" [page, D7], but that sentence covers Fiscal Data, not the yield-curve feed.

### 3.6 Bitstamp, Kraken and the independent price of design 12.2

- Bitstamp's API page says "Bitstamp allows the incorporation and redistribution of our exchange data for commercial
  purposes" and in the same passage sends commercial users to a Data License Agreement [page, D8]. The legal terms sit
  behind a challenge and were not read. A live quote is the only use proposed.
- Kraken global terms [page, D9]: content may be used "only for your own benefit"; users may not "use any web
  scraping, web harvesting, or data extraction methods to extract any data from Our Content" nor "create, use,
  operate, or employ any bots, robots, parsers, spiders, scripts, programs, routines, or any other forms of automation
  to engage in any activity on Our Content". "Our Content" includes the services and platforms. No exception for the
  public API was found, although Kraken documents that API. Read literally, one scripted quote is already excluded. On
  the other side, the same terms mention orders sent "through Application Programming Interface (API) access", so they
  accept that programs use the platform. The same list also bars "any third-party applications that interact with Our
  Content without our prior written consent". The text does not settle public market data.
- Design 7.2 says that a source whose terms forbid even a live quote is dropped and swaps are denied until another is
  registered.

**Proposal.** Compare in USDC, the currency of the swap, and check the dollar separately:

1. Asset price: median of `ETHUSDC` (or the pair needed) at Binance, OKX and Bybit. At least two fresh, within 50 bps.
2. Dollar check: Bitstamp `usdcusd`, plus a second source still to be chosen. One source is not enough for the
   design's rule.

[run] At one moment: Binance 1567.02, OKX 1567.13, Bybit 1566.92, so the range is 1.3 bps. Bitstamp gave 1567.06 for
ETH/USD and 0.99978 for USDC/USD.

**On-chain dollar feeds**, read with free read-only calls [run]:

| Chainlink USDC/USD | Value | Age | Update rule published for the feed |
|---|---|---|---|
| Base | 0.99980 | **79,314 s** (22 hours) | every 86,400 s, or a move of 0.3 % |
| Polygon | 0.99985 | 16 s | every 27 s, or a move of 0.005 % |

The Base feed can never pass a freshness rule of 10 s (design 12.3), and a move below 0.3 % does not appear in it. The
Polygon feed is a usable candidate for swaps on **both** chains, but only with its own `max_age`, for example 60 s.

**Chainlink's terms**, read later the same day: Terms of Service 6.0, effective 2026-08-18, https://chain.link/terms [page].
They ban the use of "any robot, spider, crawler, scraper, or other automated means or interface not provided by us, to access
the Website or Services or to extract data", and license access "in accordance with their intended uses and using their
designated public interfaces". The documentation shows the read of a feed from outside the chain with Web3 packages, Python
included (https://docs.chain.link/data-feeds/using-data-feeds, "Offchain reads using Web3 packages") [doc]. Brazil is not named;
the terms exclude sanctioned places and places where the use is illegal. My reading: one live read through the published
contract, not stored, is an intended use. That is an interpretation, not a permission in plain words.

## 4. Findings C: alerts and unattended operation

### 4.1 Channels

| Channel | Limits that matter | Secret | Risk |
|---|---|---|---|
| Telegram Bot API 10.5 | 4,096 characters; 1 message/s per chat; 429 `retry_after` | token in URL | leaks in errors |
| ntfy.sh, free | 4,096 bytes; 60 requests, then 1 per 5 s; 250 messages/day | topic name | public if guessed |
| Gmail SMTP | 500 messages/day; ports 465 or 587 | 16-digit app password | full mailbox credential |

- **Telegram** [doc, E1, E2]. The author opens the bot and sends `/start`; the chat id is then read from `getUpdates`,
  which keeps updates for at most 24 h. BotFather replaces a leaked token. The bot should only send: no command from
  chat may trade.
- [run] With a fake token against a local server, `requests` put the full token in the text of the 429 error and of
  the connection error, and in the debug log. Redaction must happen before any exception is logged.
- **ntfy** [doc, E3]. The topic "is essentially a password". Messages are cached for 12 h and pass through Google or
  Apple push. Terms are best effort. Self-hosting allows `auth-default-access: "deny-all"` with users and tokens, but
  a server on the same PC fails together with the PC. Reserving a topic on ntfy.sh needs a paid plan. Use a long
  random topic and generic text.
- **Gmail** [doc, E4]. App passwords need 2-Step Verification, "aren't recommended" by Google and are revoked when the
  password changes. Use a separate mailbox that holds nothing else.

**An alert may contain**: severity, a fixed event code, venue name, instrument, state (ACTIVE, REDUCING, HALTED), loss
as a percentage of the limit, a UTC time, and a short random incident code to look up in the local journal.

**It must never contain**: API key, secret, passphrase, signature or signed query; bot token, chat id, ntfy topic,
ping URL, SMTP password; account id, wallet address, full order or transaction id; balances; CPF, name or e-mail; host
name, user name or file path; raw exception text. Build alerts from an allowlist of fields. A pattern filter comes
second, not first.

### 4.2 Dead-man heartbeat

| Service | Free plan | Note |
|---|---|---|
| **Healthchecks.io** | 20 checks, 100 log entries each | period plus grace; Telegram, ntfy, e-mail; no warranty |
| Better Stack | 10 monitors and heartbeats | "personal projects" |
| UptimeRobot | 50 monitors, 5 min | heartbeat exists; plan not confirmed |
| Dead Man's Snitch | 1 snitch | enough for one runner |

Sources: E5 to E8 [page]. Choose Healthchecks.io: open protocol, `/start` and `/fail` endpoints, and at most 5 pings a
minute per check.

- **Planned shutdowns alarm too.** A personal PC is switched off on purpose from time to time. Alarms for
  known causes teach the author to ignore them. `trade stop` must therefore write a planned stop and say which
  positions stay open on venue stops.
- Ping every 5 minutes; period 5 minutes, grace 10. A silent PC raises an alarm 15 minutes after the last ping.
- Ping **only after a healthy pass**: data fresh, reconciliation clean, clock within limits, stops confirmed at the
  venue. A timer that pings by itself proves nothing.
- HALTED still pings, but its own alert repeats daily. Otherwise an intended halt looks like a dead PC.
- Send no body: up to 100 kB of it is stored. The ping URL is a secret.
- The monitor sends its own Telegram and e-mail messages, so the alarm does not depend on this PC.

### 4.3 Windows 11 on this PC

**Task Scheduler** [doc, E9]

| Setting | Value | Why |
|---|---|---|
| Logon type | `Password` (run whether logged on or not) | S4U has "no access to the network or encrypted files" |
| Triggers | at startup, plus every 5 minutes | the repetition acts as supervisor |
| `MultipleInstances` | `IgnoreNew` | one runner; also hold a lock file |
| `ExecutionTimeLimit` | 0 (none) | the default stops a task after 3 days |
| `StartWhenAvailable` | on | a missed start runs later, about 10 minutes by default |
| `RestartCount`, `RestartInterval` | 3, 1 minute | extra only; behaviour on a nonzero exit code not tested |
| `WakeToRun` | on for the recorder | useful only if the PC sleeps |

**Sleep.** `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` stops idle sleep but not a sleep asked for by
the user [doc, E10]. [run] Idle sleep on mains power is already off here.

**Availability.** [run] The system log was read in two ways, with the same result: the machine is regularly switched off,
sometimes for days, by its user and not by Windows. The counts went to the author and are not in this public note.

So the main threat is not Windows but a PC that its user switches off. No scheduler setting helps while the power is
off. For live trading, positions then rest on venue stops only, and signals of those days are missed. For the hourly
recorder (design 7.3) the slots are lost, and an option chain cannot be fetched later.

**Restarts.** [run] The log also shows restart requests by Windows Update inside the configured active hours. It does not
tell whether they were forced or accepted by the user. [doc, E11] Active hours span at most 18 hours, and a restart can be forced after a
deadline. So: never rely on active hours; start in the HALTED restart sequence of design 11.3; report the restart cause
from event ids 1074, 6008 and 41 as a code only.

**Clock.** [run] The Windows time service was active. Offsets from venue time endpoints, best of
12 round trips:

| Binance spot | Binance futures | OKX | Bybit | Deribit |
|---|---|---|---|---|
| +7 ms | +4 ms | +12 ms | +13 ms | +15 ms |

The slowest round trip took 1.8 s, so latency uses up more of the window than clock error does.

| Venue | Time rule [doc, E12] |
|---|---|
| Binance | `timestamp < serverTime + 1000` and `serverTime - timestamp <= recvWindow` (5000 default, 60000 maximum) |
| Bybit | `server_time - recv_window <= timestamp < server_time + 1000`; the guide's example uses 5000 |
| OKX | difference above 30 s gives error 50102; `expTime` sets a request deadline |
| Deribit | a signature timestamp is valid for 60 s |
| Hyperliquid | nonce between two days back and one day ahead; the 100 highest are kept |

Gate: warn above 250 ms, deny new orders above 500 ms or when no measurement is newer than 15 minutes. The upper bound
at Binance and Bybit is 1000 ms, so 500 leaves half. The package never sets the clock.

**Secrets.**

- DPAPI data is tied to the user on this computer; with the machine flag any user of the PC can decrypt it [doc, E13].
- `keyring` 25.7.0 (MIT) uses the Windows Credential Locker. Its notes warn that any script run by the same Python
  executable can read the entry without a prompt [doc, E14]. So it protects the disk and backups, not against code in
  the same account.
- Credentials belong to a logon session, and "Network logon sessions do not have an associated credential set" [doc,
  E15]. Not tested: reading them from a task with `Password` logon.
- Choice: environment variables stay the interface of the package; an optional `keyring` lookup fills missing ones.
  Never in the task's arguments, in TOML or in the journal. Keep one key per venue, without withdrawal rights.

## 5. What this changes in the design

| Section | Change |
|---|---|
| 2 | Non-goals: no tax calculation, no legal assessment. Add "records that let the author report" as a goal |
| 6.2, 11.1 | `AccountConfig` gains `legal_entity`, `entity_country`, `products_allowed`, `read_at` |
| 6.2, 11.1 | also `custodian`, `custodian_country` and `tax_regime`; the last is typed by the author, never derived |
| 7.3, 10, 16 (Q3) | **New question before live and recorder**: a machine that stays on |
| 10 | `trade stop` records a planned stop and lists the positions left on venue stops |
| 6.3 | New table `tax_events` with the fields of 2.4, and `ptax` (date, buy, sell, retrieved_at) |
| 7.1 | `Licence` gains `automated: bool`, false for B3; a network fetch needs it true |
| 7.1, 7.2 | Add the eight licence records of 3.1. Add providers `bcb_sgs` and `bcb_ptax`. No B3 network provider |
| 7.2, 12.2 | Remove Kraken. Independent price in USDC from Binance, OKX and Bybit, plus two dollar checks (3.6) |
| 12.2, 12.3 | `max_age` per price source; the 10 s rule fits exchange quotes, not on-chain feeds |
| 10 | Replace "Live is attended in v1" by a supervised loop: venue stops, heartbeat, clock gate, start HALTED |
| 10 | A breach cancels **entry** orders only. Today the text cancels all own orders, which would remove the stops |
| 10 | Live universe removes the 22 tokens delisted for Brazil, as a dated list, and whatever the account cannot trade |
| 11.1 | `OrderRequest.type` gains a stop type with `stop_price`; `Capabilities` gains `resting_stop` and `products` |
| 11.1 | `cancel_all` gains the scope `entries`, or stops carry a role that the call respects |
| 11.3 | New denials: `product_not_allowed`, `clock_offset`, `position_below_stop_minimum`, `stop_not_confirmed` |
| 11.3 | Venue dead-man timer: off where it cancels stops. OKX can limit it to one order `tag` (`cancel-all-after`) |
| 11.3 | So at OKX tag entries only. Whether the timer touches untriggered stops is not documented: test in demo |
| 11.3 | `position_below_stop_minimum` compares the stop's own price times quantity with the minimum (2.2) |
| 3 | "Secrets come only from environment variables" becomes "environment first, optional `keyring`" |
| 11.4 | "Products in 0.2" becomes: live spot on Binance and OKX; linear perpetuals in simulation and paper |
| 11.4 | Optional: BRL pairs (`BTCBRL`, `ETHBRL`) as an alternative while the FX question of 2.3 is open |
| 12, 13 | Funding a wallet may be held for 24 hours from 2027-01-01 (Res. BCB 584); `counterparty` shows this delay |
| 11.4 | Bybit (0.2.1) spot only. Hyperliquid and Deribit need an explicit opt-in that records the author's decision |
| 11.4 | IBKR stays experimental and paper: MBT does not fit 100 USD gross; smaller contracts not checked |
| 13 | Config `[alerts]`, `[heartbeat]`, `[clock]`, `[accounts.<name>]`; `keyring` as an optional extra |
| 13 | CLI `alerts test`, `records export --month YYYY-MM`, `trade status`; documentation of the scheduled task |
| 14 | Add the tests of section 6 |
| 15.1 | Open class gains BCB (ODbL) and NY Fed. `NOTICE` gains ODbL attribution and the NY Fed sentence |
| 15.3 | B3 future study: synthetic rows published, real rows by hand and local. BRL premium: no Mercado Bitcoin |
| 16 | Q12, Q14 and Q17 get the answers above |
| 17 | M4 gains alerts, heartbeat, stops and the clock gate; M5a proves spot first |

**The strategy for live 0.2 must be long or flat on spot.** Carry and long/short remain research results until an
account is allowed to trade perpetuals.

## 6. Tests with known answers

| Test | Input | Expected |
|---|---|---|
| reporting threshold | month total 35,000.00 / 35,000.01 BRL | not reportable / reportable |
| two totals kept apart | one purchase abroad of 40,000 BRL, no sale | operations 40,000; disposals 0 |
| Brazilian day | 2026-12-01T02:00:00Z | 2026-11-30, month 2026-11 |
| PTAX side | 24.00 USD on 2026-12-21, PTAX buy 5.6753, sell 5.6759 | 136.22 BRL (buy side: 136.21) |
| PTAX gap | operation on 2026-12-19 | no silent value: `rate_rule` and rate date filled, row flagged |
| PTAX pending | trade before the day's closing row | BRL empty and `pending`, filled later, never yesterday's rate |
| deadline | operations of 2026-07 / 2026-09 | 2026-08-31 / 2026-10-30, 23:59:59 Brasília |
| decimals | quantity 0.123456789012345678 | stored exactly; the form column has 10 decimals and a rounding note |
| product gate | Brazil account, `perp`, live / paper | DENIED `product_not_allowed` / allowed |
| minimum size | Binance futures BTCUSDT, 25 USD order | DENIED: minimum is 50 USD |
| stop minimum | fill of 4.99 USD on Binance spot | alert `position_below_stop_minimum`, no new entry |
| stop minimum, limit | position of 5.20 USD, stop limit 10 % lower | 4.68: same alert; at 5.56 USD the stop passes |
| stop floor | sell stop limit 21 % below the average price | DENIED locally: below 0.8 times the average |
| stop size | 0.00051 BTC bought, 0.1 % fee in BTC, lot 0.00001 | stop for 0.00050 BTC |
| feed age | on-chain USDC/USD 79,314 s old, `max_age` 60 s | not counted as a fresh source |
| stablecoin value | 100 USDT at 0.97 USD | 97 USD in the record, not 100 |
| breach | 10 USD daily loss, two entries and one stop open | entries cancelled, stop stays, HALTED, one alert each |
| licence | network fetch for B3; commit of a B3 row; `export` of Upbit rows | all refused |
| BCB notice | chart from PTAX | source line with ODbL |
| Binance window, server 1,000,000, recv 5000 | 1,000,999 / 1,001,000 | accept / reject |
| same, old side | 995,000 / 994,999 | accept / reject |
| clock gate | offset 499 ms / 501 ms / no fresh measurement | allow / deny / deny |
| token leak | 429 and connection error with a planted token | token absent from log, journal and alert |
| alert allowlist | event with an unknown field | field dropped, event sent |
| Telegram length | 4,096 / 4,097 characters | one message / two |
| ntfy length | 2,048 letters "á" / one more "a" | 4,096 bytes accepted / 4,097 bytes shortened |
| 429 | `retry_after = 7` | next attempt not before 7 s; other channels not delayed |
| dead man | last ping at t; period 5 min, grace 10 min | no alarm at t+14 min; alarm at t+15 min |
| false health | loop alive, data stale | no ping |
| restart | reboot with an open position and a stop | HALTED, reconcile, stop confirmed, then previous state |

The date, conversion, byte-length and time-window rows were computed here [run]. PTAX values: BCB, ODbL. The rest
follow from the rules quoted above.

## 7. Sources

Venues

- A1 Binance FAQ (pt-BR): https://www.binance.info/pt-BR/support/faq/detail/d79576b30c8240118a043129e0c21398
- A2 Secondary, Binance: https://www.coinperps.com/learn/binance-futures-restricted-countries
- A3 OKX Risk and Compliance Disclosure: https://www.okx.com/en-br/help/risk-compliance-disclosure
- A4 OKX terms: https://www.okx.com/en-br/help/terms-of-service
- A5 Secondary, OKX: https://www.coinperps.com/learn/okx-restricted-countries
- A6 OKX spot margin: https://www.okx.com/en-br/help/okx-brasil-anuncia-fim-do-margin-trading-a-vista
- A7 Bybit restricted countries: https://www.bybit.com/en/help-center/article/Service-Restricted-Countries
- A8 Bybit Brazil notice:
  https://announcements.bybit.com/en/article/important-update-for-bybit-users-in-brazil--art1501e51cfacf/
- A9 Press on Bybit: https://techcripto.com/noticias/bybit-brasileiros-novas-regras-2026/05/2026/ and
  https://livecoins.com.br/bybit-vai-migrar-usuarios-brasileiros-para-entidade-local-e-restringir-produtos-com-novas-regras-no-brasil/
- A10 CVM on Bybit, 2022:
  https://www.gov.br/cvm/pt-br/assuntos/noticias/2022/cvm-alerta-para-atuacao-irregular-de-bybit-fintech-limited-como-corretora-de-valores-mobiliarios
- A11 Hyperliquid terms: https://app.hyperliquid.xyz/terms
- A12 Deribit restricted: https://support.deribit.com/hc/en-us/articles/25944487427741-Restricted-Jurisdictions
- A13 Deribit investor classes: https://support.deribit.com/hc/en-us/articles/26327903944221
- A14 IBKR and B3:
  https://www.interactivebrokers.com/support/faq/content/trade-stocks-b3-brasil-bolsa-1187290199
- A15 IBKR US crypto futures:
  https://www.interactivebrokers.com/support/faq/content/am-eligible-trade-perpetual-style-1291722680
- A19 IBKR spot crypto by residence: https://www.interactivebrokers.com/support/faq/content/182858938
- A16 KyberSwap FAQ: https://docs.kyberswap.com/getting-started/quickstart/faq
- A17 KyberSwap terms:
  https://kyberswap.com/files/KyberSwap%20-%20Terms%20of%20Use%20-%2001%20September%202026.pdf
- A18 Kraken Brazil: https://support.kraken.com/br/articles/changes-to-margin-futures-xstocks-brazil

Law and tax

- Law 14.478: https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2022/lei/L14478.htm
- B1 to B4 BCB texts:
  `https://www.bcb.gov.br/api/conteudo/app/normativos/exibenormativo?p1=Resolu%C3%A7%C3%A3o%20BCB&p2=N`, with
  N = 519, 520, 521 (B1), 589 (B2), 277 (B3), 561 (B4), 584 (B9)
- B5 CVM answers, press:
  https://cointelegraph.com.br/news/cvm-says-central-bank-license-does-not-authorize-exchanges-to-offer-tokenized-shares and
  https://www.spacemoney.com.br/investimentos/criptomoedas/cvm-limita-exchanges-licenca-bc-acoes-tokenizadas/
- B6 PL 4.932/2023:
  https://atlaspublico.com.br/senado/noticias/senado-aprova-regras-para-separar-patrimonio-de-usuarios-e-112081 and
  https://techcripto.com/noticias/segregacao-patrimonial-cripto/12/2026/
- B7 SC Cosit 218: https://rotadajurisprudencia.com.br/wp-content/uploads/2026/11/SC-Cosit-ny-218-2026.pdf
- B8 June 2026 batch, retold by OKX:
  https://www.okx.com/pt-br/learn/como-verificar-corretora-cripto-regulamentada-brasil
- C1 IN 2.291: https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2291-2025.htm
- C2 Q&A 2026: https://rotadajurisprudencia.com.br/wp-content/uploads/2026/04/PR-IRPF-2026-v1.0-2026.04.18.pdf
- C3 Law 14.754: https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14754.htm

Data terms

- D1 B3 daily files:
  https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/boletins-diarios/pesquisa-por-pregao/pesquisa-por-pregao/
- D2 B3 terms: https://www.b3.com.br/pt_br/termos-de-uso-e-protecao-de-dados/termos-de-uso/
- D3 Upbit: https://upbit.com/open_api_agreement
- D4 BCB: https://dadosabertos.bcb.gov.br/dataset/dolar-americano-usd-todos-os-boletins-diarios ,
  https://dadosabertos.bcb.gov.br/dataset/1-taxa-de-cambio---livre---dolar-americano-venda---diario ,
  https://dadosabertos.bcb.gov.br/dataset/11-taxa-de-juros---selic
- D5 NY Fed: https://www.newyorkfed.org/privacy/termsofuse
- D6 data.gov: https://catalog.data.gov/dataset/interest-rate-statistics-daily-treasury-yield-curve-rates
- D7 Fiscal Data: https://fiscaldata.treasury.gov/api-documentation/
- D8 Bitstamp: https://www.bitstamp.net/api/
- D10 Mercado Bitcoin, not readable: https://www.mercadobitcoin.com.br/termos-de-uso , https://mb.com.br/en/termo
- D9 Kraken: https://www.kraken.com/legal/global-terms ; Brazil: https://www.kraken.com/legal/br-terms

Operations

- E1 https://core.telegram.org/bots/api ; E2 https://core.telegram.org/bots/faq
- E3 https://docs.ntfy.sh/publish/ , https://docs.ntfy.sh/config/ , https://docs.ntfy.sh/terms/
- E4 https://support.google.com/accounts/answer/185833 , https://support.google.com/mail/answer/22839
- E5 https://healthchecks.io/pricing/ , https://healthchecks.io/docs/http_api/
- E6 https://betterstack.com/pricing ; E7 https://uptimerobot.com/pricing/ ; E8 https://deadmanssnitch.com/plans
- E9 https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset ,
  https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-logontype-principaltype-element ,
  https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-startwhenavailable
- E10 https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate
- E11 https://learn.microsoft.com/en-us/windows/deployment/update/waas-restart
- E12 https://raw.githubusercontent.com/binance/binance-spot-api-docs/master/rest-api.md ,
  https://bybit-exchange.github.io/docs/v5/guide , https://www.okx.com/docs-v5/en/ ,
  https://docs.deribit.com/articles/authentication ,
  https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/nonces-and-api-wallets
- E13 https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata
- E14 https://pypi.org/project/keyring/
- E15 https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew
- E16 https://raw.githubusercontent.com/binance/binance-spot-api-docs/master/filters.md
- E17 Chainlink feeds: https://reference-data-directory.vercel.app/feeds-ethereum-mainnet-base-1.json ,
  https://reference-data-directory.vercel.app/feeds-matic-mainnet.json

## 8. Open points

For the author

1. Accept spot only for live 0.2, or open the separate Binance international account? That is a personal and legal
   decision.
2. B3: drop real rows, load them by hand and keep them local, or ask B3 in writing?
3. Hyperliquid and Deribit: keep 0.2.2 and 0.2.3 for live use, or limit them to data and paper?
4. Kraken: accept the literal reading and drop it, or accept the risk, as was done for KyberSwap?
5. Ask an accountant: the PTAX rate for weekends, the location of assets in self-custody, and the regime of assets
   traded in Brazil but held by a custodian abroad (Binance).

**New, needed before live and before the recorder: which machine runs them?** Keep this PC on day and night, use another
always-on machine, or accept holes in the recorder and positions that rest on venue stops for days.

Not verified

6. Which OKX entity a new Brazilian account gets, and whether it can trade swaps, live or demo.
7. Whether Binance API keys of a Brazil account differ, and whether demo futures accept it.
8. IBKR: a positive statement on US crypto futures for Brazil; only absence from the barred list was seen.
9. Whether Bybit's closure of "bots" covers API trading.
10. Terms of Mercado Bitcoin and Bitstamp.
11. A second USDC/USD source with acceptable terms. Candidate: the Chainlink feed on Polygon (3.6); terms not read.
12. Official texts of the CVM answers and the current CVM stop orders against each venue; the DeCripto manual, behind
    a login.
13. The threshold for the BCB declaration of assets abroad (CBE); not checked.
14. On this PC: `keyring` from a `Password` task, `RestartCount` after a crash, recovery time after a restart.
15. Sanction of PL 4.932/2023; check again before 0.2.
16. Whether a resting spot stop locks the coins at Binance, and whether the OKX timer cancels untriggered stops.

## 9. Verification (2026-12-24)

A second reader repeated the measurements with own scripts, reopened the primary pages, tried to refute the note and
corrected the text above. Public, read-only requests only; no account, key or order.

**Changed**

| Topic | Before | Now | Basis |
|---|---|---|---|
| This PC | "feasible", one unplanned restart a week | regularly switched off by its user | [run] |
| Windows Update | 3 restarts, implied forced | requests inside active hours; forced or accepted not known | [run] |
| Binance custody | not recorded | custodian in Abu Dhabi, yet called domestic: regime set by the author | [page] |
| `custody` field | one field "chooses the regime" | custodian, its country and `tax_regime` kept apart | [inference] |
| Stop minimum, Binance | value of the position | the stop's own price times quantity | [doc], [run] |
| Stop limits, Binance | not stated | floor 0.8 times average price; 5 stop orders per symbol | [run], [doc] |
| OKX stops | "not checked" | exist on spot, do not freeze the balance; timer can be limited by `tag` | [doc] |
| Res. BCB 584 | missing | 24-hour hold to self-custody or abroad from 2027-01-01, with conditions | [page] |
| Art. 91 | main sentence only | also FX and payments; "em processo de autorização" removed | [page] |
| Art. 76-A | stablecoins noted | stablecoin orders of a client: not settled; BRL pairs avoid it | [inference] |
| Bybit | "closed open positions" | announced only, scope unclear; derivatives named only by the press | [page] |
| Hyperliquid | terms, scope not stated | they govern the web interface | [page] |
| B3 quote | cut before "para fins comerciais" | restored; the ban rests on the market data clause | [page] |
| Kraken | scripts clause | also bars third-party applications without consent | [page] |
| DeCripto | USDT not discussed | a USDT trade is a swap; USDT valued at its own price | [page] |
| 35,000 BRL limit | one reading | Receita counts sales anywhere, Binance only in Brazil | [page] |
| Second dollar source | none checked | Base feed too old, Polygon feed usable; terms not read | [run] |

**Held**

| Claim | How it was checked |
|---|---|
| Binance offers no derivatives to residents; 22 tokens; separate ADGM account; agent permissions | [page] |
| OKX "may restrict"; two entities for new users; margin end 2026-10-30 | [page] |
| Brazil absent from the lists of Bybit, Hyperliquid, Deribit, IBKR (US crypto futures) and KyberSwap | [page] |
| Minimum sizes at Binance spot and futures, OKX swap; MBT above the limits | [run], [calc] |
| Three USDC prices within 50 bps (now 2 bps); Bitstamp USDC/USD 0.99977 | [run] |
| Res. 520 art. 23, deadline 2026-10-30; Res. 277 art. 76-A; SC Cosit 218 of 2026-11-05 | [page], [calc] |
| DeCripto arts. 5, 9, 11, 12, 13, 17; 15 % abroad; 35,000 BRL exemption | [page] |
| B3 bans automated collection for any purpose | [page] |
| ODbL on PTAX and SGS 1 and 11; NY Fed licence and notice; CC0 on Treasury yields | [page] |
| PTAX: no rows on 19 and 20 December; 136.22 and 136.21 BRL | [run] |
| Clock: offsets 8 to 17 ms at five venues; slowest round trip 0.8 s this time | [run] |
| Fake token appears in the 429 text, the connection error and the debug log | [run] |
| Time windows, month ends, Brazilian day, 4,096 and 4,097 bytes | [run] |
| Limits of Telegram, ntfy, Gmail, Healthchecks.io and Better Stack; S4U without network; 3-day default | [doc] |
| PL 4.932/2023 passed the Senate and awaits sanction; CVM answers of July 2026 | [page], press only |

**Not checked**

| Item | Why |
|---|---|
| Upbit agreement | the page returned no text without JavaScript |
| Terms of Mercado Bitcoin, Bitstamp and Chainlink; Binance global terms | not reached or not read |
| OKX El Salvador local terms; behaviour of any real or demo account | need an account |
| Clock service offset from its source, stated as 2 ms before | the status command does not show it |
| Whether local venue entities already hold a final BCB authorisation | not searched |
| Whether a resting stop locks coins at Binance; effect of the OKX timer on untriggered stops | not documented |
| Binance futures countdown timer and its effect on stops | documentation page returned no text |
| UptimeRobot and Dead Man's Snitch plans; `keyring` from a `Password` task | not repeated |
| CBE threshold; full CVM list; Res. 637 and 638 | not searched |
