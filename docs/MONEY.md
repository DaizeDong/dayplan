# Money From Mail Notices

Banks, cards and exchanges send a notice for many movements. `money` reads those notices and keeps a ledger on this computer.

## Use

```text
python -X utf8 dayplan.py --home "<your folder>" money sync              read new notices and book them
python -X utf8 dayplan.py --home "<your folder>" money sync --days 365   read further back
python -X utf8 dayplan.py --home "<your folder>" money show --days 30    totals by month, largest spending, last known balances
python -X utf8 dayplan.py --home "<your folder>" money show --owner personal    the same, for one owner only
python -X utf8 dayplan.py --home "<your folder>" money rebuild           read the notices again and replace the ledger
```

It uses the `gmail` entries of `"sources"` in `config.json`. There is nothing else to set up.

The first `sync` reads 90 days. Later ones start three days before the newest entry. For each institution it prints how many mails it looked at, how many entries it booked, and the subjects it did not recognise.

If one mailbox cannot be read, nothing is booked and the run says which one. Fix it, or set `"enabled": false` on its entry.

`rebuild` reads at least as far back as the oldest entry. The old ledger stays until all mail is read. Entries whose mail was deleted are lost.

## What It Does Not Do

- `sync` does not log in to a bank or an exchange. `pull` uses only read only keys and Plaid.
- `sync` does not know a balance unless a notice states one.
- It does not convert currencies or add two of them together.
- `sync` sends nothing. Its only connection is to Gmail, read only. No mail is marked as read. `pull` only reads.

## What Is Recognised

| Institution | Booked |
|---|---|
| `bofa` | Zelle payments sent and canceled, bill payments, wires sent, mobile check deposits, credit card statement balances |
| `etherfi` | Vault deposits, trades, delayed card transactions, balance corrections, low balance alerts that state the balance |
| `venmo` | Payments sent and received, purchase receipts, transfers to a bank and their cancellation |
| `binance` | Deposits and withdrawals, from Chinese notices |

Declined payments, requests that are not done yet, logins, security notices and marketing are never booked.

## Ledger Format

The ledger is `<your folder>/money/ledger.jsonl`. Each line is one JSON object. New lines are appended.

| Field | Meaning |
|---|---|
| `id` | Unique name of the entry |
| `at` | Local time of the movement. The time of the mail when the notice has none |
| `institution` | Name of the parser, such as `venmo` |
| `account` | Short label from the notice, such as the last 4 digits. Empty when the notice has none |
| `kind` | `spend`, `income`, `transfer_in`, `transfer_out`, `fee`, `refund`, `trade` or `balance` |
| `amount` | Positive number. A `balance` may be 0: the account is empty |
| `currency` | As in the notice |
| `counterparty` | Who was paid, or who paid |
| `memo` | A few words of detail |
| `source` | `mail:<parser name>`, `pull:<source>` for a balance read by `money pull`, `api:`, `chain:` or `plaid:` for a movement it read |
| `ref` | Hash of the mailbox and the Message-ID. One mail is never booked twice |

A payment to a person or a shop is `spend`. A payment from a person is `income`. Bank transfers, wires, bill payments, crypto deposits and crypto withdrawals are `transfer_in` or `transfer_out`, because they often go to an account of your own. A `trade` holds what was given; the memo holds what was received. The memo of a card statement `balance` says whether it is owed or in your favor.

## Whose Money It Is

One person may hold private money and the money of a business in the same accounts. Every entry has an owner: `personal`, `business` or `unsure`. The owner is not stored in the ledger. It is worked out on each read from `<your folder>/money/owners.json`, so a new rule also reaches old entries.

```json
[
  {"owner": "business", "institution": "binance", "currency": "USDT", "min": 1000},
  {"owner": "personal", "institution": "venmo"},
  {"owner": "personal", "counterparty": "(?i)tea|bakery"}
]
```

The first rule that fits decides. An entry that fits no rule is `unsure`. Do not guess: leave it `unsure` until you know.

| Key | Fits When |
|---|---|
| `owner` | Required. The owner this rule gives |
| `id`, `institution`, `account`, `kind`, `currency` | The entry has exactly this value |
| `counterparty` | This regular expression is found in the counterparty |
| `min`, `max` | The amount is within these bounds |

A rule with another key or another owner stops `money show` with a message. Without the file every entry is `unsure`.

## Every Day, And In The Panel

Add one entry to `"sources"` in `config.json`. Once a day it runs `money sync`, and it reports the payments that fall due within `days` (default 7) so they reach your lists. Balances and spending are never reported to the model.

```json
{"id": "money", "use": "money", "title": "Payments due", "days": 7}
```

The panel has a tab 钱 that shows what falls due, the last known balances, this month by kind and the largest spending, for one owner or for all. Two optional files in `<your folder>/money/` feed it. You or an agent keep them by hand.

`upcoming.json` lists what you have to pay. With `"every": "month"` an entry returns each month on the day of its `due`. Without it the entry is shown from 45 days before until a week after its day.

```json
[
  {"what": "Rent", "due": "2030-02-01", "every": "month", "amount": 900, "currency": "USD", "owner": "personal"},
  {"what": "Car insurance", "due": "2030-03-15"}
]
```

