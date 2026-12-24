# Self-custody execution: MetaMask and KyberSwap

Date: 2026-12-24. Author's request: execute from his own wallet (MetaMask) using KyberSwap.
Tags: **[live]** called or simulated by us today; **[code]** read in verified contract source; **[doc]** official page
opened; **[3rd]** third-party page opened; **[inference]** our reasoning. "Could not verify" is stated where true.
Nothing was signed or sent. No key was created. Builds used a public example address and excluded RFQ sources.
**[ver]** = checked again, corrected or added by a second reviewer on the same day; section 13 says how.

## 1. Verdict

1. **Feasible, and a good fit as a fourth broker (`KyberBroker`)**, with one hard limit: an ordinary MetaMask account
   needs **one human click per transaction**. No page or library can remove it. So v1 is *semi-automatic*: the SDK
   decides, quotes, checks and journals; the author confirms in MetaMask.
2. **Sign through a small page served on 127.0.0.1, on a new random port each session** (section 5.4), that talks to the
   MetaMask extension (EIP-6963 / EIP-1193). The key
   never reaches Python, no third-party script is needed, and hardware wallets attached to MetaMask work unchanged.
3. **Unattended trading needs a different account or a delegated budget**, never the main key: a capped hot wallet, the
   MetaMask Agent Wallet, or ERC-7715 permissions (section 4). All are later work.
4. **Treat the KyberSwap API as untrusted input.** Decode the calldata, compare it with the intent, simulate it, and check
   the minimum output against an *independent* price. The API accepts a slippage of 30% without complaint [live].
5. **Approve the exact amount only.** The router that the API returns today is owned by an ordinary account rather than a multisig contract, and its
   source would let that owner reach standing allowances (section 2.4). The executor behind it forwards to
   a second contract whose address sits in storage [ver]; another ordinary account can probably replace it [inference]. Only exact approvals and `minReturnAmount` limit the damage.
6. Costs measured today for ETH/USDC were at most about 11 bps up to $100k on Ethereum, Arbitrum and Base. Above that they
   depend strongly on the chain: a $5M sell costs about 21 bps on Ethereum and **939 bps** on Arbitrum [live]. On Polygon,
   ETH/USDC cost at most about 12 bps up to $100k but **829 to 1428 bps at $1M** [ver].

## 2. Findings: KyberSwap

### 2.1 Aggregator API
- Current version is V1 (OpenAPI 2.13.0): `GET /{chain}/api/v1/routes`, then `POST /{chain}/api/v1/route/build` [doc K1].
- Two hosts [doc K1, K2]:
  - `https://aggregator-api.kyberswap.com`: public, header `x-client-id`, no key. All our calls used it [live]. The spec
    calls it the *previous* base URL: it "remains available", is rate limited, and "Migrate integrations to the API gateway"
    [ver, doc K1]. So a new client should plan for the keyed host: make host and header configurable.
  - `https://api.kyberswap.com/swap/`: gateway for "new integrations and higher rate limits", header `X-Api-Key`, key
    requested by email. Not tested.
- `GET /{chain}/api/v1/swap` (one call) is whitelisted beta. Calling it without swapping "will lead to your client being
  banned" [doc K1]. Do not use it. `/route/encode` is legacy.
- **Rate limit, conflicting**: docs say 3 requests per second [doc K2]; the response header says
  `x-ratelimit-limit: 20, 10` (which we read as 20 per 10 s), and it was the same with no client id [live]. Use 1 per second.
- Routes should not be cached for more than 5 to 10 seconds [doc K1]; the MCP page says they expire after about 30 s [doc K8].
- **No swap fee** on direct API use [doc K3]. But **positive slippage goes to KyberSwap**: a surplus over the estimated
  output "will initially accrue to KyberSwap", and unconsumed input dust too [doc K1]. The fee page says this applies to
  "certain trades". For the cost model: the fill is at best the quote, never better.
- Price impact is **not a field**. It must be derived, and not from Kyber's own USD values: for a $1,000 WBTC sale they
  implied -35 bps while the price against Coinbase was -9 bps [live].
- Chains: the spec names 20 path slugs, the overview says 18 chains, and the contracts page lists 22
  (it adds Rise, Elysium and Ink, omits Mantle) [doc K1, K4, K9; ver]. Pin our own list behind a chain-provider interface.
- **Which chains first is not settled in this text** [ver]. The first study covered `ethereum`, `arbitrum`, `base`. The coordinating
  session records a wish to start with **Base and Polygon**; the author should confirm. Polygon facts were added below.

### 2.2 Limit Order API (`https://limit-order.kyberswap.com`)
Read endpoints were called [live]; signing endpoints were **not** called, their shapes come from the spec [doc K5].
- Create: `POST /write/api/v1/orders/sign-message` (returns EIP-712 data) -> sign -> `POST /write/api/v1/orders` with `salt`
  and `signature` -> order `id`. No gas. EOA, ERC-1271 and ERC-6492 signatures are accepted.
- The maker must approve the limit-order contract. The allowance must cover **all** open orders of that token [doc K6].
  Contract in use on chains 1 and 42161: `0xcab2FA2eeab7065B45CBcF6E3936dDE2506b4f6C` (DSLOProtocol) [live, doc K5b].
- Query: `GET /read-ks/api/v1/orders?chainId&maker&status`, with `filledMakingAmount`, `filledTakingAmount` and
  `transactions[]` (hash and amounts per fill). Statuses include `open`, `partially_filled`, `cancelling`, `filled`,
  `cancelled`, `expired`.
- Cancel: *gasless* (`cancel-sign` -> sign -> `cancel`) stops the operator co-signing; it can take **up to 5 minutes** if a
  co-signature is outstanding [doc K6b]. The MCP page instead speaks of a window of about 90 seconds from creation
  [doc K8]. *Hard* cancel is an on-chain transaction, immediate, single, batch or all orders through a nonce [doc K6c].
- Fee: taker fee from 0.01% to 1% by token category; 0.1% for top-50 tokens [doc K3]. The Stop Market page says makers pay
  no fee [doc K7], yet the server packs a `feeConfig` into the signed order with a flag for which asset pays [doc K5].
  **Decode `feeConfig` before signing**; who bears it in practice could not be verified.
- Execution is not guaranteed: a taker must choose to fill [doc K7]. Rate header here: `90, 10` [live].

### 2.3 Other products
| Product | State | Use for us |
|---|---|---|
| Stop Market [doc K7] (the "Smart Intent" contracts, also behind Smart Exit) | signed order; Chainlink trigger; swap runs only if it returns the minimum; fee 0.015% to 1% | the only stop that works while the PC is off; UI only as far as we found, no API page in the index |
| Zap (ZaaS) [doc K10] | liquidity in, out, migrate; fee 0.01% to 0.25% | out of scope |
| KyberCross [doc K11] | cross-chain swaps, one source transaction, bridge risk | out of scope |
| MCP server and agent skills [doc K8, K9] | 13 tools; the MCP server returns unsigned transactions, never holds keys | useful prior art for checks; not a dependency (Node) |
| "MEV Protection" | named as a free service in the fee table [doc K3] | no API documentation found: could not verify |

