"""Wallets read by address from public nodes, and the ether.fi card account. No key or seed is ever asked for.

EVM chains: the native coin and a few well known tokens, by `eth_call`. Movements of those tokens come from the
Etherscan interface on the chains its free key covers, when `etherscan` names a key. Bitcoin, Solana, Aptos and Sui:
the balance from a public node. Every reader returns (balances, entries, cursor).
"""
import datetime as dt, json, time

from money import net

send = net.send
RPC = {'ethereum': 'ethereum-rpc.publicnode.com', 'arbitrum': 'arb1.arbitrum.io/rpc', 'optimism': 'mainnet.optimism.io', 'base': 'mainnet.base.org',
       'bsc': 'bsc-dataseed.bnbchain.org', 'polygon': 'polygon-bor-rpc.publicnode.com', 'linea': 'rpc.linea.build', 'xlayer': 'rpc.xlayer.tech'}
NATIVE = {'bsc': 'BNB', 'polygon': 'POL', 'xlayer': 'OKB'}
SCAN = {'ethereum': 1, 'arbitrum': 42161, 'polygon': 137, 'linea': 59144}      # chains the free Etherscan key reads
TOKENS = {
    'ethereum': {'USDC': '0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48', 'USDT': '0xdAC17F958D2ee523a2206206994597C13D831ec7',
                 'WETH': '0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2', 'weETH': '0xCd5fE23C85820F7B72D0926FC9b05b43E359b7ee'},
    'arbitrum': {'USDC': '0xaf88d065e77c8cC2239327C5EDb3A432268e5831', 'USDT': '0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9', 'weETH': '0x35751007a407ca6FEFfE80b3cB397736D2cf4dbe'},
    'optimism': {'USDC': '0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85', 'USDT': '0x94b008aA00579c1307B0EF2c499aD98a8ce58e58', 'weETH': '0x5A7fACB970D094B6C7FF1df0eA68D99E6e73CBFF'},
    'base': {'USDC': '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913', 'weETH': '0x04C0599Ae5A44757c0af6F9eC3b93da8976c150A'},
    'bsc': {'USDC': '0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d', 'USDT': '0x55d398326f99059fF775485246999027B3197955'},
    'polygon': {'USDC': '0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359', 'USDT': '0xc2132D05D31c914a87C6611C10748AEb04B58e8F'},
    'linea': {'USDC': '0x176211869cA2b568f2A7D4EE941E073a821EE1ff'},
    'xlayer': {'USDT': '0x1E4a5963aBFD975d8c9021ce480b42188849D41d'},
}
SOL_MINTS = {'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v': 'USDC', 'Es9vMFrzaCERmJfrF8H2UVEiMS6s9FrR8z4xK3iW3bU4': 'USDT'}


def rpc(host, method, params):
    name, _, path = host.partition('/')
    status, got = send('POST', name, '/' + path, {'Content-Type': 'application/json'}, json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}))
    if status >= 400 or not isinstance(got, dict) or 'error' in got: raise RuntimeError(f'{name} {method}：{str(got)[:160]}')
    return got['result']


def word(x): return x[2:].lower().rjust(64, '0') if x.startswith('0x') else x.rjust(64, '0')
def call(chain, to, data): return int(rpc(RPC[chain], 'eth_call', [{'to': to, 'data': data}, 'latest']) or '0x0', 16)


def evm(w, keys):
    chain, a = w['chain'], w['address']; out = [(chain, NATIVE.get(chain, 'ETH'), int(rpc(RPC[chain], 'eth_getBalance', [a, 'latest']), 16) / 1e18)]
    for sym, token in TOKENS.get(chain, {}).items():
        raw = call(chain, token, '0x70a08231' + word(a))
        out.append((chain, sym, raw / 10 ** call(chain, token, '0x313ce567') if raw else 0.0))
    return out, list(scan(w, keys.get('etherscan'))) if chain in SCAN and keys.get('etherscan') else [], None


DUST = {'USDC': 0.1, 'USDT': 0.1, 'ETH': 0.0005, 'WETH': 0.0005, 'weETH': 0.0005, 'BNB': 0.0002, 'POL': 0.5, 'OKB': 0.002}