`accounts.json` gives an institution a display name. Other keys are yours to use, such as notes on what is still missing.

```json
{"accounts": [{"id": "venmo", "name": "Venmo"}]}
```

## Read Straight From The Source

Notices miss a lot. `money pull` asks the places that hold the money instead. What it reads is `<your folder>/money/pull.json`:

```json
{
  "etherscan": "cv://explorer/api_key",
  "wallets": [
    {"id": "main-eth", "name": "Main wallet", "institution": "metamask", "chain": "ethereum", "address": "0x..."},
    {"id": "card", "name": "Card", "institution": "etherfi", "kind": "etherfi", "chain": "optimism", "address": "0x..."}
  ],
  "exchanges": [{"id": "binance", "via": "my-server"}, {"id": "okx"}],
  "plaid": {"env": "production", "client_id": "cv://plaid/client_id", "secret": "cv://plaid/secret"}
}
```

| Part | What It Reads |
|---|---|
| `wallets` | By address from public nodes, no key. EVM chains (`ethereum`, `arbitrum`, `optimism`, `base`, `bsc`, `polygon`, `linea`, `xlayer`): the native coin and USDC, USDT, WETH, weETH where known. With `etherscan` set, also their movements on the chains a free Etherscan key covers. `bitcoin`, `solana`, `aptos`, `sui`: the balance |
| `"kind": "etherfi"` | An ether.fi Cash account on OP Mainnet: collateral and debt from its debt manager, and every card payment from its Spend events. A payment has an amount in USD and no shop name |
| `exchanges` | Binance, OKX, Bitget, Bybit, Kraken, Gate, HTX, Coinbase, Gemini: balances, deposits and withdrawals |
| `plaid` | Every bank linked with `money plaid-link`: balances, new transactions, and holdings of investment accounts |

Never give a seed phrase or a private key. An address is all a wallet needs.

Strangers send crumbs to a wallet from addresses that copy the first and last characters of one you paid, hoping you copy the wrong one later. An incoming crumb, or any payment from such a look alike, is kept in `<your folder>/money/junk.jsonl` and never reaches the ledger. Tokens off the list above are never read, since they have no fair price. A payment out to such a look alike is flagged at once: `pull` says so, the panel shows it in red at the top of the tab, and the daily source reports it.

### Exchange Keys

Make one key per exchange and tick only reading. The keys live in credvault as `money-<id>` with `api_key`, `api_secret` and, for OKX and Bitget, `passphrase`. `keys` in an entry names another record.

Before anything else, `pull` asks the exchange what the key may do. A key that may also trade, withdraw or move funds is refused and nothing else is asked with it. Gate has no way to report this. Its key is used only to read, and the panel says its rights could not be checked: tick only reading when you make it. `pull` never sends an order or a withdrawal to any exchange. Coinbase needs a key with an ECDSA private key.

`host` replaces the exchange's API address, for an account that belongs to another site of the same exchange, such as `eea.okx.com` or `us.okx.com` for OKX. `via` names an SSH host. The connection then leaves from that machine, for exchanges that refuse your country. The tunnel carries encrypted bytes only, so the keys stay here. Bind the key to that machine's address.

### Plaid

1. Make a Plaid team and save its `client_id` and `secret` in credvault. Write their references in `"plaid"`.
2. Run `money plaid-link`. A page opens that only this computer can reach. Pick a bank in Plaid's window and log in there.
3. The access token goes straight into credvault. `money/plaid.json` keeps the bank's name, the item id and the reference.

`--sandbox` uses Plaid's test environment, with `sandbox_secret` when it is set. Plaid counts positive amounts as money out. Transactions Plaid changes or removes later are not changed in the ledger.

### When A Source Stops Answering

Each run writes `<your folder>/money/pull-state.json`: when each source last worked and its last error. When Bybit, Kraken or HTX says when a key expires, the key is listed with the payments due from 7 days before that day. A source that failed, or has not worked for 36 hours, marks its balances in the panel as old. One that is still waiting for a key shows as waiting. An account that disappears gets a balance of 0.

## Add A Parser

1. Run `money sync` and look at the subjects that were not recognised. For a new institution, read a few of its notices.
2. In `money/mail.py`, write a function `(headers, text)` that returns a list of `entry(...)`. `headers` has `subject` and `date`. Register it with `@parser(name, sender domain, ignore)`.
3. Match the subject and the sentence with the amount. Return `[]` for everything else. A wrong entry is worse than a missing one.
4. Put subjects that never carry a movement in `ignore`. Leave the others out, so that they are reported.
5. Add a made up notice to `tests/test_money.py`.
6. Run `money sync --days 90`. Mail that was refused before is tried again.

## Limits

- A movement without a notice is not in the ledger. Totals are what the notices show, not what you spent.
- When an institution rewords a notice, it shows up as not recognised until the parser is changed.
- The same movement can appear at both ends, such as a withdrawal from one place and a deposit at another. Transfers are kept apart from spending for that reason.
- Several accounts at one institution look the same when the notices show no account.
- The sender address is checked, not the signature of the mail. Gmail filters most forgeries.
- Only Gmail is read. Spam and trash are left out.
