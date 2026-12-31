"""侧边笔记栏。

每个标注框对应一个笔记栏（NotePanel），支持编辑、删除、收起、展开。
整个面板（NotesPanel）也可整体收起为一个窄条，不遮挡图片主体。
"""
import os

from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from .. import config, importer
from . import theme
from .widgets import TouchButton, make_label

# 像素尺寸在实例内用 dp() 计算，避免导入期依赖窗口


class _ThumbTile(ButtonBehavior, BoxLayout):
    """方形缩略图按钮。"""

    def __init__(self, image_row, source, on_clicked=None, **kw):
        super().__init__(orientation="vertical", size_hint=(None, None),
                         size=(dp(72), dp(72)), **kw)
        self.image_row = image_row
        self.on_clicked = on_clicked
        with self.canvas.before:
            Color(*theme.COLOR_PANEL)
        img = Image(source=source, allow_stretch=True, keep_ratio=False,
                    size_hint=(1, 1))
        self.add_widget(img)

    def on_release(self):
        if self.on_clicked:
            self.on_clicked(self.image_row)


class NotePanel(BoxLayout):
    """单个标注区域的笔记栏。"""

    def __init__(self, region, note, index=0, on_text=None, on_toggle=None, on_delete=None,
                 on_activate=None, on_label=None, on_add_image=None, on_image_clicked=None,
                 database=None, on_layout=None, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(4), padding=dp(6), **kw)
        self.region = region
        self.note = note
        self.index = index
        self.on_text = on_text
        self.on_toggle = on_toggle
        self.on_delete = on_delete
        self.on_activate = on_activate
        self.on_label = on_label
        self.on_add_image = on_add_image
        self.on_image_clicked = on_image_clicked
        self.on_layout = on_layout
        self.db = database

        # 折叠/展开时的高度常量：折叠高度必须完整覆盖标题行与上下内边距，
        # 否则标题行中的按钮会被父布局挤压、裁剪而无法点击。
        self._pad = dp(6)
        self._spacing = dp(4)
        self._header_height = dp(40)
        self._body_height = dp(190)

        self._save_trigger = Clock.create_trigger(self._flush_text, 0.6)
        self._label_trigger = Clock.create_trigger(self._flush_label, 0.6)

        with self.canvas.before:
            Color(*theme.COLOR_PANEL_ALT)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
        self.bind(pos=self._sync, size=self._sync)

        # 标题行：序号（只读）+ 可编辑标签输入框（写回 region.label）
        header = BoxLayout(orientation="horizontal", size_hint_y=None,
                           height=self._header_height, spacing=self._spacing)
        self.index_label = make_label(f"区域 {self.index + 1}", bold=True, size_hint_x=None,
                                      width=dp(58))
        header.add_widget(self.index_label)

        self.label_input = TextInput(
            text=self.region.get("label") or "",
            hint_text="标签，如：第2步",
            multiline=False,
            size_hint_x=1,
            background_color=theme.COLOR_PANEL,
            foreground_color=theme.COLOR_TEXT,
            cursor_color=theme.COLOR_ACCENT,
            padding=[dp(8), dp(10)],
            font_size=sp(15),
        )
        self.label_input.bind(text=lambda *_: self._label_trigger())
        self.label_input.bind(focus=self._on_label_focus)
        header.add_widget(self.label_input)

        self.toggle_btn = TouchButton(text="收起", bg=theme.COLOR_PANEL, size_hint_x=None,
                                      width=dp(64), height=self._header_height)
        self.toggle_btn.bind(on_release=lambda *_: self._toggle())
        header.add_widget(self.toggle_btn)

        self.del_btn = TouchButton(text="删除", bg=theme.COLOR_DANGER, size_hint_x=None,
                                   width=dp(60), height=dp(40))
        self.del_btn.bind(on_release=lambda *_: self._delete())
        header.add_widget(self.del_btn)
        self.add_widget(header)

        # 正文
        self.body = TextInput(
            text=(note or {}).get("content", ""),
            multiline=True,
            size_hint_y=None,
            height=self._body_height,
            background_color=theme.COLOR_PANEL,
            foreground_color=theme.COLOR_TEXT,
            cursor_color=theme.COLOR_ACCENT,
            hint_text="写下解题思路、总结或备注…",
            padding=[dp(8), dp(8)],
            font_size=sp(15),
        )
        self.body.bind(text=lambda *_: self._save_trigger())
        self.body.bind(focus=self._on_focus)
        self.add_widget(self.body)

        # 附加图片：紧凑“添加图片”按钮 + 固定高度横向缩略图条
        add_btn_h = dp(32)
        thumb_strip_h = dp(76)
        # 保存原始高度，折叠后需要逐个恢复附件子项的高度。
        self._add_btn_height = add_btn_h
        self._thumb_strip_height = thumb_strip_h
        self._attach_height = add_btn_h + dp(4) + thumb_strip_h
        # 折叠时标题行占满面板：标题高度 + 上下内边距，且无子项间距。
        self._collapsed_height = self._header_height + self._pad * 2
        # 展开时标题行 + 正文 + 附件 + 两个间距 + 上下内边距。
        self._expanded_height = (self._collapsed_height + self._body_height
                                 + self._attach_height + self._spacing * 2)

        self.attachments = BoxLayout(orientation="vertical", size_hint_y=None,
                                     height=self._attach_height, spacing=dp(4))
        self.add_image_btn = TouchButton(text="添加图片", bg=theme.COLOR_PANEL,
                                         size_hint_x=None, size_hint_y=None,
                                         width=dp(96), height=add_btn_h)
        self.add_image_btn.bind(on_release=lambda *_: self._add_image())
        self.attachments.add_widget(self.add_image_btn)

        self.thumb_scroll = ScrollView(do_scroll_x=True, do_scroll_y=False,
                                       bar_width=dp(3), size_hint_y=None,
                                       height=thumb_strip_h)
        self.thumb_container = BoxLayout(orientation="horizontal", size_hint_x=None,
                                         size_hint_y=None, height=thumb_strip_h,
                                         spacing=dp(4))
        self.thumb_container.bind(minimum_width=self.thumb_container.setter("width"))
        self.thumb_scroll.add_widget(self.thumb_container)
        self.attachments.add_widget(self.thumb_scroll)
        self.add_widget(self.attachments)

        self.images = []
        self._load_images()

        self.collapsed = bool((note or {}).get("collapsed", 0))
        self._apply_collapsed()

    # ------------------------------------------------------------- 文本
    def set_label(self, label):
        """更新区域标签：同步到可编辑控件与 region 数据。"""
        label = label or ""
        self.region["label"] = label
        if self.label_input.text != label:
            self.label_input.text = label

    def _on_focus(self, inst, value):
        if value and self.on_activate:
            self.on_activate(self.region["id"])

    def _on_label_focus(self, inst, value):
        # 失焦立即落库，避免延迟保存丢失
        if not value:
            self._label_trigger.cancel()
            self._flush_label()

    def _flush_text(self, *a):
        if self.on_text:
            self.on_text(self.region["id"], self.body.text)

    def _flush_label(self, *a):
        label = self.label_input.text.strip()
        self.region["label"] = label
        if self.on_label:
            self.on_label(self.region["id"], label)

    def flush(self):
        """立即冲刷待保存的笔记正文与标签（用于切后台 / 退出时）。"""
        self._save_trigger.cancel()
        self._label_trigger.cancel()
        self._flush_text()
        self._flush_label()

    # ------------------------------------------------------------- 图片
    def _load_images(self):
        """从数据库加载该笔记的附加图片并刷新缩略图条。"""
        rows = []
        note = self.note
        if note is None and self.db is not None:
            try:
                note = self.db.get_note_for_region(self.region["id"])
                self.note = note
            except Exception:  # noqa: BLE001
                note = None
        note_id = (note or {}).get("id")
        if self.db is not None and note_id is not None:
            try:
                rows = self.db.list_note_images(note_id)
            except Exception:  # noqa: BLE001
                rows = []
        self.images = rows or []
        self._refresh_thumbnail_strip()

    def _thumbnail_source(self, original_path, file_name):
        """优先使用 thumbs 缓存，生成失败则回退原图。"""
        try:
            cached = os.path.join(
                config.get_thumbs_dir(),
                os.path.splitext(file_name)[0] + ".jpg",
            )
            if os.path.isfile(cached):
                return cached
        except Exception:  # noqa: BLE001
            pass
        try:
            generated = importer.ensure_thumbnail(original_path)
            if generated and os.path.isfile(generated):
                return generated
        except Exception:  # noqa: BLE001
            pass
        return original_path

    def _refresh_thumbnail_strip(self):
        self.thumb_container.clear_widgets()
        for row in self.images:
            file_name = (row or {}).get("file_name") or ""
            if not file_name:
                continue
            try:
                original = os.path.join(config.get_note_images_dir(), file_name)
                if not os.path.isfile(original):
                    continue
                source = self._thumbnail_source(original, file_name)
                tile = _ThumbTile(row, source, on_clicked=self._image_clicked)
                self.thumb_container.add_widget(tile)
            except Exception:  # noqa: BLE001
                continue
        # 折叠期间刷新图片列表时，新生成的缩略图按钮也必须保持禁用/隐藏。
        if getattr(self, "collapsed", False):
            self._set_thumbnail_tiles_state(True)

    def refresh_images(self):
        """重新读取数据库中的附加图片（供外部刷新缩略图条）。"""
        self._load_images()

    def _add_image(self):
        if self.on_add_image:
            self.on_add_image(self.region["id"])

    def _image_clicked(self, image_row):
        if self.on_image_clicked:
            self.on_image_clicked(image_row)

    # ------------------------------------------------------- 收起/展开
    def _set_thumbnail_tiles_state(self, collapsed):
        """折叠时禁用并隐藏缩略图按钮，避免其拦截标题栏点击。"""
        for tile in self.thumb_container.children:
            try:
                tile.disabled = collapsed
                tile.opacity = 0 if collapsed else 1
            except Exception:  # noqa: BLE001
                continue

    def _apply_collapsed(self):
        if self.collapsed:
            # 折叠：正文、附件及缩略图子项全部隐藏并禁用，
            # 避免固定高度的子项溢出到标题行并拦截“展开”按钮的点击。
            self.body.opacity = 0
            self.body.disabled = True
            self.body.height = 0
            self.attachments.opacity = 0
            self.attachments.disabled = True
            self.attachments.height = 0
            self.add_image_btn.opacity = 0
            self.add_image_btn.disabled = True
            self.add_image_btn.height = 0
            self.thumb_scroll.opacity = 0
            self.thumb_scroll.disabled = True
            self.thumb_scroll.height = 0
            self.thumb_container.opacity = 0
            self.thumb_container.height = 0
            self._set_thumbnail_tiles_state(True)
            self.spacing = 0
            self.height = self._collapsed_height
            self.toggle_btn.text = "展开"
        else:
            # 展开：恢复正文、附件、缩略图及间距与高度。
            self.body.opacity = 1
            self.body.disabled = False
            self.body.height = self._body_height
            self.attachments.opacity = 1
            self.attachments.disabled = False
            self.attachments.height = self._attach_height
            self.add_image_btn.opacity = 1
            self.add_image_btn.disabled = False
            self.add_image_btn.height = self._add_btn_height
            self.thumb_scroll.opacity = 1
            self.thumb_scroll.disabled = False
            self.thumb_scroll.height = self._thumb_strip_height
            self.thumb_container.opacity = 1
            self.thumb_container.height = self._thumb_strip_height
            self._set_thumbnail_tiles_state(False)
            self.spacing = self._spacing
            self.height = self._expanded_height
            self.toggle_btn.text = "收起"

    def _toggle(self):
        self.collapsed = not self.collapsed
        self._apply_collapsed()
        if self.on_layout:
            self.on_layout()
        if self.on_toggle:
            self.on_toggle(self.region["id"], self.collapsed)

    def _delete(self):
        if self.on_delete:
            self.on_delete(self.region["id"])

    def _sync(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size


class NotesPanel(BoxLayout):
    """右侧笔记栏集合，可整体收起为一个窄条。"""

    def __init__(self, on_text=None, on_toggle=None, on_delete=None, on_expand=None,
                 on_label=None, on_add_image=None, on_image_clicked=None,
                 database=None, **kw):
        super().__init__(orientation="vertical", spacing=dp(6), padding=dp(6),
                         size_hint_x=None, width=dp(330), **kw)
        self.on_text = on_text
        self.on_toggle = on_toggle
        self.on_delete = on_delete
        self.on_expand = on_expand
        self.on_label = on_label
        self.on_add_image = on_add_image
        self.on_image_clicked = on_image_clicked
        self.database = database
        self.panel_open = True

        with self.canvas.before:
            Color(*theme.COLOR_PANEL)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
        self.bind(pos=self._sync, size=self._sync)

        self.header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44),
                                spacing=dp(6))
        self.header.add_widget(make_label("标注笔记", bold=True, size_hint_x=1, font_size=sp(17)))
        self.collapse_btn = TouchButton(text="收起", bg=theme.COLOR_PANEL_ALT, size_hint_x=None,
                                        width=dp(80), height=dp(40))
        self.collapse_btn.bind(on_release=lambda *_: self.set_open(False, notify=True))
        self.header.add_widget(self.collapse_btn)
        self.add_widget(self.header)

        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.container = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8),
                                   padding=[0, dp(4)])
        self.container.bind(minimum_height=self.container.setter("height"))
        self.scroll.add_widget(self.container)
        self.add_widget(self.scroll)

        self.empty_hint = make_label("在图片上框选区域后，\n此处会生成对应笔记栏。",
                                     color=theme.COLOR_MUTED, halign="center", size_hint_y=None,
                                     height=dp(80))
        self.container.add_widget(self.empty_hint)

        # 收起后的窄条按钮
        self.expand_btn = TouchButton(text="展开\n笔记", bg=theme.COLOR_ACCENT_SOFT, size_hint_x=None,
                                      width=dp(44), height=dp(120))
        self.expand_btn.bind(on_release=lambda *_: self.set_open(True, notify=True))
        self.expand_btn.size_hint_y = None

    # ---------------------------------------------------------- 整体收起
    def set_open(self, flag, notify=False):
        self.panel_open = flag
        self.header.opacity = 1 if flag else 0
        self.header.disabled = not flag
        self.scroll.opacity = 1 if flag else 0
        self.scroll.disabled = not flag
        self.empty_hint.opacity = 1 if flag else 0
        if flag:
            self.width = dp(330)
            if self.expand_btn.parent:
                self.remove_widget(self.expand_btn)
            if self.header.parent is None:
                self.add_widget(self.header, index=0)
            if self.scroll.parent is None:
                self.add_widget(self.scroll)
        else:
            self.width = dp(44)
            if self.header.parent:
                self.remove_widget(self.header)
            if self.scroll.parent:
                self.remove_widget(self.scroll)
            if self.expand_btn.parent is None:
                self.add_widget(self.expand_btn)
        if notify and self.on_expand:
            self.on_expand(flag)

    # ------------------------------------------------------------ 数据
    def load(self, panels):
        """panels: list[(region, note, index)]"""
        self.container.clear_widgets()
        if not panels:
            self.container.add_widget(self.empty_hint)
            return
        for region, note, index in panels:
            panel = NotePanel(region, note, index=index, on_text=self.on_text,
                              on_toggle=self.on_toggle, on_delete=self.on_delete,
                              on_label=self.on_label, on_activate=self._noop,
                              on_add_image=self.on_add_image,
                              on_image_clicked=self.on_image_clicked,
                              database=self.database, on_layout=self._refresh_layout)
            self.container.add_widget(panel)

    def _refresh_layout(self, *a):
        """单个笔记栏折叠/展开后刷新滚动容器，避免面板重叠或点击区域残留。"""
        self.container.do_layout()
        self.scroll.update_from_scroll()

    def flush_all(self):
        """立即冲刷所有笔记栏的待保存内容。"""
        for child in self.container.children:
            if isinstance(child, NotePanel):
                child.flush()

    def refresh_images(self, region_id=None):
        """刷新指定区域（或全部区域）笔记的缩略图条。"""
        for child in self.container.children:
            if isinstance(child, NotePanel):
                if region_id is None or child.region.get("id") == region_id:
                    child.refresh_images()

    def _noop(self, *a):
        pass

    def _sync(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size
