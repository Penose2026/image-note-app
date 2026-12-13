"""主题与字体。

安卓系统默认 Roboto 不含中文字形，直接使用会显示方块。这里查找系统中文字体并
「顶替」Roboto 名称注册，从而让所有 Kivy 控件默认使用中文字体。
"""
import os
from typing import Optional

from kivy.core.text import LabelBase

# 常见系统中文字体候选路径（安卓 / Termux / 桌面）
_FONT_CANDIDATES = [
    # Android
    "/system/fonts/NotoSansCJK-Regular.ttc",
    "/system/fonts/NotoSansSC-Regular.otf",
    "/system/fonts/DroidSansFallbackFull.ttf",
    "/system/fonts/DroidSansFallback.ttf",
    "/system/fonts/NotoSansCJKsc-Regular.otf",
    # Termux
    "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSansCJK-Regular.ttc",
    "/data/data/com.termux/files/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansSC-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    # macOS / Windows（桌面调试）
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
]

# 颜色
COLOR_BG = (0.09, 0.10, 0.12, 1)
COLOR_PANEL = (0.15, 0.16, 0.19, 1)
COLOR_PANEL_ALT = (0.19, 0.20, 0.24, 1)
COLOR_ACCENT = (0.25, 0.62, 0.96, 1)
COLOR_ACCENT_SOFT = (0.20, 0.48, 0.75, 1)
COLOR_DANGER = (0.86, 0.32, 0.32, 1)
COLOR_TEXT = (0.94, 0.95, 0.96, 1)
COLOR_MUTED = (0.66, 0.68, 0.72, 1)


def find_cjk_font() -> Optional[str]:
    # 1) 允许通过环境变量指定
    env = os.environ.get("IMAGENOTES_FONT")
    if env and os.path.exists(env):
        return env
    # 2) 内置字体（可选，放到 assets/fonts/ 下）
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    bundled = os.path.join(here, "assets", "fonts")
    if os.path.isdir(bundled):
        for f in sorted(os.listdir(bundled)):
            if f.lower().endswith((".ttf", ".otf", ".ttc")):
                return os.path.join(bundled, f)
    # 3) 系统候选
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def register_cjk_font() -> Optional[str]:
    """把找到的中文字体注册为默认字体。返回字体路径或 None。"""
    path = find_cjk_font()
    if not path:
        return None
    try:
        LabelBase.register(
            name="Roboto",
            fn_regular=path,
            fn_bold=path,
            fn_italic=path,
            fn_bolditalic=path,
        )
    except Exception:  # noqa: BLE001
        return None
    return path


def apply_window_theme() -> None:
    try:
        from kivy.core.window import Window

        Window.clearcolor = COLOR_BG
        # 安卓软键盘：让输入框随键盘上移
        try:
            Window.softinput_mode = "below_target"
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
