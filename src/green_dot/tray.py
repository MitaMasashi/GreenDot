"""System tray UI for GreenDot."""

from __future__ import annotations

from PIL import Image, ImageDraw
import pystray
from pystray import Menu, MenuItem

from . import config
from .keeper import ActivityKeeper


def create_tray_icon_image(active: bool) -> Image.Image:
    """Dynamically render a crisp 64x64 tray icon image."""
    scale = 2
    size = 64 * scale
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    margin = 8 * scale
    outer_box = (margin, margin, size - margin, size - margin)

    if active:
        fill_color = (34, 197, 94, 255)  # #22C55E green
        border_color = (255, 255, 255, 255)
        draw.ellipse(outer_box, fill=fill_color, outline=border_color, width=5 * scale)
        # Subtle inner dot indicating active status
        dot_r = 10 * scale
        cx = cy = size // 2
        draw.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=(240, 253, 244, 255))
    else:
        fill_color = (156, 163, 175, 255)  # #9CA3AF gray
        border_color = (255, 255, 255, 255)
        draw.ellipse(outer_box, fill=fill_color, outline=border_color, width=5 * scale)
        # Pause bars (||)
        bar_w = 7 * scale
        bar_h = 22 * scale
        gap = 5 * scale
        cx = cy = size // 2
        top = cy - bar_h // 2
        bottom = cy + bar_h // 2
        draw.rectangle((cx - gap - bar_w, top, cx - gap, bottom), fill=(255, 255, 255, 255))
        draw.rectangle((cx + gap, top, cx + gap + bar_w, bottom), fill=(255, 255, 255, 255))

    return img.resize((64, 64), Image.Resampling.LANCZOS)


class TrayApp:
    """Manages the Windows system tray icon and ActivityKeeper lifecycle."""

    def __init__(self, keeper: ActivityKeeper | None = None) -> None:
        self._keeper = keeper or ActivityKeeper()
        self._icon_active = create_tray_icon_image(active=True)
        self._icon_paused = create_tray_icon_image(active=False)

        menu = Menu(
            MenuItem(self._status_label, None, enabled=False),
            MenuItem(self._pause_action_label, self._on_toggle_pause, default=True),
            MenuItem(
                "スリープ・画面消灯を抑止",
                self._on_toggle_prevent_sleep,
                checked=lambda _item: self._keeper.prevent_sleep,
            ),
            Menu.SEPARATOR,
            MenuItem("終了", self._on_exit),
        )

        self._icon = pystray.Icon(
            name=config.APP_NAME,
            icon=self._icon_active,
            title=self._tooltip_text(),
            menu=menu,
        )

    def _status_label(self, _item: MenuItem) -> str:
        return "状態: 一時停止中" if self._keeper.is_paused else "状態: 稼働中"

    def _pause_action_label(self, _item: MenuItem) -> str:
        return "再開" if self._keeper.is_paused else "一時停止"

    def _tooltip_text(self) -> str:
        state = "一時停止中" if self._keeper.is_paused else "稼働中"
        return f"{config.APP_NAME} - {state}"

    def _refresh_icon(self) -> None:
        self._icon.icon = self._icon_paused if self._keeper.is_paused else self._icon_active
        self._icon.title = self._tooltip_text()
        self._icon.update_menu()

    def _on_toggle_pause(self, _icon: pystray.Icon, _item: MenuItem) -> None:
        self._keeper.toggle_paused()
        self._refresh_icon()

    def _on_toggle_prevent_sleep(self, _icon: pystray.Icon, _item: MenuItem) -> None:
        self._keeper.toggle_prevent_sleep()
        self._icon.update_menu()

    def _on_exit(self, icon: pystray.Icon, _item: MenuItem) -> None:
        self._keeper.stop()
        icon.stop()

    def run(self) -> None:
        self._keeper.start()
        try:
            self._icon.run()
        finally:
            self._keeper.stop()
