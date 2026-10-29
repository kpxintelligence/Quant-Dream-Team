#!/usr/bin/env bash
# Interactive credentials stay in process memory; never pass secrets in argv.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 - "${REPO_ROOT}" <<'PY'
from pathlib import Path
import getpass
import sys
sys.path.insert(0,sys.argv[1])
from quant_core.state import Journal, SafetyError, atomic_json, atomic_text, file_lock, read_json, state_dir
sys.stdin=open('/dev/tty')
root=state_dir()
exchange=(input('Exchange [binance]: ').strip() or 'binance').lower()
if exchange not in {'binance','okx','bybit','bitget','gate','kucoin'}: raise SystemExit('Unsupported exchange')
def clean(value):
    value=value.strip()
    if any(c in value for c in '\r\n\0"$`\\'): raise SystemExit('Invalid secret characters')
    return value
print('เว้นว่างเพื่อเก็บค่าเดิม คีย์ Alpha ต้องแยกบัญชีจาก Yield')
ykey=clean(getpass.getpass('Yield key: '));ysecret=clean(getpass.getpass('Yield secret: '))
ypassword=clean(getpass.getpass('Yield API passphrase (OKX/Bitget/KuCoin): ')) if exchange in {'okx','bitget','kucoin'} else ''
akey=clean(getpass.getpass('Alpha key (optional): '));asecret=clean(getpass.getpass('Alpha secret (optional): '))
apassword=clean(getpass.getpass('Alpha API passphrase: ')) if akey and exchange in {'okx','bitget','kucoin'} else ''
mode=input('Yield mode: 1 = Dry-run, 2 = Live [1]: ').strip() or '1'
if mode not in {'1','2'}: raise SystemExit('Invalid mode')
with file_lock('broker-credentials',root):
    with Journal(root).db() as db:
        if db.execute("SELECT 1 FROM holds UNION ALL SELECT 1 FROM jobs WHERE status IN ('queued','running','needs_reconciliation','awaiting_fills') LIMIT 1").fetchone(): raise SystemExit('Reconcile active jobs before changing credentials')
    mapping=read_json(root/'exchange_credentials.json');saved=mapping.get(exchange,{})
    for field,value in [('api_key',ykey),('api_secret',ysecret),('password',ypassword)]:
        if value:saved[field]=value
    if bool(saved.get('api_key'))!=bool(saved.get('api_secret')): raise SystemExit('Both Yield key and secret are required')
    if saved.get('api_key') and exchange in {'okx','bitget','kucoin'} and not saved.get('password'): raise SystemExit('API passphrase is required')
    if bool(akey)!=bool(asecret): raise SystemExit('Both Alpha key and secret are required')
    if akey and akey==saved.get('api_key'): raise SystemExit('Use independent accounts/keys for Alpha and Yield')
    if akey and exchange in {'okx','bitget','kucoin'} and not apassword: raise SystemExit('Alpha API passphrase is required')
    values={};path=root/'.broker_secrets.env'
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith('export ') and '=' in line:
                k,v=line[7:].split('=',1);values[k.strip()]=v.strip().strip('"')
    values.update(BROKER_EXCHANGE=exchange,YIELD_API_KEY=saved.get('api_key',''),YIELD_API_SECRET=saved.get('api_secret',''))
    if akey:
        values.update(ALPHA_EXCHANGE=exchange,ALPHA_API_KEY=akey,ALPHA_API_SECRET=asecret,ALPHA_PASSPHRASE=apassword)
        cfgpath=Path.home()/'freqtrade-alpha/user_data/config.json'
        if cfgpath.exists():
            with file_lock(str(cfgpath),root):
                cfg=read_json(cfgpath);cfg.setdefault('exchange',{}).update(name=exchange,key=akey,secret=asecret,password=apassword);atomic_json(cfgpath,cfg)
    if saved:mapping[exchange]=saved
    atomic_json(root/'exchange_credentials.json',mapping)
    atomic_text(path,''.join(f'export {key}="{clean(value)}"\n' for key,value in values.items()))
    cfgpath=root/'signals/yield_vault_target.json'
    with file_lock(str(cfgpath),root):
        cfg=read_json(cfgpath) or {'symbol_spot':'BTC/USDT','symbol_perp':'BTC/USDT:USDT','total_notional_usdt':1000,'twap_slices':5,'interval_sec':10,'action':'open'}
        cfg.update(exchange=exchange,dry_run=mode!='2');atomic_json(cfgpath,cfg)
print('บันทึกแล้ว ไม่มีการส่งคำสั่งซื้อขาย; Alpha เปลี่ยนคีย์เมื่อ restart Freqtrade')
PY
