"""侧边笔记栏。

每个标注框对应一个笔记栏（NotePanel），支持编辑、删除、收起、展开。
整个面板（NotesPanel）也可整体收起为一个窄条，不遮挡图片主体。
"""
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from . import theme
from .widgets import TouchButton, make_label

# 像素尺寸在实例内用 dp() 计算，避免导入期依赖窗口


class NotePanel(BoxLayout):
    """单个标注区域的笔记栏。"""

    def __init__(self, region, note, index=0, on_text=None, on_toggle=None, on_delete=None,
                 on_activate=None, on_label=None, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(4), padding=dp(6), **kw)
        self.region = region
        self.note = note
        self.index = index
        self.on_text = on_text
        self.on_toggle = on_toggle
        self.on_delete = on_delete
        self.on_activate = on_activate
        self.on_label = on_label

        self._save_trigger = Clock.create_trigger(self._flush_text, 0.6)
        self._label_trigger = Clock.create_trigger(self._flush_label, 0.6)

        with self.canvas.before:
            Color(*theme.COLOR_PANEL_ALT)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
        self.bind(pos=self._sync, size=self._sync)

        # 标题行：序号（只读）+ 可编辑标签输入框（写回 region.label）
        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(4))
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

        self.toggle_btn = TouchButton(text="▾", bg=theme.COLOR_PANEL, size_hint_x=None,
                                      width=dp(48), height=dp(40))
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
            height=dp(190),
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

    # ------------------------------------------------------- 收起/展开
    def _apply_collapsed(self):
        if self.collapsed:
            self.body.opacity = 0
            self.body.disabled = True
            self.body.height = 0
            self.height = dp(52)
            self.toggle_btn.text = "▸"
        else:
            self.body.opacity = 1
            self.body.disabled = False
            self.body.height = dp(190)
            self.height = dp(52) + dp(190) + dp(8)
            self.toggle_btn.text = "▾"

    def _toggle(self):
        self.collapsed = not self.collapsed
        self._apply_collapsed()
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
                 on_label=None, **kw):
        super().__init__(orientation="vertical", spacing=dp(6), padding=dp(6),
                         size_hint_x=None, width=dp(330), **kw)
        self.on_text = on_text
        self.on_toggle = on_toggle
        self.on_delete = on_delete
        self.on_expand = on_expand
        self.on_label = on_label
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
        self.expand_btn = TouchButton(text="▸\n笔\n记", bg=theme.COLOR_ACCENT_SOFT, size_hint_x=None,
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
                              on_label=self.on_label, on_activate=self._noop)
            self.container.add_widget(panel)

    def flush_all(self):
        """立即冲刷所有笔记栏的待保存内容。"""
        for child in self.container.children:
            if isinstance(child, NotePanel):
                child.flush()

    def _noop(self, *a):
        pass

    def _sync(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size