### 2.4 Contracts
| | MetaAggregationRouterV2 | KSAggregationRouterV3 |
|---|---|---|
| Address (same on all chains) [doc K4] | `0x6131B5fae19EA4f9D964eAc0408E4408b66337b5` | `0x6868d319c8c9a78f7d39dc3602c5c917315132d7` |
| Returned by the API today | **yes, in every one of our calls** [live] | never seen |
| Source (Sourcify, chains 1, 42161, 8453, 137) [ver] | match on all four. Basescan says verified, and Etherscan labels the address as KyberSwap's [X7] | exact match on 1, 42161 and 8453; **none on Polygon** |
| Owner, on those 4 chains [live, ver] | `0xBE2F0354D970265BFc36D383af77F72736b81B54`: **no contract code** on Arbitrum, Base and Polygon; an EIP-7702 delegation on Ethereum, to `0x63c0c19a282a1b52b07dd5a65b58948a07dae32b`, which is MetaMask's own EIP-7702 Delegator [ver, X1]. So one signature controls it (that key may be split off-chain; we cannot see) | `0xeB28...5D9C`: a contract, listed by Kyber as its operator multisig [doc K12] |
| Audit found | none listed on the audits page for V2 | Hexens, Nov 2025: 1 low, 1 informational, fixed [3rd S1] |
| Deadline | not in the router's `swap()`; enforced inside the executor | explicit parameter |
| Pull of tokens | `transferFrom` by the router: approve the router | may pull through **Permit2** when `permitData` is empty: the spender differs |

What this means:
- **Two routers are official, and V3 is already in use on Base** [ver]: 10 V3 swaps in 4,000 blocks (about 13 minutes), all
  through the ERC-4337 EntryPoint 0.6.0 (`0x5FF1...2789`, Basescan label and Sourcify match) with source `CoinbaseDex`; none in short windows on Ethereum and Polygon. Our own calls still got V2 only. V1 of the SDK supports V2 only and refuses
  anything else, V3 included, until its decoder and approval path are written.
- V2 `swapGeneric` makes the router call any **owner-whitelisted** target with caller-supplied data [code]. If the owner
  key were lost and a token whitelisted, a `transferFrom` could spend allowances left on the router [inference]. This is
  the concrete reason for exact-amount approvals that return to zero.
- The Base V2 contract is a **different build** (18,312 bytes against 18,652). Its verified source differs only in the inherited
  interface and in one field name [ver]. Pin the code hash per chain.
- V2 `swap()` does **not** check `callTarget` against the whitelist (`isWhitelist(executor)` returned false for the executor
  in use) [code, live]. Protection comes from our own checks plus `minReturnAmount`.
- The executor `0x8F10B468b06c6FD214B65F87778827F7D113f996` is documented by Kyber as `AggregationExecutorProxy`. Its source is
  not verified on Sourcify (4 chains) or Basescan [ver]. The route data inside it is opaque to us: simulate, do not try to parse.
- **Pinning the executor address does not pin its code** [ver]. On all four chains `defaultImpl()` returns
  `0x440C1a9786D3C6f09da46b6d42320E0cF2f336A7` (also unverified). That address is not part of the bytecode, so it sits in storage.
  `owner()` is `0x56792D335D510B313FA521747559821525a459BE`, an account without code. `defaultAdminDelay()` is 0, which is the
  delay for handing over the admin role; it says nothing certain about a change of implementation. That this owner
  can replace the implementation is [inference] from the role-gated functions. Consequence: a bad executor cannot reach
  the wallet's allowances, because the router only pulls from `msg.sender` [code], but it can keep everything above
  `minReturnAmount`. **The minimum output is the only real protection.**
- `flags` was 512 in all builds; the V2 source defines constants only up to 256 [code, live]. Meaning unknown.

### 2.5 Incidents
- **Nov 2023, KyberSwap Elastic**: more than $48M lost. Cause: a wrong rounding direction in the pool's reinvestment
  logic, which led to a wrong tick and double-counted liquidity [3rd S2]. It hit **liquidity providers**. Kyber stated that
  the aggregator was "not impacted" [3rd S3].
- **Sep 2022, website**: a malicious script injected through Google Tag Manager added approvals to the attacker; $265,000
  taken from one wallet; contracts not at fault [3rd S4]. This one matters more to us: it is the reason for no third-party
  script on the signing page and for decoding everything before signing.
- **Jan 2026, SwapNet (another aggregator), Base**: an arbitrary call in its router moved funds that users had approved to it. Matcha
  Meta's post-mortem put the loss at $13.3 million; users with one-time approvals were not affected [ver, 3rd S5]. This is the same
  class of risk as the `swapGeneric` point above, in a real case.
- What 2023 does **not** prove: that the aggregator is safe. It holds no deposits between swaps, but it can spend
  allowances. We found no aggregator incident for 2025 or 2026 in one search; absence of evidence only.

### 2.6 Terms of use (1 September 2026, linked in every API response) [doc K13]
Not legal advice; the text conflicts with itself, so this is an open point.
- 8.3(b)(v) lists as prohibited: "develop any third-party applications that interact with the Sites, the KyberSwap Smart
  Contracts or DAO Smart Contract without our prior written consent". "Sites" is defined to include the Public APIs. The first
  version of this text cut the words about the **smart contracts**: calling the contracts directly is therefore not a way out [ver].
- 8.3(f)(iv) prohibits to "reverse engineer or disassemble any aspect of the KyberSwap Smart Contracts" [ver]. This may touch
  work on the executor's bytecode, including the read-only look taken in this review.
- 8.3(c)(iv) prohibits "automated means or interface not provided by us" to access the Services or harvest information; the clause ends with
  "without proper consent" [ver].
- 8.3(f)(ii) restricts storing or redistributing "proprietary or confidential data or other similar information" obtained
  via the Services. Recording quotes for backtests may touch this.
- Against that: "Public APIs" are defined as offered "without requiring a separate written commercial or partnership
  agreement", and 4.1.5 says the contracts are "directly accessible" without the Sites. That describes a fact; it is not a permission [ver].
- **Action**: write to Kyber before publishing the adapter; do not ship recorded quotes in the repository.
- Excluded countries are listed in the FAQ, "not limited to" those named [doc K14]. The user must check his own case.

## 3. API shapes

```text
GET /{chain}/api/v1/routes            header x-client-id
  required  tokenIn, tokenOut, amountIn (integer string, smallest unit)
  optional  includedSources, excludedSources, excludeRFQSources, onlyDirectPools, onlySinglePath, onlyScalableSources,
            gasInclude (default true), gasPrice, origin (user wallet), feeAmount, chargeFeeBy, isInBps, feeReceiver
  native token sentinel   0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE
  200 {code: 0, message, requestId, data: {routerAddress, routeSummary: {tokenIn, amountIn, amountInUsd, tokenOut,
       amountOut, amountOutUsd, gas, gasPrice, gasUsd, l1FeeUsd, extraFee{...}, route[[{pool, tokenIn, tokenOut,
       swapAmount, amountOut, exchange, poolType, poolExtra, extra}]], routerAddress, routeID, checksum, timestamp}}}

POST /{chain}/api/v1/route/build
  required  routeSummary (unchanged), sender, recipient
  optional  slippageTolerance (bps; 10 = 0.1%), deadline (unix s, default +20 min), permit, origin, enableGasEstimation,
            ignoreCappedSlippage, source, referral
  200 data: {amountIn, amountInUsd, amountOut, amountOutUsd, gas, gasUsd, additionalCostUsd, additionalCostMessage,
             outputChange{amount, percent, level}, data (calldata), routerAddress, transactionValue}
```

| Item asked | Where | Note |
|---|---|---|
| router, calldata, value | `routerAddress`, `data`, `transactionValue` | value = `amountIn` for native, "0" for ERC-20 [live] |
| gas | `gas` (string) | an estimate, sometimes too low, see section 7 |
| price impact | **absent** | derive from an independent price |
| route id | `routeSummary.routeID` | also written into the on-chain `clientData` [live] |
| deadline | request only | not echoed; ends up inside executor data |