def scan(w, key):
    """Movements of the native coin and the listed tokens, newest 500 of each kind. Tokens off the list are never read:
    they have no fair price. An incoming crumb, or a payment from an address that copies the start and end of one this
    wallet paid earlier, is address poisoning: it is marked `junk` and kept out of the ledger. A payment out to an
    address that copies the start and end of one this wallet dealt with earlier is marked `alert`: money may have gone
    to a forger. The older of two look alikes is taken as the real one, since a forger can only copy what is already there."""
    rows = list(_scan(w, key))
    look = lambda a, b: a != b and a[2:6] == b[2:6] and a[-4:] == b[-4:]
    first = {}
    for e in rows: first[e['_other']] = min(first.get(e['_other'], e['at']), e['at'])
    older = lambda o, pool: any(look(o, k) and first[k] < first[o] for k in pool)
    paid = {e['_other'] for e in rows if e['kind'] == 'transfer_out'}
    for e in rows:
        if e['kind'] == 'transfer_in' and (older(e['_other'], paid) or e['amount'] < DUST.get(e['currency'], 0)): e['junk'] = True
    known = paid | {e['_other'] for e in rows if e['kind'] == 'transfer_in' and not e.get('junk')}
    for e in rows:
        o = e.pop('_other')
        if e['kind'] == 'transfer_out' and older(o, known): e['alert'] = True
        yield e


def _scan(w, key):
    chain, a = w['chain'], w['address'].lower(); mine = {v.lower(): k for k, v in TOKENS.get(chain, {}).items()}
    for action in ('txlist', 'tokentx'):
        q = f"chainid={SCAN[chain]}&module=account&action={action}&address={a}&page=1&offset=500&sort=desc&apikey={key}"
        time.sleep(0.4)      # the free key allows 3 questions a second
        status, got = send('GET', 'api.etherscan.io', '/v2/api?' + q)
        rows = got.get('result') if isinstance(got, dict) else None
        if not isinstance(rows, list): raise RuntimeError(f'etherscan {action}：{str(got)[:120] if status < 500 else status}')
        for t in rows:
            if action == 'txlist' and (t.get('isError') == '1' or not int(t['value'])): continue
            sym = NATIVE.get(chain, 'ETH') if action == 'txlist' else mine.get(t['contractAddress'].lower())
            if not sym or a not in (t['from'].lower(), t['to'].lower()): continue
            out = t['from'].lower() == a; other = t['to'] if out else t['from']
            amount = int(t['value']) / 10 ** int(t.get('tokenDecimal') or 18)
            if not amount: continue      # zero transfers are spam
            ref = f"chain-{chain}-{t['hash']}-{t.get('logIndex', 'tx')}-{a[-6:]}"
            yield {'id': ref, 'at': dt.datetime.fromtimestamp(int(t['timeStamp'])).isoformat(), 'institution': w['institution'], 'account': w['id'],
                   'kind': 'transfer_out' if out else 'transfer_in', 'amount': amount, 'currency': sym, 'counterparty': f'address ending {other[-4:]}',
                   'memo': chain, 'source': f"chain:{w['id']}", 'ref': ref, '_other': other.lower()}


def bitcoin(w, keys):
    status, got = send('GET', 'mempool.space', f"/api/address/{w['address']}")
    if status >= 400: raise RuntimeError(f'mempool.space：{status}')
    s = [got[k] for k in ('chain_stats', 'mempool_stats')]
    return [('bitcoin', 'BTC', sum(x['funded_txo_sum'] - x['spent_txo_sum'] for x in s) / 1e8)], [], None


