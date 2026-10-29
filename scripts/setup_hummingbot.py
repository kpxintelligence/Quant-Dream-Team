#!/usr/bin/env python3
"""Install the pinned Hummingbot stack. Starts services, never trading strategies."""
import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def private_json(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')
    path.chmod(0o600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=Path.home() / 'hummingbot-stack')
    parser.add_argument('--state', type=Path, default=Path(os.environ.get('QUANT_STATE_DIR', Path.home() / '.vibe-trading')))
    parser.add_argument('--port', type=int, default=8090)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('port must be between 1024 and 65535')
    os.umask(0o077)
    dest, state = args.directory.resolve(), args.state.resolve()
    for path in (dest, state):
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    (state / 'hummingbot-guard').mkdir(exist_ok=True, mode=0o700)
    if any(c in str(dest) + str(state) for c in '\n\r$#'):
        parser.error('Use paths without newline, $, or #')
    run('docker', 'info', '--format', '{{.ServerVersion}}')
    run('docker', 'compose', 'version')
    images = json.loads((ROOT / 'deploy/hummingbot/images.json').read_text())
    for name in ('api', 'client', 'gateway'):
        run('docker', 'pull', images[name])
    config_path = dest / 'installation.json'
    config = json.loads(config_path.read_text()) if config_path.exists() else {
        name: secrets.token_hex(24) for name in (
            'PASSWORD', 'CONFIG_PASSWORD', 'DB_PASSWORD', 'BROKER_PASSWORD', 'BROKER_DASHBOARD_PASSWORD'
        )
    }
    private_json(config_path, config)
    for name in ('Dockerfile', '.dockerignore', 'patch_runtime.py', 'compose.yaml', 'acl.conf', 'bootstrap.py', 'images.json'):
        shutil.copy2(ROOT / 'deploy/hummingbot' / name, dest / name)
    env = {**config, 'USERNAME': 'qdt', 'BROKER_USERNAME': 'qdt',
           'API_IMAGE': images['api'], 'POSTGRES_IMAGE': images['postgres'], 'EMQX_IMAGE': images['emqx'],
           'INSTALL_ROOT': str(dest), 'STATE_PATH': str(state),
           'API_PORT': str(args.port), 'DEBUG_MODE': 'false'}
    (dest / '.env').write_text('\n'.join(f'{k}={v}' for k, v in env.items()) + '\n')
    (dest / '.env').chmod(0o600)
    (dest / 'auth-bootstrap.csv').write_text('user_id,password,is_superuser\nqdt,' + config['BROKER_PASSWORD'] + ',false\n')
    (dest / 'auth-bootstrap.csv').chmod(0o600)
    if not (dest / 'bots').exists():
        container = run('docker', 'create', images['api'], capture_output=True, text=True).stdout.strip()
        try:
            run('docker', 'cp', container + ':/hummingbot-api/bots', dest / 'bots')
        finally:
            run('docker', 'rm', container, stdout=subprocess.DEVNULL)
    (dest / 'bots/scripts').mkdir(parents=True, exist_ok=True)
    for script in (ROOT / 'deploy/hummingbot/scripts').glob('*.py'):
        shutil.copy2(script, dest / 'bots/scripts' / script.name)
    run('docker', 'run', '--rm', '--entrypoint', 'python',
        '-v', f'{dest}/bots:/hummingbot-api/bots',
        '-v', f'{dest}/bootstrap.py:/tmp/qdt-bootstrap.py:ro', images['api'], '/tmp/qdt-bootstrap.py')
    run('docker', 'compose', 'up', '-d', '--build', cwd=dest)
    url = f'http://127.0.0.1:{args.port}'
    auth = base64.b64encode(('qdt:' + config['PASSWORD']).encode()).decode()
    for attempt in range(45):
        try:
            with urlopen(Request(url + '/bot-orchestration/mqtt', headers={'Authorization': 'Basic ' + auth}), timeout=3) as response:
                data = json.load(response)
            if data.get('data', {}).get('mqtt_connected'):
                break
        except Exception:
            pass
        time.sleep(2)
    else:
        raise SystemExit('API/MQTT not ready. Inspect docker compose logs in the installation directory. No bots were started.')
    # Verification files are encrypted, never plaintext credentials. Preserve existing profiles.
    master = dest / 'bots/credentials/master_account/.password_verification'
    for account in ('qdt-paper', 'qdt-live'):
        verification = dest / 'bots/credentials' / account / '.password_verification'
        if master.exists() and not verification.exists():
            shutil.copy2(master, verification)
    settings_path = state / 'hummingbot_connection.json'
    settings = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    settings.update(url=url, username='qdt', password=config['PASSWORD'], images=images,
                    install_dir=str(dest))
    settings.setdefault('live_enabled', False)
    settings.setdefault('live_budget_quote', 0)
    private_json(settings_path, settings)
    print(f'Hummingbot API + database + MQTT ready: {url}')
    print('No trading bot started. Gateway can be started from the Hummingbot Dashboard tab.')


if __name__ == '__main__':
    main()
