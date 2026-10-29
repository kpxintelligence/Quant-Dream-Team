"""Run once in the pinned API image; no exchange/wallet credentials are created."""
from pathlib import Path
import shutil
from hummingbot.client.config.client_config_map import ClientConfigMap
from hummingbot.client.config.config_helpers import ClientConfigAdapter, TEMPLATE_PATH, save_to_yml

root = Path('/hummingbot-api/bots')
for account in ('master_account', 'qdt-paper', 'qdt-live'):
    dest = root / 'credentials' / account
    (dest / 'connectors').mkdir(parents=True, exist_ok=True)
    path = dest / 'conf_client.yml'
    if not path.exists():
        config = ClientConfigMap()
        config.mqtt_bridge.mqtt_host = 'emqx'
        config.mqtt_bridge.mqtt_autostart = True
        config.gateway.gateway_api_host = 'gateway'
        config.gateway.gateway_use_ssl = True
        # A paper balance is fictional. Live credentials profiles get no funding.
        config.paper_trade.paper_trade_account_balance = {
            'USDT': 1000, 'USDC': 1000, 'BTC': 0.01, 'ETH': 0.5, 'SOL': 5
        }
        save_to_yml(path, ClientConfigAdapter(config))
    fees = dest / 'conf_fee_overrides.yml'
    if not fees.exists():
        fees.write_text('{}\n')
    logs = dest / 'hummingbot_logs.yml'
    if not logs.exists():
        shutil.copy2(Path(TEMPLATE_PATH) / 'hummingbot_logs_TEMPLATE.yml', logs)
