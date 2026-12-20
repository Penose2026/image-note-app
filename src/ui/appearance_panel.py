"""外观设置面板：壁纸与配色。

从图片库左侧抽屉的「外观」按钮打开。面板内容：
- 壁纸网格：内置默认壁纸 + 用户自定义壁纸缩略图，点击即切换；
- 「从相册添加」：调用系统文件选择器（SAF）选一张自己的图作为壁纸；
- 配色方案下拉：可单独指定，或「跟随壁纸」；
- 遮罩浓度滑块：控制壁纸上的压暗程度，保证文字可读；
- 「柔化背景」开关：对壁纸做模糊处理，进一步提升前景可读性。
"""
import os

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Line, Rectangle
from kivy.logger import Logger
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.checkbox import CheckBox
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.widget import Widget

from .. import android_utils, config
from . import theme
from . import wallpaper as wallpaper_mod
from .widgets import ThemedSpinnerOption, TouchButton, make_label

# 预览缩略图尺寸
THUMB_W = dp(150)
THUMB_H = dp(94)


class WallpaperTile(ButtonBehavior, Widget):
    """壁纸缩略图：等比铺满（cover）+ 选中态描边。

    不用 Image 控件而是自绘矩形，这样能精确控制 cover 裁切与描边位置。
    """

    def __init__(self, source="", selected=False, **kw):
        super().__init__(size_hint_y=None, height=THUMB_H, **kw)
        self._texture = None
        with self.canvas:
            Color(1, 1, 1, 1)
            self._img = Rectangle(pos=self.pos, size=self.size)
            self._border_color = Color(*theme.COLOR_ACCENT)
            self._border = Line(width=dp(2.4))
        if source:
            try:
                self._texture = CoreImage(source).texture
            except Exception:  # noqa: BLE001
                self._texture = None
        self.selected = selected
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *a):
        """按 cover 方式铺满缩略图区域，并更新选中描边。"""
        w, h = self.width, self.height
        if self._texture is not None:
            tw, th = self._texture.size
            if tw and th and w > 0 and h > 0:
                scale = max(w / tw, h / th)
                dw, dh = tw * scale, th * scale
                self._img.pos = (self.x + (w - dw) / 2, self.y + (h - dh) / 2)
                self._img.size = (dw, dh)
                self._img.texture = self._texture
        else:
            self._img.size = (0, 0)
        self._border.rectangle = (self.x, self.y, w, h)
        self._border_color.rgba = theme.COLOR_ACCENT if self.selected else (0, 0, 0, 0)


