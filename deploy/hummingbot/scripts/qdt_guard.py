"""A mounted, expiring lease links independent bot containers to the dashboard.

Stops are best effort: they cannot guarantee cancellation during an exchange outage.
"""
import time
from hummingbot.client.hummingbot_application import HummingbotApplication
from hummingbot.remote_iface.mqtt import ETopicPublisher
from scripts.qdt_lease import LeaseReader

_lease = LeaseReader()


def report_state(publisher, state):
    if publisher:
        publisher({'qdt-lifecycle': {'performance': {}, 'custom_info': {
            'qdt_state': state, 'qdt_updated_at': time.time(),
        }}})


def check(strategy):
    if getattr(strategy, '_qdt_stopped', False):
        return False
    valid, reason = _lease.status()
    if not valid:
        strategy._qdt_stopped = True
        strategy._is_stop_triggered = True
        for controller in getattr(strategy, 'controllers', {}).values():
            controller.stop()
        report_state(strategy._pub, 'stop_requested')
        strategy.logger().warning('QDT guard requesting stop and cancellation: %s', reason)
        HummingbotApplication.main_application().stop()
    elif strategy._pub is None and HummingbotApplication.main_application()._mqtt is not None:
        # Headless startup can start the strategy before the MQTT bridge exists.
        strategy.mqtt_enabled = True
        strategy._pub = ETopicPublisher('performance', use_bot_prefix=True)
    return valid


class GuardedTicks:
    """Check the lease even while a connector is still warming up."""
    def tick(self, timestamp):
        if check(self):
            super().tick(timestamp)
