"""可交互标注画布。

功能：
- 显示图片（保持宽高比居中）。
- 框选模式：手指/触控笔拖拽创建矩形区域。
- 浏览模式：点选已有标注框；拖拽移动；拖动右下角手柄缩放；点 ✕ 删除。
- 坐标以「归一化坐标」存储（0~1，y 轴自下向上），与显示尺寸无关，横竖屏切换不丢失。
"""
from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from . import theme

MIN_NORM = 0.01      # 最小框大小（归一化）；像素尺寸在实例内用 dp() 计算，避免导入期依赖窗口


class AnnotationCanvas(Widget):
    def __init__(self, on_select=None, on_create=None, on_geometry=None, on_delete=None, **kw):
        super().__init__(**kw)
        self.texture = None
        self.regions = []          # list[dict]，含 id/x/y/w/h/label
        self.selected_id = None
        self.select_mode = False
        self._drag = None
        self._resize = None
        self._pending_delete = None
        self._label_cache = {}

        # 像素尺寸延迟到实例化时计算（此时窗口已存在）
        self.handle = dp(26)   # 缩放手柄点击半径
        self.del_r = dp(20)    # 删除按钮半径

        self.on_select = on_select
        self.on_create = on_create
        self.on_geometry = on_geometry
        self.on_delete = on_delete

        self.bind(pos=self._redraw, size=self._redraw)

    # --------------------------------------------------------------- 数据
    def set_image(self, path):
        self.texture = None
        if path:
            try:
                from .. import importer

                # 显示前降采样到最大纹理尺寸以内，避免超大图纹理上传失败/白屏/OOM（item 7）
                self.texture = CoreImage(importer.ensure_display_image(path)).texture
            except Exception:  # noqa: BLE001
                self.texture = None
        self._redraw()

    def set_regions(self, regions):
        self.regions = list(regions)
        self._redraw()

    def set_select_mode(self, flag):
        self.select_mode = flag
        self._redraw()

    def select(self, region_id):
        self.selected_id = region_id
        self._redraw()

    # ------------------------------------------------------- 坐标换算
    def fit_rect(self):
        x, y, w, h = self.x, self.y, self.width, self.height
        if not self.texture or w <= 2 or h <= 2:
            return (x, y, w, h)
        tw, th = self.texture.size
        if th == 0 or tw == 0:
            return (x, y, w, h)
        ar = tw / th
        war = w / h
        if war > ar:
            nh = h
            nw = h * ar
            return (x + (w - nw) / 2, y, nw, nh)
        nw = w
        nh = w / ar
        return (x, y + (h - nh) / 2, nw, nh)

    def to_widget(self, nx, ny):
        x, y, w, h = self.fit_rect()
        return (x + nx * w, y + (1.0 - ny) * h)

    def to_norm(self, px, py):
        x, y, w, h = self.fit_rect()
        if w <= 0 or h <= 0:
            return 0.0, 0.0
        return ((px - x) / w, 1.0 - (py - y) / h)

    def _region_widget_rect(self, r):
        x0, y0 = self.to_widget(r["x"], r["y"] + r["h"])
        x1, y1 = self.to_widget(r["x"] + r["w"], r["y"])
        return (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))

    def _get(self, rid):
        for r in self.regions:
            if r["id"] == rid:
                return r
        return None

    # ------------------------------------------------------------- 绘制
    def _redraw(self, *a):
        self.canvas.clear()
        with self.canvas:
            Color(*theme.COLOR_CANVAS_BACK)
            Rectangle(pos=self.pos, size=self.size)
            rect = self.fit_rect()
            if self.texture:
                Color(1, 1, 1, 1)
                Rectangle(texture=self.texture, pos=(rect[0], rect[1]), size=(rect[2], rect[3]))

        # 已有标注框
        for idx, r in enumerate(self.regions):
            wx, wy, ww, wh = self._region_widget_rect(r)
            selected = (r["id"] == self.selected_id)
            col = theme.COLOR_ACCENT if selected else theme.COLOR_ACCENT_SOFT
            with self.canvas:
                Color(*col)
                Line(rectangle=(wx, wy, ww, wh), width=dp(1.4) if not selected else dp(2.4))
            self._draw_badge(idx + 1, wx, wy + wh, col)

            if selected:
                # 缩放手柄（右下角）
                with self.canvas:
                    Color(1, 1, 1, 0.9)
                    Rectangle(pos=(wx + ww - dp(7), wy - dp(7)), size=(dp(14), dp(14)))
                # 删除按钮（右上角外）
                dx, dy = wx + ww + dp(6), wy + wh + dp(6)
                with self.canvas:
                    Color(*theme.COLOR_DANGER)
                    RoundedRectangle(pos=(dx - self.del_r, dy - self.del_r), size=(self.del_r * 2, self.del_r * 2),
                                     radius=[self.del_r])
                self._draw_badge("✕", dx, dy, (1, 1, 1, 1), center=True)

        # 正在拖拽的新框
        if self._drag and self._drag.get("cur"):
            (sx, sy), (cx, cy) = self._drag["start"], self._drag["cur"]
            with self.canvas:
                Color(*theme.COLOR_ACCENT)
                Line(rectangle=(min(sx, cx), min(sy, cy), abs(cx - sx), abs(cy - sy)), width=dp(2))

    def _draw_badge(self, text, x, y, color, center=False):
        key = (str(text), tuple(color))
        tex = self._label_cache.get(key)
        if tex is None:
            lbl = CoreLabel(text=str(text), font_size=dp(14))
            lbl.refresh()
            tex = lbl.texture
            self._label_cache[key] = tex
        if tex is None:
            return
        tw, th = tex.size
        bx = x - tw / 2 if center else x
        by = y - th / 2 if center else y
        with self.canvas:
            Color(*color)
            Rectangle(texture=tex, pos=(bx, by), size=(tw, th))

    # ------------------------------------------------------------- 触控
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False

        if self.select_mode:
            self._drag = {"start": touch.pos, "cur": touch.pos}
            return True

        # 1) 已选中框的删除按钮 / 缩放手柄
        sel = self._get(self.selected_id) if self.selected_id is not None else None
        if sel:
            wx, wy, ww, wh = self._region_widget_rect(sel)
            dx, dy = wx + ww + dp(6), wy + wh + dp(6)
            if abs(touch.x - dx) <= self.del_r + dp(6) and abs(touch.y - dy) <= self.del_r + dp(6):
                self._pending_delete = sel["id"]
                return True
            if abs(touch.x - (wx + ww)) <= self.handle and abs(touch.y - wy) <= self.handle:
                self._resize = {"id": sel["id"], "orig": dict(sel)}
                return True

        # 2) 命中测试（自上而下）
        hit = None
        for r in reversed(self.regions):
            wx, wy, ww, wh = self._region_widget_rect(r)
            if wx <= touch.x <= wx + ww and wy <= touch.y <= wy + wh:
                hit = r
                break

        if hit:
            self.selected_id = hit["id"]
            self._drag = {"move": hit["id"], "start": touch.pos, "orig": dict(hit)}
            if self.on_select:
                self.on_select(hit["id"])
            self._redraw()
            return True

        self.selected_id = None
        if self.on_select:
            self.on_select(None)
        self._redraw()
        return True

    def on_touch_move(self, touch):
        if self._drag and self._drag.get("move") is not None:
            rid = self._drag["move"]
            orig = self._drag["orig"]
            sx, sy = self._drag["start"]
            r = self._get(rid)
            if r:
                fx = self.fit_rect()[2] or 1
                fy = self.fit_rect()[3] or 1
                nx = _clamp(orig["x"] + (touch.x - sx) / fx, 0, 1 - r["w"])
                ny = _clamp(orig["y"] + (touch.y - sy) / fy, 0, 1 - r["h"])
                r["x"], r["y"] = nx, ny
                self._redraw()
            return True

        if self._resize:
            rid = self._resize["id"]
            orig = self._resize["orig"]
            r = self._get(rid)
            if r:
                fx = self.fit_rect()[2] or 1
                fy = self.fit_rect()[3] or 1
                # 右下角拖拽：改 w/h（左上角固定）
                nx2, ny2 = self.to_norm(touch.x, touch.y)
                w = _clamp(nx2 - orig["x"], MIN_NORM, 1 - orig["x"])
                h = _clamp(orig["y"] + orig["h"] - ny2, MIN_NORM, 1 - orig["y"])
                r["w"], r["h"] = w, h
                r["y"] = _clamp(orig["y"] + orig["h"] - h, 0, 1 - h)
                self._redraw()
            return True

        if self._drag is not None and "cur" in self._drag:
            self._drag["cur"] = touch.pos
            self._redraw()
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        # 删除
        if getattr(self, "_pending_delete", None) is not None:
            rid = self._pending_delete
            self._pending_delete = None
            if self.on_delete:
                self.on_delete(rid)
            return True

        # 移动结束
        if self._drag and self._drag.get("move") is not None:
            r = self._get(self._drag["move"])
            if r and self.on_geometry:
                self.on_geometry(r["id"], r["x"], r["y"], r["w"], r["h"])
            self._drag = None
            return True

        # 缩放结束
        if self._resize:
            r = self._get(self._resize["id"])
            if r and self.on_geometry:
                self.on_geometry(r["id"], r["x"], r["y"], r["w"], r["h"])
            self._resize = None
            return True

        # 新建框
        if self._drag is not None and "cur" in self._drag:
            sx, sy = self._drag["start"]
            ex, ey = touch.pos
            self._drag = None
            self._redraw()
            if abs(ex - sx) > dp(16) and abs(ey - sy) > dp(16):
                x0, y0 = self.to_norm(sx, sy)
                x1, y1 = self.to_norm(ex, ey)
                x = _clamp(min(x0, x1), 0, 1)
                y = _clamp(min(y0, y1), 0, 1)
                w = _clamp(abs(x1 - x0), MIN_NORM, 1 - x)
                h = _clamp(abs(y1 - y0), MIN_NORM, 1 - y)
                if self.on_create:
                    self.on_create(x, y, w, h)
            return True

        return super().on_touch_up(touch)


def _clamp(v, lo, hi):
    if hi < lo:
        hi = lo
    return max(lo, min(hi, v))
