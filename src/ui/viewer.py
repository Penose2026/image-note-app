"""图片查看 / 标注 / 笔记界面。"""
import os
import shutil
import uuid

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.logger import Logger
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from .. import android_utils, config, importer, ocr
from . import theme
from .canvas import AnnotationCanvas
from .notes import NotesPanel
from .wallpaper import WallpaperLayer
from .widgets import ThemedSpinnerOption, TouchButton, make_label

NOTE_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class ViewerScreen(Screen):
    def __init__(self, database, on_back=None, appearance=None, **kw):
        super().__init__(name="viewer", **kw)
        self.db = database
        self.on_back = on_back
        self.appearance = appearance
        self.image_id = None
        self.image_rec = None
        self.regions = []
        self._suppress_note_save = False

        # 壁纸层铺在最底层（画布区域自身有底板，工具栏/笔记栏透出壁纸）
        self.wallpaper_layer = WallpaperLayer(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.add_widget(self.wallpaper_layer)

        root = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        root.bind(pos=self._sync_bg, size=self._sync_bg)
        self._root = root

        root.add_widget(self._build_toolbar())
        body = BoxLayout(orientation="horizontal", spacing=dp(8))
        self.canvas_widget = AnnotationCanvas(
            on_select=self._on_region_selected,
            on_create=self._on_region_created,
            on_geometry=self._on_region_geometry,
            on_delete=self._on_region_delete,
        )
        body.add_widget(self.canvas_widget)

        self.notes_panel = NotesPanel(
            database=self.db,
            on_text=self._on_note_text,
            on_toggle=self._on_note_toggle,
            on_delete=self._on_region_delete,
            on_label=self._on_note_label,
            on_add_image=self._on_note_add_image,
            on_image_clicked=self._on_note_image_clicked,
        )
        body.add_widget(self.notes_panel)

        root.add_widget(body)
        self.add_widget(root)
        self.apply_wallpaper()

    def _sync_bg(self, *a):
        """壁纸层铺满整个界面。"""
        self.wallpaper_layer.pos = self._root.pos
        self.wallpaper_layer.size = self._root.size

    def _sync_toolbar(self, *a):
        """工具栏半透明底衬跟随位置/尺寸。"""
        self._toolbar_bg.pos = self._toolbar.pos
        self._toolbar_bg.size = self._toolbar.size

    def apply_wallpaper(self) -> None:
        """按当前外观设置刷新壁纸层。"""
        if not self.appearance:
            return
        path = self.appearance.wallpaper_source()
        if path:
            self.wallpaper_layer.set_wallpaper(self.appearance.wallpaper_id, path)
        else:
            self.wallpaper_layer.clear()
        alpha = max(0.0, min(1.0, float(self.appearance.scrim_alpha)))
        self.wallpaper_layer.set_scrim_alpha(alpha)
        self.wallpaper_layer.refresh_colors()

    # --------------------------------------------------------------- UI
    def _build_toolbar(self):
        bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(6))
        # 半透明底衬：工具栏文字压在壁纸上仍需清晰可读
        with bar.canvas.before:
            Color(*theme.COLOR_PANEL)
            self._toolbar_bg = Rectangle(pos=bar.pos, size=bar.size)
        bar.bind(pos=self._sync_toolbar, size=self._sync_toolbar)
        self._toolbar = bar

        back = TouchButton(text="← 返回", size_hint_x=None, width=dp(92))
        back.bind(on_release=lambda *_: self._back())
        bar.add_widget(back)

        self.title_label = make_label("", bold=True, font_size=sp(17), size_hint_x=1)
        self.title_label.shorten = True
        bar.add_widget(self.title_label)

        rename = TouchButton(text="改名", size_hint_x=None, width=dp(72))
        rename.bind(on_release=lambda *_: self._rename())
        bar.add_widget(rename)

        self.subject_spinner = Spinner(text=config.DEFAULT_SUBJECT, values=config.SUBJECTS,
                                       size_hint=(None, None), size=(dp(110), dp(44)),
                                       background_color=theme.COLOR_PANEL_ALT,
                                       color=theme.COLOR_TEXT, font_size=sp(15),
                                       option_cls=ThemedSpinnerOption)
        self.subject_spinner.bind(text=self._on_subject_change)
        bar.add_widget(self.subject_spinner)

        self.ocr_btn = TouchButton(text="识别文字", size_hint_x=None, width=dp(104))
        self.ocr_btn.bind(on_release=lambda *_: self._run_ocr())
        bar.add_widget(self.ocr_btn)

        self.select_btn = TouchButton(text="框选区域", size_hint_x=None, width=dp(104))
        self.select_btn.bind(on_release=lambda *_: self._toggle_select())
        bar.add_widget(self.select_btn)

        panel_btn = TouchButton(text="笔记栏", size_hint_x=None, width=dp(84))
        panel_btn.bind(on_release=lambda *_: self.notes_panel.set_open(not self.notes_panel.panel_open))
        bar.add_widget(panel_btn)

        del_btn = TouchButton(text="删除图片", bg=theme.COLOR_DANGER, size_hint_x=None, width=dp(104))
        del_btn.bind(on_release=lambda *_: self._confirm_delete_image())
        bar.add_widget(del_btn)
        return bar

    # -------------------------------------------------------------- 载入
    def load(self, image_id):
        self.image_id = image_id
        self.image_rec = self.db.get_image(image_id)
        if not self.image_rec:
            self._back()
            return
        self.title_label.text = self.image_rec.get("title") or "未命名"
        self.subject_spinner.text = self.image_rec.get("subject", config.DEFAULT_SUBJECT)
        self.canvas_widget.set_image(self.image_rec.get("file_path"))
        self.select_btn.set_bg(theme.COLOR_PANEL_ALT)
        self.select_btn.text = "框选区域"
        self.canvas_widget.set_select_mode(False)
        self.use_ocr = None  # 惰性初始化
        self.reload_regions()

    def reload_regions(self):
        # 重建面板前先落盘 0.6s 防抖中的文本编辑，避免刷新丢字。
        try:
            self.notes_panel.flush_all()
        except Exception:  # noqa: BLE001
            pass
        self.regions = self.db.list_regions(self.image_id)
        self.canvas_widget.set_regions(self.regions)
        panels = []
        for idx, region in enumerate(self.regions):
            note = self.db.get_note_for_region(region["id"])
            panels.append((region, note, idx))
        self.notes_panel.load(panels)

    # -------------------------------------------------------- 区域交互
    def _toggle_select(self):
        mode = not self.canvas_widget.select_mode
        self.canvas_widget.set_select_mode(mode)
        self.select_btn.set_bg(theme.COLOR_ACCENT if mode else theme.COLOR_PANEL_ALT)
        self.select_btn.text = "拖拽框选中" if mode else "框选区域"

    def _on_region_created(self, x, y, w, h):
        label = self._detect_handwriting(x, y, w, h)
        rid = self.db.add_region(self.image_id, x, y, w, h, label)
        self.db.add_note(rid, "")
        self.canvas_widget.selected_id = rid
        self.reload_regions()
        self.canvas_widget.select(rid)

    def _on_region_selected(self, region_id):
        pass

    def _on_region_geometry(self, region_id, x, y, w, h):
        self.db.update_region(region_id, x=x, y=y, w=w, h=h)
        for r in self.regions:
            if r["id"] == region_id:
                r.update({"x": x, "y": y, "w": w, "h": h})
                break

    def _on_region_delete(self, region_id):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        content.add_widget(make_label("删除该标注框及其笔记？此操作不可撤销。", halign="center"))
        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(10))
        popup = Popup(title="确认删除", content=content, size_hint=(0.6, 0.32),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_DANGER)
        popup.background_color = theme.sheet_color()

        yes = TouchButton(text="删除", bg=theme.COLOR_DANGER)
        no = TouchButton(text="取消")

        def _yes(*a):
            try:
                self.notes_panel.flush_all()
            except Exception:  # noqa: BLE001
                pass
            try:
                note_images = self.db.list_note_images_for_region(region_id)
            except Exception:  # noqa: BLE001
                Logger.exception("Viewer", "Failed to collect region note images")
                note_images = []
            try:
                self.db.delete_region(region_id)
            except Exception as exc:  # noqa: BLE001
                Logger.exception("Viewer", "Failed to delete region")
                self._toast(f"删除标注框失败：{exc}")
                return
            self._delete_note_image_files(note_images)
            self.canvas_widget.selected_id = None
            popup.dismiss()
            self.reload_regions()

        yes.bind(on_release=_yes)
        no.bind(on_release=lambda *_: popup.dismiss())
        btns.add_widget(no)
        btns.add_widget(yes)
        content.add_widget(btns)
        popup.open()

    # ------------------------------------------------------------ 笔记
    def _on_note_text(self, region_id, text):
        note = self.db.get_note_for_region(region_id)
        if note:
            self.db.update_note(note["id"], content=text)

    def _on_note_label(self, region_id, label):
        self.db.update_region(region_id, label=label)
        for r in self.regions:
            if r["id"] == region_id:
                r["label"] = label
                break

    def _on_note_toggle(self, region_id, collapsed):
        note = self.db.get_note_for_region(region_id)
        if note:
            self.db.update_note(note["id"], collapsed=collapsed)

    # ----------------------------------------------------------- 笔记附图
    def _on_note_add_image(self, region_id):
        """为指定区域的笔记添加一张图片。"""
        note = self.db.get_note_for_region(region_id)
        if note is None:
            self.db.add_note(region_id, "")

        def _after_permission(permissions, grants):
            if android_utils.is_android() and android_utils.pick_file(
                lambda src_path: self._on_note_image_picked(src_path, region_id),
                mime="image/*",
            ):
                return
            self._open_note_image_fallback_picker(region_id)

        android_utils.request_storage_permissions(_after_permission)

    def _on_note_image_picked(self, src_path, region_id):
        """SAF/回退选择器回调：None 表示取消或选择器不可用。"""
        try:
            if not src_path:
                return
            self._import_note_image(src_path, region_id)
        finally:
            # 总是清理系统选择器拷回临时目录的源文件
            try:
                if src_path and os.path.dirname(src_path) == config.get_tmp_dir() and os.path.exists(src_path):
                    os.remove(src_path)
            except OSError:
                pass

    def _note_image_picker_path(self):
        for p in ("/storage/emulated/0/DCIM", "/storage/emulated/0/Pictures",
                  "/storage/emulated/0/Download", "/storage/emulated/0",
                  os.path.expanduser("~")):
            if os.path.isdir(p):
                return p
        return os.path.expanduser("~")

    def _open_note_image_fallback_picker(self, region_id):
        """非安卓 / SAF 不可用时的自绘文件选择器。"""
        from kivy.uix.filechooser import FileChooserListView

        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        fc = FileChooserListView(
            path=self._note_image_picker_path(),
            filters=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
        )
        content.add_widget(fc)

        actions = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(52), spacing=dp(10))
        cancel = TouchButton(text="取消")
        choose = TouchButton(text="选择此图片", bg=theme.COLOR_ACCENT)
        actions.add_widget(cancel)
        actions.add_widget(choose)
        content.add_widget(actions)

        popup = Popup(title="选择图片", content=content, size_hint=(0.94, 0.94),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()
        cancel.bind(on_release=lambda *_: popup.dismiss())

        def _choose(*_a):
            if not fc.selection:
                return
            src = fc.selection[0]
            popup.dismiss()
            Clock.schedule_once(
                lambda *_: self._on_note_image_picked(src, region_id), 0.1
            )

        choose.bind(on_release=_choose)
        popup.open()

    def _import_note_image(self, src_path, region_id):
        """校验、复制到私有目录并写入数据库。"""
        if not src_path or not os.path.isfile(src_path):
            self._toast("图片导入失败：文件不可读。")
            return
        ext = os.path.splitext(src_path)[1].lower()
        if ext not in NOTE_IMAGE_EXTS:
            self._toast("不支持的图片格式（仅支持 png/jpg/jpeg/webp/bmp）。")
            return

        dst = ""
        try:
            note = self.db.get_note_for_region(region_id)
            if note is None:
                note_id = self.db.add_note(region_id, "")
            else:
                note_id = note["id"]

            file_name = uuid.uuid4().hex + ext
            dst = os.path.join(config.get_note_images_dir(), file_name)
            try:
                shutil.copyfile(src_path, dst)
            except Exception:  # noqa: BLE001
                self._remove_file_quietly(dst)
                self._toast("图片导入失败：无法复制文件。")
                return
            try:
                self.db.add_note_image(note_id, file_name)
            except Exception:  # noqa: BLE001
                self._remove_file_quietly(dst)
                self._toast("图片导入失败：无法保存记录。")
                return
        except Exception as exc:  # noqa: BLE001
            self._remove_file_quietly(dst)
            self._toast(f"图片导入失败：{exc}")
            return

        # 刷新缩略图条前先落盘仍在防抖中的正文/标签编辑
        try:
            self.notes_panel.flush_all()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.notes_panel.refresh_images(region_id)
        except Exception:  # noqa: BLE001
            pass

    def _remove_file_quietly(self, path):
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    def _toast(self, msg):
        popup = Popup(title="提示", content=make_label(msg, halign="center"),
                      size_hint=(0.6, 0.3), title_color=theme.COLOR_TEXT,
                      separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()
        popup.open()

    # ------------------------------------------------------- 笔记图片预览
    def _note_popup_size(self, max_w, max_h, width_frac, height_frac):
        """按当前 Window 尺寸夹取弹窗大小（横屏安全）。"""
        win_w = max(1.0, float(Window.width))
        win_h = max(1.0, float(Window.height))
        return (min(max_w, win_w * width_frac), min(max_h, win_h * height_frac))

    def _on_note_image_clicked(self, image_row):
        """缩略图点击：打开大图预览。"""
        file_name = (image_row or {}).get("file_name") or ""
        if not file_name:
            return
        path = os.path.join(config.get_note_images_dir(), file_name)
        if not os.path.isfile(path):
            self._toast("图片文件不存在。")
            return
        try:
            self._open_note_image_preview(image_row, path)
        except Exception as exc:  # noqa: BLE001
            Logger.exception("Viewer", "Failed to open note image preview")
            self._toast(f"打开图片失败：{exc}")

    def _open_note_image_preview(self, image_row, image_path):
        content = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        image_area = ScrollView(do_scroll_x=True, do_scroll_y=True, bar_width=dp(4),
                                size_hint_y=1)
        preview = Image(source=image_path, allow_stretch=True, keep_ratio=True,
                        size_hint=(None, None))
        image_area.add_widget(preview)
        content.add_widget(image_area)

        # 固定高度操作行，固定在图片/滚动区域之外
        actions = BoxLayout(orientation="horizontal", size_hint_y=None,
                            height=dp(52), spacing=dp(6))
        zoom_out = TouchButton(text="缩小", size_hint_y=None, height=dp(42))
        zoom_in = TouchButton(text="放大", size_hint_y=None, height=dp(42))
        delete_btn = TouchButton(text="删除", bg=theme.COLOR_DANGER,
                                 size_hint_y=None, height=dp(42))
        close_btn = TouchButton(text="关闭", size_hint_y=None, height=dp(42))
        for btn in (zoom_out, zoom_in, delete_btn, close_btn):
            actions.add_widget(btn)
        content.add_widget(actions)

        popup_w, popup_h = self._note_popup_size(dp(980), dp(680), 0.94, 0.90)
        popup = Popup(title="笔记图片  1.00×", content=content,
                      size_hint=(None, None), size=(popup_w, popup_h),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()

        zoom = {"value": 1.0}

        def _apply_zoom(*_a):
            value = zoom["value"]
            w = max(1.0, image_area.width) * value
            h = max(1.0, image_area.height) * value
            preview.size = (w, h)

        def _set_zoom(delta):
            zoom["value"] = max(1.0, min(3.0, zoom["value"] + delta))
            _apply_zoom()
            popup.title = f"笔记图片  {zoom['value']:.2f}×"

        image_area.bind(size=_apply_zoom)
        zoom_out.bind(on_release=lambda *_: _set_zoom(-0.25))
        zoom_in.bind(on_release=lambda *_: _set_zoom(0.25))
        delete_btn.bind(on_release=lambda *_: self._confirm_delete_note_image(image_row, popup))
        close_btn.bind(on_release=lambda *_: popup.dismiss())

        popup.open()
        Clock.schedule_once(lambda *_: _apply_zoom(), 0)

    def _confirm_delete_note_image(self, image_row, preview_popup=None):
        image_id = (image_row or {}).get("id")
        file_name = (image_row or {}).get("file_name") or ""
        if image_id is None:
            return
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        content.add_widget(make_label("删除该笔记图片？此操作不可撤销。", halign="center"))
        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52),
                         spacing=dp(10))
        popup_w, popup_h = self._note_popup_size(dp(560), dp(320), 0.72, 0.40)
        popup = Popup(title="确认删除", content=content,
                      size_hint=(None, None), size=(popup_w, popup_h),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_DANGER)
        popup.background_color = theme.sheet_color()
        yes = TouchButton(text="删除", bg=theme.COLOR_DANGER)
        no = TouchButton(text="取消")

        def _yes(*a):
            try:
                self.db.delete_note_image(image_id)
            except Exception as exc:  # noqa: BLE001
                Logger.exception("Viewer", "Failed to delete note image record")
                self._toast(f"删除图片失败：{exc}")
                popup.dismiss()
                return
            self._delete_note_image_files([file_name])
            popup.dismiss()
            if preview_popup is not None:
                preview_popup.dismiss()
            try:
                self.notes_panel.flush_all()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.notes_panel.refresh_images()
            except Exception:  # noqa: BLE001
                pass
            self._toast("已删除笔记图片。")

        yes.bind(on_release=_yes)
        no.bind(on_release=lambda *_: popup.dismiss())
        btns.add_widget(no)
        btns.add_widget(yes)
        content.add_widget(btns)
        popup.open()

    def _delete_note_image_files(self, file_names):
        """尽力删除笔记图片及其缓存缩略图，忽略文件系统错误。"""
        for file_name in file_names or []:
            if not file_name:
                continue
            try:
                path = os.path.join(config.get_note_images_dir(), os.path.basename(file_name))
                importer.delete_image_files(path)
            except Exception:  # noqa: BLE001
                Logger.exception("Viewer", "Failed to delete note image file %s", file_name)

    def flush_notes(self):
        """立即冲刷所有待保存的笔记正文与标签（切后台 / 退出时调用）。"""
        try:
            self.notes_panel.flush_all()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ OCR
    def _handwriting_hint(self, x, y, w, h):
        """对框选区域做手写/打印启发式判别。"""
        try:
            from PIL import Image

            from ..ocr.handwriting import describe_score, estimate_handwriting

            with Image.open(self.image_rec["file_path"]) as im:
                W, H = im.size
                left = int(max(0, x) * W)
                right = int(min(1, x + w) * W)
                top = int((1 - min(1, y + h)) * H)
                bottom = int((1 - max(0, y)) * H)
                if right - left < 8 or bottom - top < 8:
                    return ""
                crop = im.convert("L").crop((left, top, right, bottom))
            # 先降采样到小尺寸再做启发式分析，避免大图裁剪在主线程上耗时过长（item 6）
            if max(crop.size) > 512:
                crop.thumbnail((512, 512))
            res = estimate_handwriting(crop)
            return f"{describe_score(res['score'])} {res['score']:.2f}"
        except Exception:  # noqa: BLE001
            return ""

    def _detect_handwriting(self, x, y, w, h):
        return self._handwriting_hint(x, y, w, h)

    def _run_ocr(self):
        if getattr(self, "use_ocr", None) is None:
            self.use_ocr = ocr.get_backend()
        backend = self.use_ocr
        path = self.image_rec["file_path"]
        self.ocr_btn.text = "识别中…"
        Clock.schedule_once(lambda *_: self._do_ocr(backend, path), 0.05)

    def _do_ocr(self, backend, path):
        try:
            result = backend.recognize(path)
        except Exception as exc:  # noqa: BLE001
            result = ocr.OcrResult(engine="error", ok=False, message=f"识别异常：{exc}")
        self.ocr_btn.text = "识别文字"
        if result.ok and result.text:
            self.db.update_image(self.image_id, ocr_text=result.text,
                                 ocr_meta=result.engine)
        self._show_ocr_popup(result)

    def _show_ocr_popup(self, result):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        info = result.message or f"引擎：{result.engine}"
        content.add_widget(make_label(info, color=theme.COLOR_MUTED, font_size=sp(13),
                                      size_hint_y=None, height=dp(34)))
        editor = TextInput(text=result.text or self.image_rec.get("ocr_text", ""), multiline=True,
                           background_color=theme.COLOR_PANEL_ALT, foreground_color=theme.COLOR_TEXT,
                           cursor_color=theme.COLOR_ACCENT, font_size=sp(15), padding=[dp(8), dp(8)])
        content.add_widget(editor)

        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(8))
        popup = Popup(title="识别结果（可人工校正）", content=content, size_hint=(0.9, 0.85),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()

        save = TouchButton(text="保存校正", bg=theme.COLOR_ACCENT)
        close = TouchButton(text="关闭")

        def _save(*a):
            self.db.update_image(self.image_id, ocr_text=editor.text)
            popup.dismiss()

        save.bind(on_release=_save)
        close.bind(on_release=lambda *_: popup.dismiss())
        btns.add_widget(close)
        btns.add_widget(save)
        content.add_widget(btns)
        popup.open()

    # ---------------------------------------------------------- 元信息
    def _rename(self):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        editor = TextInput(text=self.image_rec.get("title", ""), multiline=False,
                           background_color=theme.COLOR_PANEL_ALT, foreground_color=theme.COLOR_TEXT,
                           padding=[dp(8), dp(8)], font_size=sp(15))
        content.add_widget(editor)
        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(8))
        popup = Popup(title="修改标题", content=content, size_hint=(0.6, 0.32),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()

        def _save(*a):
            self.db.update_image(self.image_id, title=editor.text.strip() or "未命名")
            self.image_rec["title"] = editor.text.strip()
            self.title_label.text = self.image_rec["title"] or "未命名"
            popup.dismiss()

        save = TouchButton(text="保存", bg=theme.COLOR_ACCENT)
        cancel = TouchButton(text="取消")
        save.bind(on_release=_save)
        cancel.bind(on_release=lambda *_: popup.dismiss())
        btns.add_widget(cancel)
        btns.add_widget(save)
        content.add_widget(btns)
        popup.open()

    def _on_subject_change(self, spinner, value):
        if self.image_rec and value in config.SUBJECTS:
            self.db.update_image(self.image_id, subject=value)
            self.image_rec["subject"] = value

    def _confirm_delete_image(self):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        content.add_widget(make_label("删除该图片及其全部识别结果、标注框和笔记？", halign="center"))
        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(10))
        popup = Popup(title="确认删除", content=content, size_hint=(0.62, 0.34),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_DANGER)
        popup.background_color = theme.sheet_color()
        yes = TouchButton(text="删除", bg=theme.COLOR_DANGER)
        no = TouchButton(text="取消")

        def _yes(*a):
            path = self.image_rec.get("file_path")
            try:
                self.notes_panel.flush_all()
            except Exception:  # noqa: BLE001
                pass
            try:
                note_images = self.db.list_note_images_for_image(self.image_id)
            except Exception:  # noqa: BLE001
                Logger.exception("Viewer", "Failed to collect image note images")
                note_images = []
            try:
                self.db.delete_image(self.image_id)
            except Exception as exc:  # noqa: BLE001
                Logger.exception("Viewer", "Failed to delete image")
                self._toast(f"删除图片失败：{exc}")
                return
            self._delete_note_image_files(note_images)
            importer.delete_image_files(path)
            popup.dismiss()
            self._back()

        yes.bind(on_release=_yes)
        no.bind(on_release=lambda *_: popup.dismiss())
        btns.add_widget(no)
        btns.add_widget(yes)
        content.add_widget(btns)
        popup.open()

    def _back(self):
        if self.on_back:
            self.on_back()