class AppearancePopup(Popup):
    """壁纸与配色设置弹窗。

    on_change：用户做出改动后回调（主程序据此重建界面并落库）。
    """

    def __init__(self, appearance, on_change=None, **kw):
        self.appearance = appearance
        self.on_change = on_change
        self._tiles = []
        self._buttons = []
        super().__init__(**kw)
        self.title = "外观设置"
        self.title_color = theme.COLOR_TEXT
        self.separator_color = theme.COLOR_ACCENT
        self.background_color = theme.sheet_color()
        self.size_hint = (0.92, 0.9)

        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        content.add_widget(self._build_wallpaper_section())
        content.add_widget(self._build_option_section())
        content.add_widget(self._build_actions())
        self.content = content
        self._refresh_tiles()

    # ---------------------------------------------------------------- UI
    def _build_wallpaper_section(self):
        box = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None,
                        height=dp(330))
        box.add_widget(make_label("壁纸", bold=True, font_size=sp(16),
                                  size_hint_y=None, height=dp(24)))

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4),
                            size_hint_y=None, height=dp(276))
        grid = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                         padding=[0, dp(4)])
        grid.bind(minimum_height=grid.setter("height"))
        scroll.add_widget(grid)
        self._grid = grid
        box.add_widget(scroll)
        return box

    def _build_option_section(self):
        box = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None,
                        height=dp(190))

        # 配色方案
        row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None,
                        height=dp(48))
        row.add_widget(make_label("配色", size_hint_x=None, width=dp(70),
                                  size_hint_y=None, height=dp(48)))
        choices = [("跟随壁纸", "auto")] + theme.theme_choices()
        self.theme_spinner = Spinner(
            text="跟随壁纸",
            values=tuple(label for label, _key in choices),
            size_hint_y=None,
            height=dp(48),
            background_color=theme.COLOR_PANEL_ALT,
            color=theme.COLOR_TEXT,
            font_size=sp(15),
            option_cls=ThemedSpinnerOption,
        )
        self._theme_keys = [key for _label, key in choices]
        self.theme_spinner.bind(text=self._on_theme_change)
        row.add_widget(self.theme_spinner)
        box.add_widget(row)

        # 遮罩浓度
        row2 = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None,
                         height=dp(48))
        row2.add_widget(make_label("遮罩", size_hint_x=None, width=dp(70),
                                   size_hint_y=None, height=dp(48)))
        self.scrim_slider = Slider(min=0.0, max=0.9, step=0.05,
                                   value=self.appearance.scrim_alpha,
                                   size_hint_y=None, height=dp(48))
        self.scrim_slider.bind(value=self._on_scrim_change)
        row2.add_widget(self.scrim_slider)
        self.scrim_value = make_label("%.0f%%" % (self.appearance.scrim_alpha * 100),
                                      size_hint_x=None, width=dp(56),
                                      size_hint_y=None, height=dp(48),
                                      font_size=sp(13))
        row2.add_widget(self.scrim_value)
        box.add_widget(row2)

        # 柔化背景
        row3 = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None,
                         height=dp(48))
        self.blur_check = CheckBox(active=self.appearance.blur, size_hint_x=None,
                                   width=dp(48), size_hint_y=None, height=dp(48))
        self.blur_check.bind(active=self._on_blur_change)
        row3.add_widget(self.blur_check)
        row3.add_widget(make_label("柔化背景（模糊壁纸，提升文字对比度）",
                                   size_hint_y=None, height=dp(48)))
        box.add_widget(row3)
        return box

    def _build_actions(self):
        row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None,
                        height=dp(52))
        add = TouchButton(text="从相册添加", bg=theme.COLOR_ACCENT)
        add.bind(on_release=lambda *_: self._pick_custom())
        row.add_widget(add)

        reset = TouchButton(text="恢复默认")
        reset.bind(on_release=lambda *_: self._reset())
        row.add_widget(reset)

        close = TouchButton(text="完成")
        close.bind(on_release=lambda *_: self.dismiss())
        row.add_widget(close)

        self._buttons = []
        for btn, role in ((add, "accent"), (reset, "normal"), (close, "normal")):
            btn._theme_role = role
            self._buttons.append(btn)
        return row

    # ------------------------------------------------------------ 壁纸网格
    def _refresh_tiles(self):
        """重建壁纸缩略图网格。"""
        self._grid.clear_widgets()
        self._tiles = []

        items = wallpaper_mod.list_all()
        if not items:
            self._grid.add_widget(make_label("没有可用壁纸", color=theme.COLOR_MUTED,
                                             halign="center", size_hint_y=None,
                                             height=dp(40)))
            return

        per_row = 3
        for i in range(0, len(items), per_row):
            line = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None,
                             height=dp(128))
            for item in items[i:i + per_row]:
                line.add_widget(self._make_tile(item))
            for _ in range(per_row - len(items[i:i + per_row])):
                line.add_widget(Widget())
            self._grid.add_widget(line)

    def _make_tile(self, item):
        """单个壁纸缩略图卡片（缩略图 + 名称 + 选中态描边）。"""
        cell = BoxLayout(orientation="vertical", spacing=dp(4), size_hint_x=None,
                         width=THUMB_W + dp(20))
        selected = (item["id"] == self.appearance.wallpaper_id)

        thumb_path = wallpaper_mod.thumbnail(item["path"]) or ""
        tile = WallpaperTile(thumb_path, selected=selected)
        tile.bind(on_release=lambda *_, it=item: self._select(it))
        cell.add_widget(tile)

        name = item["label"] if item["builtin"] else "自定义 · " + item["label"]
        btn = TouchButton(text=name, size_hint_y=None, height=dp(28),
                          bg=theme.COLOR_ACCENT if selected else theme.COLOR_PANEL_ALT,
                          font_size=sp(12))
        btn.bind(on_release=lambda *_, it=item: self._select(it))
        cell.add_widget(btn)
        return cell

    # ------------------------------------------------------------ 交互
    def _select(self, item):
        """选择壁纸（内置壁纸自动切到配套配色）。"""
        self.appearance.set_wallpaper(item["id"])
        self._refresh_tiles()
        self._sync_theme_spinner()
        self._notify()

    def _sync_theme_spinner(self):
        """把当前配色同步到下拉框显示。"""
        key = self.appearance.theme_key
        if key in self._theme_keys:
            idx = self._theme_keys.index(key)
            self.theme_spinner.text = self.theme_spinner.values[idx]

    def _on_theme_change(self, _inst, value):
        """配色下拉变更。"""
        if value not in self.theme_spinner.values:
            return
        self.appearance.set_theme(self._theme_keys[self.theme_spinner.values.index(value)])
        self._notify()

    def _on_scrim_change(self, _inst, value):
        """遮罩浓度滑块变更：实时更新遮罩，不必重建界面。"""
        self.appearance.scrim_alpha = value
        self.scrim_value.text = "%.0f%%" % (value * 100)
        # 遮罩是运行时可改的量，直接同步到主题并通知界面刷新壁纸层
        theme.SCRIM_ALPHA = value
        self.appearance.save()
        if self.on_change:
            self.on_change(rebuild=False)

    def _on_blur_change(self, _inst, value):
        """柔化背景开关变更。"""
        self.appearance.set_blur(value)
        self._notify()

    def _reset(self):
        """恢复默认：默认壁纸 + 跟随壁纸配色 + 配色自带的遮罩浓度。"""
        self.appearance.set_wallpaper(wallpaper_mod.DEFAULT_WALLPAPER_ID)
        self.appearance.set_theme("auto")
        self.appearance.set_blur(False)
        # 遮罩恢复为配套配色的默认值（清掉用户的手动调整）
        paired = wallpaper_mod.builtin_theme(wallpaper_mod.DEFAULT_WALLPAPER_ID)
        default_alpha = theme.THEMES.get(paired or theme.DEFAULT_THEME,
                                         theme.THEMES[theme.DEFAULT_THEME])["scrim_alpha"]
        self.appearance.set_scrim(default_alpha)
        self.scrim_slider.value = self.appearance.scrim_alpha
        self.scrim_value.text = "%.0f%%" % (self.appearance.scrim_alpha * 100)
        self.blur_check.active = self.appearance.blur
        self._refresh_tiles()
        self._sync_theme_spinner()
        self._notify()

    def _pick_custom(self):
        """从相册选择一张图片作为自定义壁纸。"""
        android_utils.request_storage_permissions(self._after_permission)

    def _after_permission(self, _permissions, _grants):
        if android_utils.is_android() and android_utils.pick_file(self._on_picked,
                                                                 mime="image/*"):
            return
        self._open_fallback_picker()

    def _on_picked(self, src_path):
        """系统选择器回调：导入图片并设为当前壁纸。"""
        if not src_path:
            return
        try:
            item = wallpaper_mod.import_custom(src_path)
            if not item:
                self._toast("壁纸导入失败，请重试。")
                return
            self.appearance.set_wallpaper(item["id"])
            self._refresh_tiles()
            self._notify()
        finally:
            try:
                if os.path.dirname(src_path) == config.get_tmp_dir() and os.path.exists(src_path):
                    os.remove(src_path)
            except OSError:
                pass

    def _open_fallback_picker(self):
        """非安卓环境（桌面调试）的文件选择器。"""
        from kivy.uix.filechooser import FileChooserListView

        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        fc = FileChooserListView(
            path=os.path.expanduser("~"),
            filters=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
        )
        content.add_widget(fc)
        actions = BoxLayout(orientation="horizontal", spacing=dp(8),
                            size_hint_y=None, height=dp(52))
        cancel = TouchButton(text="取消")
        choose = TouchButton(text="设为壁纸", bg=theme.COLOR_ACCENT)
        actions.add_widget(cancel)
        actions.add_widget(choose)
        content.add_widget(actions)

        sub = Popup(title="选择壁纸图片", content=content, size_hint=(0.9, 0.86),
                    title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_ACCENT)
        sub.background_color = theme.sheet_color()
        cancel.bind(on_release=lambda *_: sub.dismiss())

        def _choose(*_a):
            if not fc.selection:
                return
            src = fc.selection[0]
            sub.dismiss()
            Clock.schedule_once(lambda *_: self._on_picked(src), 0.1)

        choose.bind(on_release=_choose)
        sub.open()

    def _notify(self, rebuild=True):
        """通知外部：设置已变化。"""
        self.appearance.save()
        if self.on_change:
            self.on_change(rebuild=rebuild)
        if rebuild:
            # 主题可能已随壁纸切换而改变，刷新本面板的配色与缩略图选中态
            self._refresh_colors()
            self._refresh_tiles()
            self._sync_theme_spinner()

    def _refresh_colors(self):
        """配色切换后刷新面板自身配色（弹窗、按钮、下拉框等）。"""
        self.title_color = theme.COLOR_TEXT
        self.separator_color = theme.COLOR_ACCENT
        self.background_color = theme.sheet_color()
        for btn in self._buttons:
            role = getattr(btn, "_theme_role", "normal")
            btn.set_bg(theme.COLOR_ACCENT if role == "accent" else theme.COLOR_PANEL_ALT)
            btn.set_fg(theme.COLOR_TEXT)
        if hasattr(self, "theme_spinner"):
            self.theme_spinner.background_color = theme.COLOR_PANEL_ALT
            self.theme_spinner.color = theme.COLOR_TEXT
        if hasattr(self, "blur_check"):
            self.blur_check.color = theme.COLOR_ACCENT

    def _toast(self, msg):
        popup = Popup(title="提示", content=make_label(msg, halign="center"),
                      size_hint=(0.6, 0.28), title_color=theme.COLOR_TEXT,
                      separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()
        popup.open()