The live `routeSummary` differs from the spec: it also holds `routerAddress`, and `timestamp` is a number, not a string. So keep
the raw object and post it back **unchanged**; never rebuild it from a typed model.

Behaviour we checked [live]:

| Case | Result |
|---|---|
| no `slippageTolerance` | **minimum = quote, i.e. zero tolerance** |
| `slippageTolerance` 2001 and 3000 | **accepted** without `ignoreCappedSlippage`, minimum = 0.70 of the quote at 3000, although the spec says the range is [0, 2000] [ver] |
| 9999, 10000, -5, or the text `"50"` | 400, code 4000 [ver] |
| 0.5 | accepted, 0.99995 |
| altered `amountOut`, `amountIn`, `tokenOut`, `routeID` or `timestamp` in `routeSummary` | 400, code 40013 `invalid route checksum` |
| altered `gas` or `amountOutUsd` | **accepted**: the checksum does not cover them [ver]. It is Kyber's check of us, not proof to us that the quote is honest |
| another `recipient` than the sender | **accepted** [ver]: the API does not protect against a wrong recipient; our decoder must |
| deadline in the past, no recipient, same token, zero amount | 400, code 4000 with `details[].fieldViolations` |
| unknown token | 400, code 4011 `token not found` |

`minReturnAmount = floor(build.amountOut * (10000 - bps) / 10000)`; `build.amountOut` was the quote minus 1 unit.

**Permit**: EIP-2612 only. `permit` = ABI-encoded `(owner, spender, value, deadline, v, r, s)` without selector, spender =
the returned router [doc K15]. It replaces the approval *transaction* with a *signature*: still a click, but no gas. The
page needs the token's exact domain (`name`, `version`), a common source of errors.

**V2 `swap` calldata**, selector `0xe21fd0e9` [code]: `execution = (callTarget, approveTarget, targetData, desc, clientData)`,
`desc = (srcToken, dstToken, srcReceivers[], srcAmounts[], feeReceivers[], feeAmounts[], dstReceiver, amount,
minReturnAmount, flags, permit)`. Event `Swapped(sender, srcToken, dstToken, dstReceiver, spentAmount, returnAmount)`.

**Token API**: `GET https://token-api.kyberswap.com/api/v1/public/tokens?chainIds&name` returns `decimals, isVerified,
isWhitelisted, isFOT, isHoneypot` [doc K16, live]. In the first 50 results for "USDC" on Base, 22 tokens had exactly that symbol and
**all 22 had `isVerified: true`**, one of the first two with 18 decimals [live]. So neither the symbol nor `isVerified` identifies a token.

**Pinned USDC addresses** [ver]: Circle's own list gives Base `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`, Polygon
`0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359`, Arbitrum `0xaf88d065e77c8cC2239327C5EDb3A432268e5831`, Ethereum
`0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48` [X2]; all have 6 decimals on chain. **Polygon trap**: the bridged token
`0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174` also answers `USDC` with 6 decimals on chain, it is not on Circle's list, and Kyber's
limit-order guide uses an address beginning `0x2791bca1` as "USDC". No symbol or decimals check can tell them apart. Polygon's native coin is POL, not ETH; for ETH use WETH
`0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619` (symbol and decimals read on chain only).

## 4. Signing options

| Option | How | Key exposure to our process | Unattended? | Effort |
|---|---|---|---|---|
| **(a) Local page + MetaMask extension** | page on 127.0.0.1, `eth_sendTransaction` or `eth_signTypedData_v4` | none | **No**: a click per transaction or signature | small |
| (a2) Same, with `wallet_sendCalls` (EIP-5792) | approve and swap in one atomic batch | none | No: one click for both; MetaMask may ask to upgrade the account to a smart account [doc M1]. Base and Polygon are supported; the call takes our own `id`, and code 5720 means "Duplicate batch ID" [ver, X3] | small, later |
| (b) MetaMask Connect / WalletConnect | QR code to the phone. `@metamask/connect-evm` is JavaScript; its Node guide asks for an Infura key [doc M2]. Python `walletconnect` 0.1.0 calls itself pre-alpha [doc P2]; `pywalletconnect` is GPLv3, last release 2023 [P1] | none; adds a relay and a JS dependency | No: a tap per request | medium |
| (c) Encrypted keystore, separate hot wallet | `eth-account` decrypts at start and signs | **full key of that wallet in memory** | **Yes** | small code, high responsibility |
| (d) Hardware wallet | through MetaMask, which supports Ledger, Trezor and others [doc M3] | none | No: physical confirmation | none beyond (a) |
| (e1) ERC-7715 Advanced Permissions | user grants a session account a token budget (total, per period or stream). In production MetaMask from v13.23.0, allowance types from v13.32.1 [doc M4] | none for the main key; **a session key is held by us** | **Yes, within the budget** | large: JS kit, EIP-7702 upgrade, draft ERCs |
| (e2) MetaMask Agent Wallet, server wallet | `mm` CLI (npm); `mm wallet send-transaction --payload` | key in MetaMask's enclave; **a different address**, must be funded | **Yes, inside the policy**: Guard Mode has allowlists and a 24 h outflow limit, exceptions need 2FA | medium |
| (e3) Agent Wallet, own mnemonic | mnemonic in the variable `MM_MNEMONIC` | **the whole seed phrase in the environment** | Yes; policy 2FA "coming soon" in this mode [doc M5] | reject |

Notes:
- Regular delegations **cannot be signed in the MetaMask extension**; only the typed ERC-7715 permissions can [doc M4].
  These cover token *amounts*, not "call this router". A swap would therefore be: the session account pulls up to X USDC,
  swaps it, and names the main wallet as `recipient` [inference, not tested]. Worst loss = the granted budget.
- ERC-7715 and ERC-7710 are still **Draft**; EIP-7702, 6963, 5792 and 2612 are Final [doc E1].
- Without caveats a delegation has "infinite and unbounded authority" [doc M4]. Never ask for one.
- Agent Wallet: our calldata would need the router in the allowlist. Whether KyberSwap calldata passes its threat scan was
  not tested. The outflow total does not count signatures such as Permit2 [doc M5]. The docs describe CLI 7.2.0 while npm
  has 9.0.0 (2026-12-17): recheck before use.
- Option (c), if ever built: new wallet, only the money at risk, password typed or from the OS keyring, daily cap in our
  code. Note that such a cap does **not** protect against a compromised PC; the caps in (e1) and (e2) sit outside it.

## 5. Recommended design

### 5.1 Components
- `KyberBroker` implements the `Broker` protocol of `2026-12-24-connectors-execution-venues.md`, section 4.1.
- `KyberClient`: `httpx`, two endpoints, rate limiter, no key.
- `TxGuard`: pure function `(intent, build, reference, chain state) -> Approved | Denied(reasons)`. The heart of the module.
- `SigningPage`: a **separate, short-lived server started by the CLI command**, not a route of the main FastAPI app. This
  keeps the rule "the API service never sends live in v1".
- `ChainReader`: `web3.py`, read-only: balances, allowance, `eth_call`, receipts. It has no signer at all.

