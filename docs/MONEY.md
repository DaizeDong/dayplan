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

- It does not log in to a bank or an exchange.
- It does not know a balance unless a notice states one.
- It does not convert currencies or add two of them together.
- It sends nothing. The only connection is to Gmail, read only. No mail is marked as read.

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
| `amount` | Positive number |
| `currency` | As in the notice |
| `counterparty` | Who was paid, or who paid |
| `memo` | A few words of detail |
| `source` | `mail:<parser name>` |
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
