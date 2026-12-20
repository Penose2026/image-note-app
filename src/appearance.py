"""外观设置（壁纸 + 配色）持久化与应用。

设置项存在 SQLite 的 `settings` 表里，随备份一起迁移：
- ``wallpaper``  ：壁纸 id（内置 id 或自定义文件名），空串表示纯色背景
- ``theme``      ：配色方案 key（与内置壁纸配套；自定义壁纸用 ``auto``）
- ``scrim``      ：壁纸遮罩浓度 0~1（越大越暗，前景文字越清晰）
- ``blur``       ：是否柔化背景（1/0）

配色以模块级常量形式作用于 `ui.theme`，控件在创建时读取颜色，因此切换外观后
需要重建界面（见 `main.py` 的 `ImageNoteApp.rebuild_screens()`）。
"""
from typing import Optional

from .ui import theme
from .ui import wallpaper as wallpaper_mod

KEY_WALLPAPER = "wallpaper"
KEY_THEME = "theme"
KEY_SCRIM = "scrim"
KEY_BLUR = "blur"

THEME_AUTO = "auto"


class Appearance:
    """外观设置读写器。"""

    def __init__(self, db):
        self.db = db
        self.wallpaper_id: str = wallpaper_mod.DEFAULT_WALLPAPER_ID
        self.theme_key: str = THEME_AUTO
        self.scrim_alpha: float = theme.scrim_alpha()
        self.blur: bool = False
        self.load()

    # ------------------------------------------------------------ 读写
    def load(self) -> None:
        """从数据库读取设置（缺失时用默认值）。"""
        try:
            self.wallpaper_id = (
                self.db.get_setting(KEY_WALLPAPER, "")
                or wallpaper_mod.DEFAULT_WALLPAPER_ID
            )
            self.theme_key = self.db.get_setting(KEY_THEME, THEME_AUTO) or THEME_AUTO
            raw_scrim = self.db.get_setting(KEY_SCRIM, "")
            # None 表示用户没手动调过遮罩，用配色自带的默认值
            self.scrim_alpha = float(raw_scrim) if raw_scrim else None
            self.blur = self.db.get_setting(KEY_BLUR, "0") == "1"
        except Exception:  # noqa: BLE001
            self.wallpaper_id = wallpaper_mod.DEFAULT_WALLPAPER_ID
            self.theme_key = THEME_AUTO
            self.scrim_alpha = None
            self.blur = False

    def save(self) -> None:
        """把当前设置写回数据库。"""
        try:
            self.db.set_setting(KEY_WALLPAPER, self.wallpaper_id)
            self.db.set_setting(KEY_THEME, self.theme_key)
            if self.scrim_alpha is not None:
                self.db.set_setting(KEY_SCRIM, "%.3f" % self.scrim_alpha)
            self.db.set_setting(KEY_BLUR, "1" if self.blur else "0")
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ 应用
    def resolve_theme(self) -> str:
        """确定实际生效的配色 key。

        - 指定了具体配色：直接使用；
        - 选择「跟随壁纸」：内置壁纸用其配套配色；自定义壁纸取图片主色作为强调色，
          其余沿用当前配色。
        """
        if self.theme_key and self.theme_key != THEME_AUTO:
            return self.theme_key
        paired = wallpaper_mod.builtin_theme(self.wallpaper_id)
        if paired:
            return paired
        return theme.current_theme()

    def apply(self) -> str:
        """把设置应用到主题模块，返回实际生效的配色 key。"""
        key = self.resolve_theme()
        theme.apply_theme(key)
        # 遮罩浓度：用户显式调过就用用户的，否则用配色自带的默认值
        if self.scrim_alpha is not None:
            theme.SCRIM_ALPHA = max(0.0, min(1.0, self.scrim_alpha))
        else:
            self.scrim_alpha = theme.scrim_alpha()
        # 自定义壁纸：从图片里提取主色作为强调色，让界面与壁纸同色系
        if self.wallpaper_id and not wallpaper_mod.builtin_theme(self.wallpaper_id):
            item = wallpaper_mod.find(self.wallpaper_id)
            if item:
                accent = wallpaper_mod.extract_accent(item["path"])
                if accent:
                    soft = (accent[0] * 0.78, accent[1] * 0.78, accent[2] * 0.78)
                    theme.set_accent(accent, soft)
        return key

    # ------------------------------------------------------------ 便捷操作
    def set_wallpaper(self, wallpaper_id: str) -> None:
        """切换壁纸（"" 表示纯色背景）。

        不改动 theme_key：配色「跟随壁纸」时由 resolve_theme() 动态取配套配色，
        这样后续再换壁纸时配色会跟着变。
        """
        self.wallpaper_id = wallpaper_id or ""
        self.apply()
        self.save()

    def set_theme(self, theme_key: str) -> None:
        """切换配色（THEME_AUTO 表示跟随壁纸）。"""
        self.theme_key = theme_key or THEME_AUTO
        self.save()

    def set_scrim(self, alpha: float) -> None:
        """设置壁纸遮罩浓度（0~1）。"""
        self.scrim_alpha = max(0.0, min(1.0, float(alpha)))
        self.save()

    def set_blur(self, flag: bool) -> None:
        """设置是否柔化背景。"""
        self.blur = bool(flag)
        self.save()

    # ------------------------------------------------------------ 壁纸资源
    def wallpaper_path(self) -> Optional[str]:
        """当前壁纸的实际文件路径（纯色背景返回 None）。"""
        if not self.wallpaper_id:
            return None
        item = wallpaper_mod.find(self.wallpaper_id)
        if not item:
            return None
        return item["path"]

    def wallpaper_source(self) -> Optional[str]:
        """当前壁纸用于显示的路径（按需生成柔化版本）。"""
        path = self.wallpaper_path()
        if not path:
            return None
        if self.blur:
            return wallpaper_mod.softened_copy(path)
        return path