### 5.2 Sequence
```text
CLI/strategy   KyberBroker        Kyber API     RPC (read)     Signing page + MetaMask        Chain
    | submit(req) |                   |             |                   |                      |
    |------------>| limits, HALT, pinned chain/token/router            |                      |
    |             |-- GET routes ---->|             |                   |                      |
    |             |-- independent reference price (CEX or oracle)       |                      |
    |             |-- allowance, balance ---------->|                   |                      |
    |             |   if allowance < amount: approve(router, exact amount) goes through the same page first
    |             |-- GET routes, POST build ------>|   (fresh, after the approval is mined)   |
    |             | TxGuard: decode, compare, floor price               |                      |
    |             |-- eth_call + estimateGas ------>|                   |                      |
    |             | journal intent (fsync)          |                   |                      |
    |<-- URL -----|-- one-time link ----------------------------------->|                      |
    |             |                                 |   shows decoded swap; user clicks "Send" |
    |             |<-- claim token once; re-check age, HALT ------------|                      |
    |             | journal HANDED_OUT (fsync) BEFORE the tx is released |                     |
    |             |                                 |                   |-- MetaMask popup, user confirms
    |             |                                 |                   |-- MetaMask broadcasts ->|
    |             |<-- tx hash (a hint, not proof) ---------------------|                      |
    |             |-- getTransaction(hash): from, to, data, value, chain == intent ? --------->|
    |             |-- receipt, wait N blocks, Swapped event, balance change ------------------>|
    |<-- FILLED --|                                 |                   |                      |
```

### 5.3 MetaMask broadcasts, not the SDK
This has consequences that a design with our own signer would not have:
- **We cannot choose the RPC**, so MEV protection is a wallet setting we can only recommend and display.
- The user can speed up or cancel in the wallet, which **changes the hash**. Track `(from, nonce)`: if the account nonce
  passed ours and the hash has no receipt, search the blocks since the broadcast for that nonce; stay `unresolved` until found.
- The user can edit gas, and approval amounts. Verify what was mined, not what was asked.
- The posted hash comes from a web page. It proves nothing until the chain shows the same `to`, `data` and `value`.
- A page closed after sending loses the hash: keep the order `unresolved` and reconcile as below.

**Reconciliation and double submission** [ver]. The nonce alone is a weak key: MetaMask chooses it, and we learn it only from the hash.
1. Journal the `RouteID` of the build. It is written to the chain in the router's `ClientData(bytes)` event (topic
   `0x095e66fa4dd6a6f7b43fb8444a7bd0edb870508c7abf639bc216efb0bcff9779`), so a *successful* swap can be found without its hash, with
   `eth_getLogs` on the router from the hand-out block on. The RouteID comes from the API,
   so also require our sender, tokens, amount and minimum in the same transaction. A reverted swap leaves no log; find it by nonce.
2. Write `HANDED_OUT`, with the account's latest and pending nonce, to disk **before** the page receives the transaction. If the
   process dies before that, nothing was sent; if it dies after, the order restarts as `unresolved` and blocks every new one.
3. A swap may be declared dead only when the timestamp of a **finalized block** (not the PC clock) is past the deadline and neither the
   RouteID nor the nonce shows it. The deadline does stop late swaps: calldata built with +300 s reverted at +400 s on Base and Polygon.
4. An **approval has no deadline**. A forgotten popup confirmed an hour later still creates the allowance. After a restart read the
   allowance again and offer to revoke it.
5. The page never retries `eth_sendTransaction` by itself, not even after an error or a reload.
6. If the account is a smart account, a batch or a relayed transaction can have another `to` and `data` on chain. MetaMask says the smart account feature is
   "automatically enabled" [X4]; the different `to` and `data` are [inference], not observed. Such a hash stays `unresolved`; decide by RouteID, the `Swapped` sender and the balance change.

### 5.4 Local page security
| Threat | Rule |
|---|---|
| Exposure on the network | bind to `127.0.0.1` only, never `0.0.0.0` |
| DNS rebinding | reject any `Host` other than exactly `127.0.0.1:<port>`. Starlette's `TrustedHostMiddleware` **ignores the port** (a wrong port passed in our test), so compare the full value |
| CSRF from another site | on POST require `Origin == http://127.0.0.1:<port>` (missing and `null` are refused) and `Sec-Fetch-Site: same-origin`; JSON body; no CORS headers [doc W1] |
| Guessing or reuse of the link | 256-bit token in the URL *fragment* (never sent to the server or logs), sent back in a header, compared in constant time, bound to one intent, single use, expires in 60 s. Remove it from the address bar at once (`history.replaceState`) [ver] |
| **Service worker left on the same address** [ver] | a **new random port for every session**. Our test in Chrome: another program had used the port before and registered a service worker; the browser then showed *its* page instead of ours, in spite of our CSP and headers. The same page on another port was clean |
| Another program takes our port later [ver] | the wallet's site permission belongs to `http://127.0.0.1:<port>`, not to our program. Call `wallet_revokePermissions` for `eth_accounts` when the session ends [X5]; not tested with a wallet |
| Two programs on one port (Windows) [ver] | bind our own socket with `SO_EXCLUSIVEADDRUSE` and give it to the server. A socket from uvicorn's `Config.bind_socket` sets `SO_REUSEADDR`, and a second program could bind the same port; the default `Server.run` refused it |
| Other browser extensions [ver, inference] | CSP does not stop them, and one of them can change the request between page and wallet. Use a separate browser profile with MetaMask only |
| Injected script | no third-party script, font or analytics; CSP `default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`; output by `textContent`, since token names are attacker-controlled |
| Clickjacking | `frame-ancestors 'none'` and `X-Frame-Options: DENY` |
| Wrong wallet extension | EIP-6963 list, the user picks; `rdns` is self-declared and "prone to impersonation" [doc E1], so show it, do not trust it |
| Tampering in the page | the page sends the server's transaction unchanged; the server verifies the mined one. That **detects, it does not prevent**: before signing only the wallet's own screen stands in the way, so compare router address, amount and network there [ver] |
| Local malware | out of scope; only the wallet's own screen or a hardware device helps |

The MetaMask manifest injects into `http://*/*`, so a plain-HTTP loopback page works [code M6]. Chrome's Local Network
Access prompt concerns requests from *public* sites to loopback [doc W2]; our page is itself on loopback. Use it as an extra
layer, not as the defence. A random port makes MetaMask ask for the connection again in each session [inference]. Accept that extra
click: the first version of this text preferred a fixed port, and the service-worker test above refutes that advice [ver].

**Wrong chain** [ver]. Both routers and the executor have the same address on every chain, so a wrong network does reach a real router. Put `chainId` in the
transaction as well as checking `eth_chainId`; whether MetaMask rejects a mismatch in `eth_sendTransaction` could not be verified. As one data
point, native-sell calldata built for Base reverted when simulated on Ethereum, Arbitrum and Polygon. An `approve` sent to an address without code
succeeds and does nothing (Base USDC has no code on Polygon), so confirm an approval by reading the allowance on the intended chain, not by the receipt [inference].

### 5.5 Mapping to the broker protocol
A swap is a quote plus an atomic fill. There is no resting order and no partial fill.

