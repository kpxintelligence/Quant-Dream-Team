"""Adapt the pinned upstream API to isolated bridge networking on Linux/macOS.

Keep this small and fail the build when upstream changes the expected surface.
The upstream API otherwise starts client containers with host networking.
"""
from pathlib import Path

path = Path('/hummingbot-api/services/docker_service.py')
source = path.read_text()
changes = {
    'network_mode="host",': 'network=os.environ["QDT_BOT_NETWORK"],',
    "client_config['mqtt_bridge'] = mqtt_bridge": (
        "mqtt_bridge['mqtt_host'] = 'emqx'\n"
        "        mqtt_bridge['mqtt_port'] = 1883\n"
        "        mqtt_bridge['mqtt_autostart'] = True\n"
        "        client_config['mqtt_bridge'] = mqtt_bridge"
    ),
    "gateway_section['gateway_use_ssl'] = True": (
        "gateway_section['gateway_use_ssl'] = True\n"
        "            gateway_section['gateway_api_host'] = 'gateway'"
    ),
    'volumes = {\n': (
        'volumes = {\n'
        '            os.environ["QDT_STATE_PATH"]: {"bind": "/qdt-state", "mode": "ro"},\n'
    ),
}
for before, after in changes.items():
    if source.count(before) != 1:
        raise RuntimeError('Pinned Hummingbot API runtime changed; review bridge patch')
    source = source.replace(before, after)
path.write_text(source)
