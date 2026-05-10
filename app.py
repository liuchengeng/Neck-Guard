from __future__ import annotations

import logging

from runtime.app_controller import AppController
from utils.single_instance import SingleInstanceGuard


def main() -> None:
    instance_guard = SingleInstanceGuard()
    if not instance_guard.acquire():
        instance_guard.notify_already_running()
        return

    controller = AppController()
    try:
        controller.run()
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Interrupted by user")
    finally:
        controller.stop()
        instance_guard.release()


if __name__ == "__main__":
    main()