| Protocol | Swap | Limit order (later) |
|---|---|---|
| `capabilities()` | MKT and IOC-LMT as "minimum output"; no short, no post-only; `lookup_by_client_id` no | LMT GTC with expiry |
| `submit` | build, guard, open the page; returns SUBMITTED + `unresolved` until mined | sign, POST |
| limit price | becomes `minReturnAmount`; the chain enforces it | `takingAmount / makingAmount` |
| ACCEPTED | not used. The nearest event is "seen by the RPC", which is no commitment | `open` |
| FILLED | receipt `status = 1`, `Swapped` event matches, N confirmations | `filled` |
| REJECTED | user refusal (error 4001) or revert (`status = 0`: **gas is still paid**, book it as a cost) | API error |
| EXPIRED | link timeout or quote too old before the click: never sent. After sending: a finalized block is past the deadline **and** neither RouteID nor nonce shows the swap (section 5.3) [ver] | `expired` |
| `cancel` | before the click: drop the link. After: only the wallet can replace the transaction; return `unresolved` | gasless, or hard cancel for certainty |
| `fills` | qty and price from `Swapped` (`returnAmount` is measured from balances; `spentAmount` is only the requested amount [ver, code]); fee = gas used * effective price + L1 fee, in native units | `transactions[]` |
| `positions` | none: spot only. `balances()` = native + pinned ERC-20 list at one block | reduce by open orders |
| kill switch | checked before building, before showing the link **and** when the token is claimed. It cannot recall a sent transaction | cancel own orders |

The approval is its own journaled transaction with its own state, not a hidden step of the swap.

**Paper mode** uses `GET /routes` only, with the same guard, and fills at `min(quote, later quote)` after a chosen delay. It
does not need a wallet address. Do not call `build` in a loop: it can consume live market-maker quotes.

## 6. Safety checklist (every item fails closed)
1. **Chain and account**: `eth_chainId` of our RPC, the wallet and the intent are equal; `from` is the configured address and the wallet
   exposes it. Re-check both on `chainChanged` and `accountsChanged`.
2. **Router and executor**: router equals the pinned V2 address. V3 or anything else: refuse, tell the user, never auto-update. Per
   trade, also compare the executor's `defaultImpl()` and the code hashes of router, executor and implementation with the values recorded
   **for that chain** (the implementation has the same address on all four chains but a different hash on each). A change means:
   stop and review. Values read today: executor `0xc3fe18bd9e1e31adecfcaba58177f3d796c3028e7d53a628e321e18295e10682` (equal on all four);
   implementation on Base `0x707aff0c28449742bb625ac8a1d0789635dce508d398e6c5e45a2c83edf427ce`, on Polygon
   `0xd50bb097979ff4c004b5b2464a585a0b58e235f443019746b91cff17d0f66a64`. Record all of them again when pinning. It can still change between our check and inclusion, so item 5 stays the real defence [ver].
3. **Tokens**: pinned `(chain, address, decimals)`, decimals re-read on chain. Token lists are labels only. Refuse
   fee-on-transfer, rebasing and honeypot tokens.
4. **Calldata**: selector `0xe21fd0e9`; `srcToken`, `dstToken`, `amount` as intended; `dstReceiver` = own address; `value` =
   amount for native, else 0; fee lists empty; `permit` empty unless we made it; `callTarget` = pinned executor; every
   `srcReceivers` entry equals that executor, and `srcAmounts` sum to at most `amount`; `approveTarget` zero; bit 0x01
   (partial fill) unset; `flags` = 512 exactly, else refuse and review. Re-encoding must reproduce the same bytes.
   A route that legitimately sends tokens straight to a pool would be refused too; loosen only with recorded evidence.
5. **Minimum output against an independent price**: `minReturnAmount >= amount * ref * (1 - max_total_cost)`. Comparing it only
   with Kyber's own quote is circular. Use two independent sources and refuse when they disagree. A dishonest API or executor that stays
   inside the cap can take up to the cap on **every** trade, so also keep a daily budget for total cost, not only for notional [ver].
6. **Caps**: slippage default 50 bps, hard cap 100, always sent explicitly; quote cost cap 100 bps against the reference;
   reference no older than 10 s; quote no older than 15 s when the user clicks. Design choices, not sourced numbers.
7. **Stablecoin basis**: check USDC/USD too; the reference is in USD, the swap is in USDC.
8. **Approval**: exact amount, to the pinned router; refuse "unlimited". **Read the existing allowance first**: if it is larger than the
   trade (for example left by the KyberSwap website), the flow in 5.2 would skip the approval and keep the risk. Stop and offer to reduce it [ver].
   The new allowance returns to zero only if the swap is mined,
   so offer a revoke (`approve(router, 0)`) for an abandoned swap and show any allowance left. USDT on Ethereum needs a reset to
   0 first [doc K17]. Permit2 is not needed with V2.
9. **Simulation** (a dishonest RPC can fake this, the allowance and the receipt; confirm the receipt with a second provider [ver, inference]): `eth_call` from the user's address at `latest`; success and returned amount >= minimum. Then `eth_estimateGas`.
   Passing is necessary, not sufficient: state changes before inclusion.
10. **Deadline**: 180 s, sent to `build`. Since it is hidden in executor data, verify it by simulating with the block time moved past it.
11. **Gas**: limit = our estimate * 1.2; ceiling on the total fee in USD; keep a native reserve.
12. **MEV**: Ethereum has a public mempool, so use protection. Either MetaMask Smart Transactions, on by default, **or** a private
    RPC set in the wallet: a custom RPC overrides Smart Transactions [doc M7]. Flashbots Protect
    `https://rpc.flashbots.net/fast` retries for 25 blocks by default and drops reverting transactions [doc V1]. MEV Blocker
    offers `https://rpc.mevblocker.io/noreverts` and still advises slippage control [doc V2]; it was recently acquired, so recheck before relying on it. Do not switch RPC while a
    transaction is pending [doc V1]. Base has no public mempool and Arbitrum's is private [doc V3, V4]; the operator still sees the order.
    **Polygon has a public mempool** [ver; rests on one phrase in X6]. Smart Transactions covers Polygon, Base and Arbitrum too [doc M7]. Polygon announced a private
    endpoint in April 2026, but the post gives no URL and speaks of paid tiers [ver, X6]. Do not rely on it yet.
13. **Pending limit**: one open transaction per account; no new one until the nonce is resolved.
14. **Finality**: show the fill after N blocks, book it as final at the `finalized` tag. Lag today: 948 s Ethereum, 1093 s Arbitrum,
    1349 s Base [live]; a second reading gave 960, 1103 and 1000 s, and **3 s on Polygon** [ver]. Choose N by time, not by count: Base makes a block every 200 ms [doc V3]. A receipt that disappears moves the order back to `unresolved`.
15. **Fill truth**: `Swapped` event emitted by the pinned router, cross-checked with token balance change (gas excluded for native).
16. **Limits and journal**: per-trade and daily notional, HALT file, append-only record of the quote, decoded fields and hash.
17. **Typed data (limit orders, permit)** [ver, inference]: never sign what the API returns. A hostile answer to `sign-message` could be a token
    permit instead of an order. Build the message locally; pin primary type, field list, `chainId` and `verifyingContract`, and refuse any difference.

## 7. Cost model

Quotes taken 2026-12-24, 08:17 to 08:18 UTC. Cell = cost in bps against the Coinbase ETH-USD mid / gas in bps [live].

| Notional | Ethereum sell | Ethereum buy | Arbitrum sell | Arbitrum buy | Base sell | Base buy |
|---|---|---|---|---|---|---|
| $100 | -1.1 / 5.71 | -1.2 / 9.55 | +4.0 / 1.60 | +0.5 / 1.11 | -2.0 / 0.37 | +2.8 / 0.52 |
| $1,000 | +3.0 / 1.61 | -2.1 / 1.61 | +6.3 / 0.16 | +3.4 / 0.39 | -0.3 / 0.18 | +10.3 / 0.13 |
| $10,000 | +4.5 / 0.79 | -2.5 / 0.18 | +1.8 / 0.02 | +4.6 / 0.07 | -0.2 / 0.04 | +3.2 / 0.02 |
| $100,000 | +7.4 / 0.18 | +0.6 / 0.04 | +4.8 / 0.02 | +5.5 / 0.01 | +0.1 / 0.01 | +11.2 / 0.00 |
| $1,000,000 | +5.0 / 0.02 | +3.0 / 0.02 | **+89.9** / 0.01 | +43.3 / 0.00 | +12.1 / 0.00 | +16.5 / 0.00 |
| $5,000,000 | +21.3 / 0.00 | +22.0 / 0.01 | **+939.3** / 0.00 | **+796.4** / 0.00 | +75.7 / 0.00 | +71.9 / 0.00 |

