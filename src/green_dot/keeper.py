"""Background worker that maintains user active status and power state."""

from __future__ import annotations

from collections.abc import Callable
import logging
import threading

from . import config, win32_api

logger = logging.getLogger(__name__)


class ActivityKeeper:
    """Monitors OS idle time and performs non-intrusive mouse jiggles."""

    def __init__(
        self,
        *,
        action_interval_sec: float = config.ACTION_INTERVAL_SEC,
        idle_threshold_sec: float = config.IDLE_THRESHOLD_SEC,
        min_wait_sec: float = config.MIN_WAIT_SEC,
        jiggle_delay_sec: float = config.JIGGLE_DELAY_SEC,
        prevent_sleep: bool = config.DEFAULT_PREVENT_SLEEP,
        get_idle_seconds_fn: Callable[[], float] = win32_api.get_idle_seconds,
        is_mouse_button_pressed_fn: Callable[[], bool] = win32_api.is_mouse_button_pressed,
        jiggle_mouse_fn: Callable[[float], bool] = win32_api.jiggle_mouse,
        set_prevent_sleep_fn: Callable[[bool], bool] = win32_api.set_prevent_sleep,
    ) -> None:
        self._action_interval_sec = action_interval_sec
        self._idle_threshold_sec = idle_threshold_sec
        self._min_wait_sec = min_wait_sec
        self._jiggle_delay_sec = jiggle_delay_sec

        self._get_idle_seconds = get_idle_seconds_fn
        self._is_mouse_button_pressed = is_mouse_button_pressed_fn
        self._jiggle_mouse = jiggle_mouse_fn
        self._set_prevent_sleep = set_prevent_sleep_fn

        self._lock = threading.Lock()
        self._paused = False
        self._prevent_sleep = prevent_sleep

        self._stop_event = threading.Event()
        self._wakeup_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._applied_power_state: bool | None = None
        self._jiggle_failed_logged = False

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def prevent_sleep(self) -> bool:
        with self._lock:
            return self._prevent_sleep

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._wakeup_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="GreenDotWorker",
            daemon=False,
        )
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_event.set()
        self._wakeup_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            if self._paused == paused:
                return
            self._paused = paused
        self._wakeup_event.set()

    def toggle_paused(self) -> bool:
        with self._lock:
            self._paused = not self._paused
            new_state = self._paused
        self._wakeup_event.set()
        return new_state

    def set_prevent_sleep(self, enabled: bool) -> None:
        with self._lock:
            if self._prevent_sleep == enabled:
                return
            self._prevent_sleep = enabled
        self._wakeup_event.set()

    def toggle_prevent_sleep(self) -> bool:
        with self._lock:
            self._prevent_sleep = not self._prevent_sleep
            new_state = self._prevent_sleep
        self._wakeup_event.set()
        return new_state

    def _sync_power_state(self, desired_enabled: bool) -> None:
        if self._applied_power_state is desired_enabled:
            return
        if self._set_prevent_sleep(desired_enabled):
            self._applied_power_state = desired_enabled

    def step_once(self) -> float:
        """Evaluate idle state once, perform jiggle if needed, and return next wait seconds."""
        idle_sec = self._get_idle_seconds()
        if idle_sec < self._idle_threshold_sec:
            return max(self._min_wait_sec, self._action_interval_sec - idle_sec)

        if self._is_mouse_button_pressed():
            return self._min_wait_sec

        ok = self._jiggle_mouse(self._jiggle_delay_sec)
        if ok:
            self._jiggle_failed_logged = False
        elif not self._jiggle_failed_logged:
            logger.warning("SendInput did not deliver mouse move (e.g. lock screen or UAC).")
            self._jiggle_failed_logged = True

        return self._action_interval_sec

    def _run(self) -> None:
        try:
            while not self._stop_event.is_set():
                self._wakeup_event.clear()

                with self._lock:
                    paused = self._paused
                    prevent_sleep = self._prevent_sleep

                if paused:
                    self._sync_power_state(False)
                    self._wakeup_event.wait()
                    continue

                self._sync_power_state(prevent_sleep)
                wait_sec = self.step_once()
                self._wakeup_event.wait(timeout=wait_sec)
        except Exception:
            logger.exception("Unexpected error in ActivityKeeper worker loop")
        finally:
            try:
                self._set_prevent_sleep(False)
                self._applied_power_state = False
            except Exception:
                logger.exception("Failed to reset thread execution state on shutdown")
