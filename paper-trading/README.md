# Paper trading

Fake money, real prices. **This code never places an order.** It reads public Coinbase daily candles and simulates three rule sets side by side, $1,000 of virtual cash each, starting 2026-12-01.

| Strategy | Rule |
|---|---|
| `HOLD_BTC` | Benchmark: all-in BTC on day one, never touch it. |
| `DCA_REBAL` | $50/week into 70% BTC / 30% ETH until cash runs out; rebalance quarterly if drift > 5 points. |
| `TREND_200` | 100% BTC while BTC closes above its 200-day average, 100% cash when below. Checked weekly. |

Decisions happen on Mondays using Sunday's daily close (UTC). Every trade pays 0.9% fee (your current Coinbase taker rate) + 0.1% slippage. Rules and numbers live in `config.json`.

## Run it

```bash
python3 engine.py backtest   # writes reports/backtest.md
python3 engine.py paper      # writes reports/paper-status.md
```

No dependencies beyond Python 3. Needs network access to `api.exchange.coinbase.com` (public, no key). Price cache in `data/` is gitignored.

The paper run is replayed from the start date every time, using the same simulator as the backtest, so there's no hidden state to drift and the backtest can't use rules the live run doesn't.

## Graduation criteria (before any real money)

1. At least 8 weekly decision points logged.
2. The chosen strategy's behavior matches its rules on every trade (check the trade log).
3. You can sit through its worst backtested drawdown without overriding it. If -45% would make you pull the plug, it's the wrong strategy for you.
4. Then: separate Coinbase portfolio, a spend cap in agent controls, small size, every order previewed.
