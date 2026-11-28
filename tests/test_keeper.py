"""Unit tests for ActivityKeeper and Win32 wraparound helpers."""

from __future__ import annotations

import threading
import time

from green_dot.keeper import ActivityKeeper
from green_dot.win32_api import calc_elapsed_ms


def test_calc_elapsed_ms_wraparound() -> None:
    assert calc_elapsed_ms(0x00000100, 0xFFFFFF00) == 512
    assert calc_elapsed_ms(10_000, 2_500) == 7_500
    assert calc_elapsed_ms(0x1_0000_0100, 0xFFFFFF00) == 512


def test_step_once_skips_when_below_idle_threshold() -> None:
    jiggled: list[float] = []
    keeper = ActivityKeeper(
        action_interval_sec=60.0,
        idle_threshold_sec=55.0,
        min_wait_sec=5.0,
        get_idle_seconds_fn=lambda: 20.0,
        is_mouse_button_pressed_fn=lambda: False,
        jiggle_mouse_fn=lambda d: (jiggled.append(d), True)[1],
        set_prevent_sleep_fn=lambda _e: True,
    )

    wait_sec = keeper.step_once()
    assert jiggled == []
    assert wait_sec == 40.0


def test_step_once_respects_min_wait_when_just_below_threshold() -> None:
    jiggled: list[float] = []
    keeper = ActivityKeeper(
        action_interval_sec=60.0,
        idle_threshold_sec=55.0,
        min_wait_sec=5.0,
        get_idle_seconds_fn=lambda: 54.5,
        is_mouse_button_pressed_fn=lambda: False,
        jiggle_mouse_fn=lambda d: (jiggled.append(d), True)[1],
        set_prevent_sleep_fn=lambda _e: True,
    )

    wait_sec = keeper.step_once()
    assert jiggled == []
    assert wait_sec == 5.5


def test_step_once_jiggles_when_idle_threshold_reached() -> None:
    jiggled: list[float] = []
    keeper = ActivityKeeper(
        action_interval_sec=60.0,
        idle_threshold_sec=55.0,
        min_wait_sec=5.0,
        jiggle_delay_sec=0.01,
        get_idle_seconds_fn=lambda: 55.0,
        is_mouse_button_pressed_fn=lambda: False,
        jiggle_mouse_fn=lambda d: (jiggled.append(d), True)[1],
        set_prevent_sleep_fn=lambda _e: True,
    )

    wait_sec = keeper.step_once()
    assert jiggled == [0.01]
    assert wait_sec == 60.0


def test_step_once_skips_when_mouse_button_pressed() -> None:
    jiggled: list[float] = []
    keeper = ActivityKeeper(
        action_interval_sec=60.0,
        idle_threshold_sec=55.0,
        min_wait_sec=5.0,
        get_idle_seconds_fn=lambda: 60.0,
        is_mouse_button_pressed_fn=lambda: True,
        jiggle_mouse_fn=lambda d: (jiggled.append(d), True)[1],
        set_prevent_sleep_fn=lambda _e: True,
    )

    wait_sec = keeper.step_once()
    assert jiggled == []
    assert wait_sec == 5.0


def test_worker_pause_resume_and_power_state_transitions() -> None:
    power_calls: list[bool] = []
    power_event = threading.Event()

    def fake_set_prevent_sleep(enabled: bool) -> bool:
        power_calls.append(enabled)
        power_event.set()
        return True

    keeper = ActivityKeeper(
        action_interval_sec=60.0,
        idle_threshold_sec=55.0,
        min_wait_sec=5.0,
        prevent_sleep=True,
        get_idle_seconds_fn=lambda: 0.0,
        is_mouse_button_pressed_fn=lambda: False,
        jiggle_mouse_fn=lambda _d: True,
        set_prevent_sleep_fn=fake_set_prevent_sleep,
    )

    keeper.start()
    try:
        assert power_event.wait(timeout=1.0)
        assert power_calls[-1] is True

        # Pause -> disables sleep prevention
        power_event.clear()
        keeper.set_paused(True)
        assert power_event.wait(timeout=1.0)
        assert power_calls[-1] is False

        # Resume -> re-enables sleep prevention
        power_event.clear()
        keeper.set_paused(False)
        assert power_event.wait(timeout=1.0)
        assert power_calls[-1] is True

        # Toggle prevent_sleep off while active
        power_event.clear()
        keeper.set_prevent_sleep(False)
        assert power_event.wait(timeout=1.0)
        assert power_calls[-1] is False

        # Toggle prevent_sleep back on while active
        power_event.clear()
        keeper.set_prevent_sleep(True)
        assert power_event.wait(timeout=1.0)
        assert power_calls[-1] is True
    finally:
        t0 = time.monotonic()
        keeper.stop(timeout=2.0)
        elapsed = time.monotonic() - t0

    assert elapsed < 1.0
    assert power_calls[-1] is False
