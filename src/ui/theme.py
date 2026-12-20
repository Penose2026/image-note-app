"""主题、配色与字体。

两部分职责：

1. **中文字体**：安卓系统默认 Roboto 不含中文字形，直接使用会显示方块。这里查找系统中
   文字体并「顶替」Roboto 名称注册，从而让所有 Kivy 控件默认使用中文字体。
2. **配色方案（theme）**：内置若干套配色（暖橘咖啡 / 雪夜蓝调 / 柔焦奶白 / 橱窗霓虹 /
   落雪街角），与内置默认壁纸一一对应。切换壁纸时自动切到配套配色；用户也可以在
   「外观」面板里单独指定配色，或让自定义壁纸自动提取主色作为强调色。

配色以模块级常量的形式暴露（COLOR_*），与既有代码保持一致；`apply_theme()` 会就地重写
这些常量。由于控件在创建时读取颜色，切换配色后需要重建界面（见 main.py 的
`ImageNoteApp.rebuild_screens()`）。
"""
import os
from typing import Optional

from kivy.core.text import LabelBase

# 常见系统中文字体候选路径（仅安卓 / Termux；桌面调试请用
# IMAGENOTES_FONT 环境变量或 assets/fonts/ 放置字体，不硬编码桌面路径）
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
]

# ---------------------------------------------------------------- 配色方案
# 每套配色对应一张内置默认壁纸（见 ui/wallpaper.py），取色自参考图：
# 橙色头发、奶油色大衣、红砖墙、暖黄霓虹、窗外冷蓝雪景。
THEMES = {
    "cafe_warm": {
        "label": "暖橘咖啡",
        # 遮罩浓度：壁纸之上叠加暗色遮罩的透明度，保证前景文字可读
        "scrim_alpha": 0.55,
        "colors": {
            "COLOR_BG": (0.090, 0.067, 0.055, 1),
            "COLOR_PANEL": (0.141, 0.102, 0.086, 0.86),
            "COLOR_PANEL_ALT": (0.200, 0.145, 0.122, 1),
            "COLOR_ACCENT": (0.886, 0.439, 0.227, 1),
            "COLOR_ACCENT_SOFT": (0.706, 0.333, 0.165, 1),
            "COLOR_DANGER": (0.816, 0.322, 0.290, 1),
            "COLOR_TEXT": (0.953, 0.918, 0.886, 1),
            "COLOR_MUTED": (0.663, 0.604, 0.557, 1),
            "COLOR_SCRIM": (0.043, 0.027, 0.020, 1),
            "COLOR_CANVAS_BACK": (0.071, 0.047, 0.039, 1),
        },
    },
    "cafe_night": {
        "label": "雪夜蓝调",
        "scrim_alpha": 0.58,
        "colors": {
            "COLOR_BG": (0.055, 0.075, 0.098, 1),
            "COLOR_PANEL": (0.086, 0.118, 0.157, 0.86),
            "COLOR_PANEL_ALT": (0.122, 0.161, 0.204, 1),
            "COLOR_ACCENT": (0.435, 0.659, 0.863, 1),
            "COLOR_ACCENT_SOFT": (0.290, 0.498, 0.690, 1),
            "COLOR_DANGER": (0.816, 0.341, 0.306, 1),
            "COLOR_TEXT": (0.910, 0.937, 0.965, 1),
            "COLOR_MUTED": (0.573, 0.631, 0.690, 1),
            "COLOR_SCRIM": (0.020, 0.031, 0.047, 1),
            "COLOR_CANVAS_BACK": (0.031, 0.047, 0.071, 1),
        },
    },
    "cafe_soft": {
        "label": "柔焦奶白",
        "scrim_alpha": 0.30,
        "colors": {
            "COLOR_BG": (0.914, 0.882, 0.835, 1),
            "COLOR_PANEL": (1.000, 0.996, 0.984, 0.78),
            "COLOR_PANEL_ALT": (0.953, 0.925, 0.886, 1),
            "COLOR_ACCENT": (0.761, 0.439, 0.235, 1),
            "COLOR_ACCENT_SOFT": (0.635, 0.361, 0.184, 1),
            "COLOR_DANGER": (0.725, 0.290, 0.259, 1),
            "COLOR_TEXT": (0.165, 0.129, 0.106, 1),
            "COLOR_MUTED": (0.431, 0.384, 0.341, 1),
            "COLOR_SCRIM": (0.980, 0.965, 0.945, 1),
            "COLOR_CANVAS_BACK": (0.871, 0.835, 0.780, 1),
        },
    },
    "cafe_window": {
        "label": "橱窗霓虹",
        "scrim_alpha": 0.60,
        "colors": {
            "COLOR_BG": (0.082, 0.059, 0.039, 1),
            "COLOR_PANEL": (0.165, 0.114, 0.071, 0.86),
            "COLOR_PANEL_ALT": (0.227, 0.157, 0.090, 1),
            "COLOR_ACCENT": (0.941, 0.706, 0.341, 1),
            "COLOR_ACCENT_SOFT": (0.776, 0.549, 0.235, 1),
            "COLOR_DANGER": (0.816, 0.322, 0.278, 1),
            "COLOR_TEXT": (0.969, 0.933, 0.875, 1),
            "COLOR_MUTED": (0.690, 0.612, 0.518, 1),
            "COLOR_SCRIM": (0.035, 0.020, 0.012, 1),
            "COLOR_CANVAS_BACK": (0.055, 0.035, 0.024, 1),
        },
    },
    "cafe_street": {
        "label": "落雪街角",
        "scrim_alpha": 0.56,
        "colors": {
            "COLOR_BG": (0.063, 0.082, 0.102, 1),
            "COLOR_PANEL": (0.102, 0.133, 0.161, 0.86),
            "COLOR_PANEL_ALT": (0.145, 0.188, 0.224, 1),
            "COLOR_ACCENT": (0.561, 0.722, 0.847, 1),
            "COLOR_ACCENT_SOFT": (0.416, 0.576, 0.702, 1),
            "COLOR_DANGER": (0.816, 0.341, 0.306, 1),
            "COLOR_TEXT": (0.902, 0.929, 0.953, 1),
            "COLOR_MUTED": (0.580, 0.639, 0.690, 1),
            "COLOR_SCRIM": (0.024, 0.035, 0.047, 1),
            "COLOR_CANVAS_BACK": (0.039, 0.055, 0.071, 1),
        },
    },
}