Others, sell, $1k / $10k / $100k / $1M: WBTC on Ethereum -9.1 / -5.6 / +3.4 / +7.8; ARB on Arbitrum +4.6 / +13.6 / +31.0 / +1148.

**Second reading [ver]**, 08:48 to 08:50 UTC, same method; cost in bps against the Coinbase mid, sell / buy, gas not included:

| Notional | Polygon WETH/USDC | Polygon POL/USDC | Base ETH/USDC |
|---|---|---|---|
| $100 | -3.0 / +7.2 | +8.8 / +1.6 | -1.9 / +1.6 |
| $1,000 | +1.2 / +9.0 | +10.6 / +3.6 | -3.0 / +2.3 |
| $10,000 | +3.1 / +7.7 | +16.2 / +8.4 | 0.0 / +2.4 |
| $100,000 | +5.9 / +12.4 | +27.7 / +18.8 | +0.3 / +11.2 |
| $1,000,000 | **+829** / **+1428** | **+3403** / **+1261** | +14.2 / +14.5 |

Gas was at most 1.8 bps at $100 and 0.2 bps from $1,000 up. Arbitrum at $5M repeated: +924 / +793. So on Polygon plan for at most $100k per trade.

**How to read it**: one snapshot, quiet market, Ethereum gas near 0.11 gwei. USDC is taken as 1 USD and the two prices are not
simultaneous, so a few bps are noise and basis. **Negative cost is not an edge.** `/routes` quotes included RFQ and
proprietary sources and are not firm. Do not fit a curve to this; collect it over weeks.

```text
cost_usd = notional * [ impact(size, pair, chain, regime) + basis ]     quote against the independent mid (includes pool fees)
         + notional * decay                                             quote -> execution
         + (gas_swap + gas_approve) * gas_price + l1_fee                gas in native units, re-priced at each date
         + P(revert) * gas_cost  + mev(chain, protected?)
fill     = min(quote, realised)                                         no price improvement: surplus is kept by Kyber
```
- **Do not add pool fees**: they are already inside the quote.
- *Decay*: our six simulations, a few seconds after the quote, gave 0.0, -0.7, -1.1, -2.0, -2.7 and -4.3 bps, never positive.
  Six points: a hint, not an estimate. A human click adds many seconds more.
- *Gas*: the API estimate was above our `eth_estimateGas` in five cases but **30% below** in one (511,221 against 728,797 on
  Arbitrum). Use our own estimate.
- *Approvals* add a transaction per trade with the exact-amount rule; its gas was not measured. Permit avoids it for supported tokens.
- *MEV*: not measured. Bound it by the slippage setting: the worst case is the minimum output.
- For backtests use a table by `(chain, pair, side, size)` with interpolation, no extrapolation above the largest measured size, and a
  pessimistic percentile. Gas history must be that of the date tested, not today's.

## 8. Libraries, RPC, test chain

| Package | Version (date) | Licence | Python | Note |
|---|---|---|---|---|
| web3 | 8.0.0 (2026-08-31) | MIT | >=3.10, <4 | repository now under ApeWorX; major release, dropped 3.8 and 3.9. Pin `>=8,<9` |
| eth-account | 0.14.0 (2026-08-23) | MIT | >=3.10, <4 | needed only for EIP-712 hashing and tests in v1 |
| eth-abi | 6.0.0 (2026-08-22) | MIT | >=3.10, <4 | |
| eth-tester / py-evm | 0.14.0b1 / 0.12.1b1 | MIT | >=3.10 / >=3.8 | betas; not needed, prefer anvil |

- `web3` resolves with binary wheels only on Windows for Python 3.10 to 3.14 (40 or 41 packages). Installed and imported on 3.10.20
  and 3.13.14 [live]. That is heavy: make it an extra, `crypto-quant[evm]`.
- **Side finding**: FastAPI needs Python 3.11 from **0.162.6** (2026-11-13) on, not from 0.168; on 3.10 the resolver stops at 0.162.5
  with Starlette 1.7.0, while 3.11 and later get 0.168.4 with 1.11.2 [ver]. On 3.10 the web stack of the signing page is thus frozen
  and may miss security fixes: a reason to require 3.11 for live signing, or to build the page without FastAPI.
- Public RPCs: PublicNode worked on all four chains with state overrides, and with block-time overrides on Ethereum, Arbitrum, Base and Polygon [live, ver]; it refused `eth_getLogs` over 2,000 blocks on Arbitrum with HTTP 403 (seen once, cause unknown) [ver], which matters for the reconciliation in 5.3; it is rate-limited without a published figure on the
  page we read [doc R1]. `https://arb1.arbitrum.io/rpc` gives no uptime, latency or rate guarantee [doc R2]. `https://mainnet.base.org` is "best
  effort ... not suitable for production" [doc R3]. Make the URL configurable, use a second one to cross-check, and remember that the
  provider sees the address.
- **Polygon with web3.py 8**: `get_block` fails with `ExtraDataLengthError` until `ExtraDataToPOAMiddleware` is injected at layer 0 [ver].
- **anvil** (Foundry) forks a chain at a block, impersonates accounts and moves time, without any key [doc F1]. It installs natively on
  Windows through `foundryup` [doc F2]. It was not installed here, so the fork tests below are a plan.
- A **testnet is not useful**: the aggregator's chain list has no testnet [doc K1]. A fork has real pools, but the API builds against
  the live state, so record the calldata together with its block and fork there. RFQ and proprietary pools can fail on a fork.

## 9. Tests with known answers