def solana(w, keys):
    host = 'api.mainnet-beta.solana.com/'
    out = [('solana', 'SOL', rpc(host, 'getBalance', [w['address']])['value'] / 1e9)]
    for acct in rpc(host, 'getTokenAccountsByOwner', [w['address'], {'programId': 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'}, {'encoding': 'jsonParsed'}])['value']:
        info = acct['account']['data']['parsed']['info']
        if info['mint'] in SOL_MINTS: out.append(('solana', SOL_MINTS[info['mint']], float(info['tokenAmount']['uiAmount'] or 0)))
    return out, [], None


def aptos(w, keys):
    status, got = send('GET', 'api.mainnet.aptoslabs.com', f"/v1/accounts/{w['address']}/balance/0x1::aptos_coin::AptosCoin")
    if status == 404: return [('aptos', 'APT', 0.0)], [], None
    if status >= 400: raise RuntimeError(f'aptos：{status} {str(got)[:100]}')
    return [('aptos', 'APT', int(got) / 1e8)], [], None


def sui(w, keys):
    q = '{ address(address: "%s") { balances { nodes { coinType { repr } totalBalance } } } }' % w['address']
    status, got = send('POST', 'graphql.mainnet.sui.io', '/graphql', {'Content-Type': 'application/json'}, json.dumps({'query': q}))
    if status >= 400 or not isinstance(got, dict) or got.get('errors'): raise RuntimeError(f'sui：{str(got)[:160]}')
    out = []
    for b in ((got['data'].get('address') or {}).get('balances') or {}).get('nodes', []):
        kind = b['coinType']['repr']; meta = {}
        if not kind.endswith('::sui::SUI'):
            _, m = send('POST', 'graphql.mainnet.sui.io', '/graphql', {'Content-Type': 'application/json'},
                        json.dumps({'query': '{ coinMetadata(coinType: "%s") { symbol decimals } }' % kind}))
            meta = ((m or {}).get('data') or {}).get('coinMetadata') or {} if isinstance(m, dict) else {}
        out.append(('sui', meta.get('symbol') or kind.split('::')[-1], int(b['totalBalance']) / 10 ** int(meta.get('decimals') or 9)))
    return out, [], None


# ---- ether.fi Cash: an account on OP Mainnet. Collateral and debt from its debt manager; card payments from its Spend events ----
ETHERFI = {'debt': '0x01f8cdfb1694ea8fe4ed6c38a0fd78d1188e03f4', 'events': '0x380b2e96799405be6e3d965f4044099891881acb'}
SPEND = '0x244f4cc0665ad7ee4709aa59b30d3ea581cecde1b0430a3f23a5dc609d4890fc'      # Spend(address,bytes32,uint8,address[],uint256[],uint256[],uint256,uint8)
ACCOUNT_DATA, SPAN = '0x5d78650e', 10000      # getAccountData(address); blocks per log question


def etherfi(w, keys, cursor=None):
    safe = w['address']; c = w.get('contracts', {}); debt = c.get('debt', ETHERFI['debt'])
    raw = rpc(RPC['optimism'], 'eth_call', [{'to': debt, 'data': w.get('account_data', ACCOUNT_DATA) + word(safe)}, 'latest'])[2:]
    words = [int(raw[i:i + 64], 16) for i in range(0, len(raw), 64)]
    if len(words) < 2: raise RuntimeError('ether.fi 的账户数据读不出来')
    balances = [('collateral', 'USD', words[0] / 1e6), ('debt', 'USD', words[1] / 1e6)]
    head = int(rpc(RPC['optimism'], 'eth_blockNumber', []), 16)
    start = int(cursor) + 1 if cursor else head - int(w.get('days', 90)) * 43200
    entries, now = [], int(rpc(RPC['optimism'], 'eth_getBlockByNumber', [hex(head), False])['timestamp'], 16)
    for lo in range(start, head + 1, SPAN):
        for log in rpc(RPC['optimism'], 'eth_getLogs', [{'address': c.get('events', ETHERFI['events']), 'fromBlock': hex(lo), 'toBlock': hex(min(lo + SPAN - 1, head)),
                                                          'topics': [w.get('spend_topic', SPEND), '0x' + word(safe)]}]):
            d = log['data'][2:]; total = int(d[3 * 64:4 * 64], 16) / 1e6
            at = now - (head - int(log['blockNumber'], 16)) * 2      # OP Mainnet makes one block every 2 seconds
            ref = f"chain-optimism-{log['transactionHash']}-{int(log['logIndex'], 16)}"
            entries.append({'id': ref, 'at': dt.datetime.fromtimestamp(at).isoformat(), 'institution': w['institution'], 'account': 'card', 'kind': 'spend',
                            'amount': total, 'currency': 'USD', 'counterparty': '', 'memo': 'card payment, read from the chain', 'source': f"chain:{w['id']}", 'ref': ref})
    return balances, [e for e in entries if e['amount'] > 0], head


READERS = {'bitcoin': bitcoin, 'solana': solana, 'aptos': aptos, 'sui': sui}


def read(w, keys, cursor=None):
    if w.get('kind') == 'etherfi': return etherfi(w, keys, cursor)
    if w['chain'] in READERS: return READERS[w['chain']](w, keys)
    if w['chain'] not in RPC: raise RuntimeError(f"不认识的链 {w['chain']}")
    return evm(w, keys)