DEFAULT_THEME = "cafe_warm"

# 默认配色（暖橘咖啡）。apply_theme() 会就地覆盖这些常量。
COLOR_BG = (0.090, 0.067, 0.055, 1)
COLOR_PANEL = (0.141, 0.102, 0.086, 0.86)
COLOR_PANEL_ALT = (0.200, 0.145, 0.122, 1)
COLOR_ACCENT = (0.886, 0.439, 0.227, 1)
COLOR_ACCENT_SOFT = (0.706, 0.333, 0.165, 1)
COLOR_DANGER = (0.816, 0.322, 0.290, 1)
COLOR_TEXT = (0.953, 0.918, 0.886, 1)
COLOR_MUTED = (0.663, 0.604, 0.557, 1)
# 壁纸之上的遮罩色（与 SCRIM_ALPHA 配合压暗壁纸，保证前景文字可读）
COLOR_SCRIM = (0.043, 0.027, 0.020, 1)
# 标注画布底板色
COLOR_CANVAS_BACK = (0.071, 0.047, 0.039, 1)
# 当前遮罩浓度
SCRIM_ALPHA = THEMES[DEFAULT_THEME]["scrim_alpha"]

# 当前配色 key（apply_theme / set_accent 会更新）
_current_theme_key = DEFAULT_THEME


def theme_label(name: str) -> str:
    """配色方案的中文名（未知方案回退到默认方案名）。"""
    return THEMES.get(name, THEMES[DEFAULT_THEME])["label"]


def theme_choices() -> list:
    """可选配色方案：[(key, 中文名), ...]。"""
    return [(key, cfg["label"]) for key, cfg in THEMES.items()]


def apply_theme(name: str) -> bool:
    """切换配色方案：就地重写模块级 COLOR_* 常量，并同步窗口底色。

    返回是否切换成功（未知方案名返回 False，保持当前配色不变）。
    """
    global SCRIM_ALPHA, _current_theme_key
    cfg = THEMES.get(name)
    if not cfg:
        return False
    globals().update(cfg["colors"])
    SCRIM_ALPHA = cfg["scrim_alpha"]
    _current_theme_key = name
    _sync_window_color()
    return True


def current_theme() -> str:
    """当前生效的配色方案 key。"""
    return _current_theme_key


def set_accent(rgb, soft_rgb=None) -> None:
    """仅覆盖强调色（用于自定义壁纸自动取色），不动其余配色。

    rgb / soft_rgb 为 0~1 的三元组；传入 None 表示不覆盖。
    """
    if rgb is not None:
        globals()["COLOR_ACCENT"] = (rgb[0], rgb[1], rgb[2], 1)
    if soft_rgb is not None:
        globals()["COLOR_ACCENT_SOFT"] = (soft_rgb[0], soft_rgb[1], soft_rgb[2], 1)


def scrim_alpha() -> float:
    """当前遮罩浓度（0~1）。"""
    return SCRIM_ALPHA


def sheet_color(alpha: float = 0.96) -> tuple:
    """弹窗/浮层的底色：在面板色基础上提高不透明度，保证大量文字可读。

    面板本身用半透明色透出壁纸（毛玻璃感），但弹窗内文字密集，
    需要更实的底色。
    """
    r, g, b = COLOR_PANEL[0], COLOR_PANEL[1], COLOR_PANEL[2]
    return (r, g, b, alpha)


# ---------------------------------------------------------------- 字体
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


def _sync_window_color() -> None:
    """把窗口底色同步为当前配色的背景色。"""
    try:
        from kivy.core.window import Window

        Window.clearcolor = COLOR_BG
    except Exception:  # noqa: BLE001
        pass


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