| Test | Expected |
|---|---|
| selectors | `swap` V2 `0xe21fd0e9`; `swap` V3 `0x330c333e`; `swapGeneric` `0x59e50fed`; `approve` `0x095ea7b3`; `allowance` `0xdd62ed3e` |
| topic of `Swapped` | `0xd6d4f5681c246c9f42c203e287975af1601f8df8035a9251f79aab5c8f09e2f8` |
| EIP-712 "Mail" example of the standard | digest `0xbe609aee343fb3c4b28e1df9e632fca64fcfaede20f02e86244efddf30957bd2` |
| minimum output, 50 bps | 156075952 -> 155295572; 156080266 -> 155299864; 156239790 -> 155458591; 320173426688977727 -> 318572559555532838 |
| slippage never omitted | a request without the field is a bug: the API would return zero tolerance |
| guard, one mutation each | router V3, other recipient, other token, amount + 1, non-empty fee list, `flags` 513, unknown executor, wrong value, 18-decimals USDC: each DENIED, with its own reason |
| size sanity | recorded $5M Arbitrum quote (939 bps) is DENIED at a 100 bps cap |
| lying API | quote and minimum both 10% low, consistent with each other: DENIED by the independent price only |
| recorded simulation | minimum raised 1% above the quote -> `Return amount is not enough`; wrong value -> `Invalid msg.value`; no allowance -> `TransferHelper: TRANSFER_FROM_FAILED` |
| deadline | built with +300 s: succeeds at +290 s, `Call failed` at +310 s; control built with +7200 s succeeds at +3600 s (seen on Arbitrum and Ethereum) |
| page | `Host: evil.example` 400; right host with wrong port refused; `Origin` missing, `null`, `http://localhost:<port>` 403; second use of the token refused; expired token refused |
| hash lies | hash of someone else's transaction, or same `to` with other data: never FILLED |
| replaced, reverted, reorged | speed-up found by nonce; `status = 0` books gas and no fill; vanished receipt returns to `unresolved` |
| kill switch | HALT set between link creation and the click: no transaction is handed out |
| handed out, then crash [ver] | process killed after the claim: on restart the order is `unresolved` and new orders are blocked; a `ClientData` log with our RouteID turns it into FILLED |
| standing allowance [ver] | allowance above the trade amount: DENIED, with an offer to reduce it |
| executor changed [ver] | `defaultImpl()` or a code hash differs from the record: DENIED |
| Polygon USDC [ver] | `0x2791...4174` in place of `0x3c49...3359`: DENIED although symbol and decimals are equal |
| typed data swap [ver] | server answers `sign-message` with a `Permit`: never shown to the wallet |
| port [ver] | two sessions use different ports; a second bind on our port fails on Windows |
| no signer | static test: the package imports no `Account.from_key`, `sign_transaction` or `send_raw_transaction` |
| fork (anvil) | impersonated account: approve exact, swap, balance change = event, allowance back to 0 |

Golden files must be synthetic or built by us, because of the terms (section 2.6).

## 10. Plan
**v1**: `KyberClient`, token and router pins per chain (chain list to be confirmed by the author, section 2.1) behind provider interfaces for
chains, data and execution, `TxGuard`, independent reference, paper mode, signing page, exact approval,
receipt tracking, journal. Order of work: guard and paper first, page second, live last with a very small amount.
**Later**: EIP-2612 permit; approve + swap batch; limit orders; router V3; scheduled quote collection (after the terms are clear);
bounded automation through ERC-7715, or the Agent Wallet.
**Not planned**: unlimited approvals, seed phrases or main keys in any form, arbitrary tokens by symbol, cross-chain, Zap.

## 11. Open points
1. Does KyberSwap consent to a third-party open-source client and to storing quotes (section 2.6)? Ask in writing.
2. When will the API start returning router V3, and will old routes keep working?
3. Meaning of flag 512; source of the executor and its implementation, and who may replace it; whether the V2 owner plans a multisig.
4. Which trades are subject to the surplus collection.
5. Actual rate limit (3 per second or 20 per 10 s); real gasless-cancel delay (5 minutes or 90 seconds); who pays the limit-order fee.
6. Not tested: the whole MetaMask flow, permit, limit-order signing, Agent Wallet, ERC-7715, anvil. The first needs the author at the PC.
7. Whether MetaMask shows a readable summary of the V2 calldata. If it shows raw bytes, our page is the only readable view, which makes a hardware wallet less
   useful as a second check.
8. MetaMask's `rdns` value was not confirmed from an official page. Kyber's gasless-cancel example sends `Origin: https://kyberswap.com`; whether
   the API requires it is unknown, and we should not imitate another origin without asking.
9. Tax records for swaps in the author's country: not studied here.
10. For the author: please confirm the first chains. The data support **Base** first, for trades up to $100k, with the wallet holding only trading
    money. **Polygon** works too, with three extra duties: MEV protection, the USDC pin, and the $100k ceiling [ver].

## 12. Sources (opened 2026-12-24)
KyberSwap (`https://docs.kyberswap.com/` + path):
- K1 developer-guide/aggregator-api/aggregator-api-specification/evm-swaps
- K2 developer-guide/start-here/rate-limits-and-client-id
- K3 getting-started/fee-schedule
- K4 developer-guide/aggregator-api/contracts
- K5 developer-guide/limit-order-api/api-reference/maker-api; K5b .../limit-order-api/contracts-and-addresses
- K6 developer-guide/limit-order-api/how-to-guides/place-a-limit-order; K6b .../cancel-an-order-gasless; K6c .../cancel-an-order-hard-cancel
- K7 user-guide/stop-market, user-guide/stop-market/faqs, user-guide/stop-market/deployment-contracts
- K8 ai-agent-hub/mcp-server-for-hosted-agents
- K9 ai-agent-hub/overview and ai-agent-hub/skills-for-local-agents
- K10 developer-guide/zap-as-a-service-zaas-api
- K11 developer-guide/kybercross-api
- K12 reference/kyberswap-operator-multisig; audits: security/audits
- K13 <https://kyberswap.com/files/KyberSwap%20-%20Terms%20of%20Use%20-%2001%20September%202026.pdf>
- K14 getting-started/quickstart/faq
- K15 developer-guide/aggregator-api/how-to-guides/permit
- K16 <https://raw.githubusercontent.com/KyberNetwork/kyberswap-skills/main/skills/token-info/SKILL.md>
- K17 <https://raw.githubusercontent.com/KyberNetwork/kyberswap-skills/main/skills/swap-approve/SKILL.md>
- Contract source: `https://sourcify.dev/server/v2/contract/{chainId}/{address}` for both routers

Security history:
- S1 <https://hexens.io/audit-reports/kyber-network-ksaggregationrouterv3-nov-2025>
- S2 <https://blocksec.com/blog/yet-another-tragedy-of-precision-loss-an-in-depth-analysis-of-the-kyber-swap-incident-1>
- S3 <https://crypto.news/kyberswap-suffers-multichain-exploit-resulting-in-45m-loss/>
- S4 <https://www.halborn.com/blog/post/explained-the-kyber-network-hack-september-2022>
- S5 <https://cointelegraph.com/news/swapnet-hack-smart-contract-exploit-base>

MetaMask and standards:
- M1 <https://docs.metamask.io/metamask-connect/evm/guides/send-transactions/batch-transactions>
- M2 <https://docs.metamask.io/metamask-connect/evm/quickstart/nodejs>; provider: <https://docs.metamask.io/metamask-connect/evm/reference/provider-api>
- M3 <https://support.metamask.io/more-web3/wallets/hardware-wallet-hub/>
- M4 <https://docs.metamask.io/llms-smart-accounts-kit-full.txt> (Advanced Permissions, supported permissions, caveat enforcers)
- M5 <https://docs.metamask.io/llms-agent-wallet-full.txt> (architecture, trading modes, outflow policy, commands)
- M6 <https://raw.githubusercontent.com/MetaMask/metamask-extension/main/app/manifest/v3/_base.json>
- M7 <https://support.metamask.io/manage-crypto/transactions/smart-transactions/>
- E1 `https://raw.githubusercontent.com/ethereum/EIPs/master/EIPS/eip-{712,1193,5792,6963,7702}.md` and
  `https://raw.githubusercontent.com/ethereum/ERCs/master/ERCS/erc-{2612,7710,7715}.md`

