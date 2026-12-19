"""通用 UI 组件。"""
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.label import Label

from . import theme


def make_label(text="", **kw):
    kw.setdefault("color", theme.COLOR_TEXT)
    kw.setdefault("font_size", sp(16))
    kw.setdefault("halign", "left")
    kw.setdefault("valign", "middle")
    lbl = Label(text=text, **kw)
    # 让 text_size 跟随宽度以实现换行/对齐
    lbl.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, w.height)))
    return lbl


class TouchButton(Button):
    """触控友好的按钮：加大最小高度、统一配色。"""

    def __init__(self, text="", bg=theme.COLOR_PANEL_ALT, fg=theme.COLOR_TEXT, **kw):
        super().__init__(text=text, **kw)
        self.font_size = sp(16)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = fg
        self.size_hint_y = None
        self.height = kw.get("height", dp(48))
        if self.width < dp(88) and self.size_hint_x is None:
            self.width = dp(88)
        self._bg = bg
        with self.canvas.before:
            self._color = Color(*bg)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def set_bg(self, bg):
        self._bg = bg
        self._color.rgba = bg


class ImageCard(ButtonBehavior, BoxLayout):
    """图片卡片（缩略图 + 标题 + 学科/时间）。点击打开查看。"""

    def __init__(self, image_rec, on_open=None, on_edit=None, **kw):
        super().__init__(orientation="vertical", padding=dp(8), spacing=dp(6), **kw)
        self.image_rec = image_rec
        self.on_open = on_open
        self.on_edit = on_edit
        self.size_hint_y = None
        self.height = dp(230)
        with self.canvas.before:
            Color(*theme.COLOR_PANEL)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._sync, size=self._sync)

        thumb = image_rec.get("_thumb")
        img = Image(source=thumb if thumb else "", allow_stretch=True, keep_ratio=True,
                    size_hint_y=0.62)
        self.add_widget(img)

        title = make_label(image_rec.get("title") or "未命名", bold=True, size_hint_y=None,
                           height=dp(26))
        title.shorten = True
        title.shorten_from = "right"
        self.add_widget(title)

        subject = image_rec.get("subject", "未分类")
        sub_field = image_rec.get("sub_field") or ""
        category = f"{subject} · {sub_field}" if sub_field else subject
        meta = make_label(f"{category} · {image_rec.get('created_at', '')}",
                          color=theme.COLOR_MUTED, font_size=sp(13), size_hint_y=None, height=dp(22))
        self.add_widget(meta)

        if image_rec.get("ocr_text"):
            flag = make_label("已识别文字", color=theme.COLOR_ACCENT, font_size=sp(12),
                              size_hint_y=None, height=dp(18))
            self.add_widget(flag)

        actions = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(34))
        edit = TouchButton(text="编辑", size_hint_x=None, size_hint_y=None,
                           width=dp(72), height=dp(32))
        edit.bind(on_release=lambda *_: self.on_edit and self.on_edit(self.image_rec["id"]))
        actions.add_widget(edit)
        actions.add_widget(BoxLayout())
        self.add_widget(actions)

    def _sync(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def on_release(self):
        if self.on_open:
            self.on_open(self.image_rec["id"])
