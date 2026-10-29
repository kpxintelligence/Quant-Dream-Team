"""Use upstream V2 lifecycle/drawdown controls with the QDT lease guard."""
from scripts import qdt_guard, v2_with_controllers
import time


class QDTControllersConfig(v2_with_controllers.V2WithControllersConfig):
    script_file_name: str = 'qdt_controllers.py'


class QDTControllers(qdt_guard.GuardedTicks, v2_with_controllers.V2WithControllers):
    def on_tick(self):
        if qdt_guard.check(self):
            super().on_tick()

    def get_controller_report(self, controller_id):
        report = super().get_controller_report(controller_id)
        report.setdefault('custom_info', {}).update(qdt_state='running', qdt_updated_at=time.time())
        return report

    async def on_stop(self):
        publisher = self._pub
        await super().on_stop()
        qdt_guard.report_state(publisher, 'stopped')