MEV, RPC, web, tools:
- V1 <https://docs.flashbots.net/flashbots-protect/quick-start>, /settings-guide, /overview
- V2 <https://mevblocker.io/>
- V3 <https://docs.base.org/base-chain/network-information/transaction-ordering>
- V4 <https://docs.arbitrum.io/how-arbitrum-works/sequencer>
- R1 <https://www.publicnode.com/>; R2 <https://docs.arbitrum.io/build-decentralized-apps/reference/node-providers>; R3 <https://docs.base.org/base-chain/quickstart/connecting-to-base>
- W1 <https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html>; middleware: <https://starlette.dev/middleware/>
- W2 <https://developer.chrome.com/blog/local-network-access>
- F1 <https://getfoundry.sh/anvil/overview> and <https://www.getfoundry.sh/anvil/custom-methods> (the latter through Context7); F2 <https://getfoundry.sh/introduction/installation>
- C1 reference prices: `https://api.exchange.coinbase.com/products/{ETH-USD,BTC-USD,ARB-USD}/ticker`; MEV Blocker acquisition notice: <https://docs.cow.fi/mevblocker>
- P1 `https://pypi.org/pypi/{name}/json` for web3, eth-account, eth-abi, eth-tester, py-evm, pywalletconnect, fastapi; npm registry for the MetaMask packages
- P2 <https://pypi.org/pypi/walletconnect/json>; web3.py documentation through Context7 (`/apeworx/web3.py`)

Added by the verification:
- X1 <https://etherscan.io/address/0x63c0c19a282a1b52b07dd5a65b58948a07dae32b>, and X4 below, which names the same address
- X2 <https://developers.circle.com/stablecoins/usdc-contract-addresses>
- X3 <https://docs.metamask.io/metamask-connect/evm/reference/json-rpc-api/wallet_sendCalls>
- X4 <https://support.metamask.io/configure/accounts/what-is-a-smart-account/>
- X5 <https://docs.metamask.io/metamask-connect/evm/reference/json-rpc-api/wallet_revokePermissions> (extension only)
- X6 <https://polygon.technology/blog/polygon-launches-private-mempool-mev-protection-is-now-a-one-line-integration>
- X7 <https://basescan.org/address/0x6131B5fae19EA4f9D964eAc0408E4408b66337b5#code>, <https://basescan.org/address/0x8F10B468b06c6FD214B65F87778827F7D113f996>,
  <https://etherscan.io/address/0x6131B5fae19EA4f9D964eAc0408E4408b66337b5>, <https://basescan.org/token/0x833589fcd6edb6e08f4c7c32d4f71b54bda02913>

## 13. Verification (2026-12-24)
Second reviewer, whose task was to refute this text. Only read-only requests, builds with a public example address, `eth_call` and `eth_estimateGas`.
Nothing was signed or sent, no order was created, no wallet was opened.

**What changed**
| # | First version | Now | How it was checked |
|---|---|---|---|
| 1 | Prefer a fixed port for the signing page | **Random port per session** | local test, headless Chrome with an empty profile, conclusive in two runs (an earlier one closed the browser too soon to register it): a service worker from another program replaced our page on the same port, not on another one. Our server still logged a request for `/`; we did not find out why |
| 2 | The pinned executor counts as known code | It is an unverified proxy; its implementation address is in storage and probably replaceable [inference] | `defaultImpl()`, `owner()`, `defaultAdminDelay()` and bytecode on 4 chains; Sourcify, Basescan |
| 3 | Terms quoted with a gap | The gap hid "KyberSwap Smart Contracts"; 8.3(f)(iv) added | PDF downloaded again and read |
| 4 | V3 "never seen" | True for the API, but V3 is live on Base | `eth_getLogs` and receipts |
| 5 | Find lost transactions by nonce and balance | RouteID in the `ClientData` event, `HANDED_OUT` on disk first, finalized block time | decoded live logs on Base |
| 6 | Approve if the allowance is too small | Also stop if it is too large | review of the flow |
| 7 | Decode `feeConfig` before signing | Build all typed data locally | review of the flow |
| 8 | FastAPI needs 3.11 from 0.168 | from 0.162.6 | PyPI |
| 9 | Contracts page adds two chains | adds three (Ink) | page source |
| 10 | No Polygon data | contracts, builds, simulations, costs, finality, USDC trap | live |
| 11 | Delegate of the V2 owner unknown | MetaMask's EIP-7702 Delegator | Etherscan, MetaMask support page |

**Checked and confirmed**
- API: this review sent **32** `route/build` requests, all without RFQ sources: 8 to compare the four chains, 4 for simulations, 19 edge cases
  and 1 wrong-chain test. The 8 comparison builds (sell and buy on Ethereum, Arbitrum, Base and Polygon) all returned router V2, selector `0xe21fd0e9`, the pinned executor, no fee
  receivers, empty permit, `approveTarget` zero, `flags` 512, value as described, `build.amountOut` = quote - 1, and the minimum exactly as in the formula.
- Slippage is in bps and defaults to 0; the native sentinel is a valid EIP-55 address; an omitted, past or missing field behaves as in section 3.
- Simulations on Base and Polygon in both directions: result -8.4 to 0.0 bps against the quote, never better; `Call failed` after the deadline;
  `Invalid msg.value`; `TRANSFER_FROM_FAILED` without allowance.
- V2 source read in full: no whitelist check in `swap()`, whitelist in `swapGeneric`, constants up to 256. Selectors, the `Swapped` topic, the EIP-712
  example digest and the four minimum-output examples were computed again and agree.
- EIP-712, 1193, 5792, 6963, 7702 and ERC-2612 are Final; ERC-7710 and 7715 are Draft.
- Package versions, dates and licences in section 8; `web3` resolves with wheels only for Windows on 3.10 and 3.14; npm `@metamask/agent-wallet` 9.0.0.
- MetaMask: ERC-7715 version numbers, delegation limits, Agent Wallet modes and outflow gaps, manifest matches, Smart Transactions and its custom-RPC note
  (that note names Ethereum, Linea, Base, Arbitrum and BNB Smart Chain, **not Polygon**).
- Fees, rate-limit texts and headers (20 per 10 s; limit orders 90 per 10 s), audits page (only V3 for the aggregator), operator multisig, limit-order contract
  on the four chains, the three incident reports, `TrustedHostMiddleware` ignoring the port.

**Attack review of the signing flow**
| Attack | What stops it | What remains |
|---|---|---|
| Hostile API answer | own pins, full decode and re-encode, independent price | up to the cost cap per trade: hence the daily cost budget |
| Hostile web page calling 127.0.0.1 | `Host`, `Origin`, `Sec-Fetch-Site`, one-time token | service worker on a reused port: hence the random port |
| Wrong chain | chain checks, token pins | the switch between check and popup; a revert costs gas |
| Approval drain | exact amount, standing allowance refused, revoke offered | the exact amount, between approval and swap |
| Tampered calldata in the page or by an extension | wallet screen, separate browser profile | detection only after mining; whether MetaMask shows the V2 call in readable form is unknown |
| Double submission after a crash | `HANDED_OUT` first, single-use token, RouteID, one open order | a late approval popup, which has no deadline |
| Dishonest RPC | independent price, on-chain minimum, second provider for receipts | wrong display until the second provider answers |
| Executor or router owner turns hostile | exact approval, `minReturnAmount` | everything between the minimum and the fair price |

**Not checked**
- Anything that needs a wallet: the popup, `chainId` mismatch, `wallet_revokePermissions`, permit, batches, Agent Wallet, ERC-7715.
- Limit-order signing endpoints and `feeConfig` (they start an order); the keyed gateway; the pages for Zap and KyberCross.
- Polygonscan answered 403 and Blockscout showed a bot check, which was not bypassed. So Polygon addresses rest on Sourcify, the chain itself and Circle's list.
- Whether the owner of the executor can in fact replace the implementation, and with what delay.
- The full cost table (only the rows named above were repeated), WBTC and ARB rows, gas history, anvil, the USDT reset rule, excluded countries.
- Whether other sources than `CoinbaseDex` receive router V3. Legal meaning of the terms: ask Kyber or a lawyer.
