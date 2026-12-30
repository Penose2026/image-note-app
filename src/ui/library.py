"""图片库界面：按学科筛选、搜索、上传、浏览、壁纸与外观设置。"""
import os

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.logger import Logger
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from .. import android_utils, backup, config, db as dbmod, importer
from . import theme
from .appearance_panel import AppearancePopup
from .wallpaper import WallpaperLayer
from .widgets import ImageCard, ThemedSpinnerOption, TouchButton, make_label


class LibraryScreen(Screen):
    def __init__(self, database: "dbmod.Database", on_open_image=None, appearance=None,
                 on_appearance_change=None, **kw):
        super().__init__(name="library", **kw)
        self.db = database
        self.on_open_image = on_open_image
        self.appearance = appearance
        self.on_appearance_change = on_appearance_change
        self.current_subject = "全部"
        self.current_keyword = ""
        self.current_sub_field = ""
        self._subject_buttons = {}
        self._drawer_expanded = False
        self._updating_sub_field_filter = False

        # 壁纸层铺在最底层，其上是各面板（半透明，透出壁纸）
        self.wallpaper_layer = WallpaperLayer(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.add_widget(self.wallpaper_layer)

        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8),
                         size_hint=(1, 1))
        root.bind(pos=self._sync_bg, size=self._sync_bg)
        self._root = root

        root.add_widget(self._build_topbar())
        content = BoxLayout(orientation="horizontal", spacing=dp(8))
        content.add_widget(self._build_drawer())
        library = BoxLayout(orientation="vertical", spacing=dp(8))
        library.add_widget(self._build_subject_bar())
        library.add_widget(self._build_sub_field_filter())
        library.add_widget(self._build_grid())
        content.add_widget(library)
        root.add_widget(content)
        self.add_widget(root)

        self.apply_wallpaper()
        Clock.schedule_once(lambda *_: self.refresh(), 0)

    # ---------------------------------------------------------------- UI
    def _sync_bg(self, *a):
        """壁纸层铺满整个界面。"""
        self.wallpaper_layer.pos = self._root.pos
        self.wallpaper_layer.size = self._root.size

    def _sync_topbar(self, *a):
        """顶栏半透明底衬跟随位置/尺寸。"""
        self._topbar_bg.pos = self._topbar.pos
        self._topbar_bg.size = self._topbar.size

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

    def _build_topbar(self):
        bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(8))
        # 半透明底衬：顶栏文字压在壁纸上仍需清晰可读
        with bar.canvas.before:
            Color(*theme.COLOR_PANEL)
            self._topbar_bg = Rectangle(pos=bar.pos, size=bar.size)
        bar.bind(pos=self._sync_topbar, size=self._sync_topbar)
        self._topbar = bar
        title = make_label("图片笔记", bold=True, font_size=sp(22), size_hint_x=None, width=dp(130))
        bar.add_widget(title)

        self.search = TextInput(
            hint_text="搜索标题或识别文字…", multiline=False, size_hint_y=None, height=dp(44),
            background_color=theme.COLOR_PANEL_ALT, foreground_color=theme.COLOR_TEXT,
            cursor_color=theme.COLOR_ACCENT, padding=[dp(10), dp(8)], font_size=sp(15),
        )
        self.search.bind(text=self._on_search)
        bar.add_widget(self.search)

        upload = TouchButton(text="上传图片", bg=theme.COLOR_ACCENT, size_hint_x=None, width=dp(120))
        upload.bind(on_release=lambda *_: self.open_picker())
        bar.add_widget(upload)

        refresh = TouchButton(text="刷新", size_hint_x=None, width=dp(80))
        refresh.bind(on_release=lambda *_: self.refresh())
        bar.add_widget(refresh)

        return bar

    def _build_drawer(self):
        self._drawer = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(48),
                                 spacing=dp(8))
        self._drawer_toggle = TouchButton(text="›", size_hint_x=1, size_hint_y=None,
                                          height=dp(48))
        self._drawer_toggle.bind(on_release=lambda *_: self._toggle_drawer())
        self._drawer.add_widget(self._drawer_toggle)

        self._appearance_button = TouchButton(text="🎨", size_hint_x=1, size_hint_y=None,
                                              height=dp(48))
        self._appearance_button.bind(on_release=lambda *_: self.open_appearance())
        self._drawer.add_widget(self._appearance_button)

        self._backup_button = TouchButton(text="💾", size_hint_x=1, size_hint_y=None,
                                          height=dp(48))
        self._backup_button.bind(on_release=lambda *_: self._do_backup())
        self._drawer.add_widget(self._backup_button)

        self._restore_button = TouchButton(text="📂", size_hint_x=1, size_hint_y=None,
                                           height=dp(48))
        self._restore_button.bind(on_release=lambda *_: self._restore())
        self._drawer.add_widget(self._restore_button)
        return self._drawer

    def _toggle_drawer(self):
        self._drawer_expanded = not self._drawer_expanded
        self._drawer.width = dp(136 if self._drawer_expanded else 48)
        self._drawer_toggle.text = "‹" if self._drawer_expanded else "›"
        self._appearance_button.text = "🎨 外观" if self._drawer_expanded else "🎨"
        self._backup_button.text = "💾 备份" if self._drawer_expanded else "💾"
        self._restore_button.text = "📂 恢复" if self._drawer_expanded else "📂"

    # ---------------------------------------------------------------- 外观
    def open_appearance(self) -> None:
        """打开壁纸与配色设置面板。"""
        if not self.appearance:
            self._toast("外观设置不可用。")
            return
        popup = AppearancePopup(self.appearance, on_change=self._on_appearance_changed)
        popup.open()

    def _on_appearance_changed(self, rebuild=True) -> None:
        """外观设置变化后的回调：刷新壁纸层，必要时请求重建界面。"""
        self.apply_wallpaper()
        if rebuild and self.on_appearance_change:
            self.on_appearance_change()

    # ---------------------------------------------------------------- 备份
    def _do_backup(self):
        """导出备份：先用系统选择器（SAF）让用户选择保存位置（用户可见）。

        Android 11+ 普通应用无法任意写共享存储，SAF 是官方推荐做法；系统选择器不可用时
        回退到应用外部私有目录（Android/data/<包名>/files/backup）。
        """
        path = backup.export_backup()
        if not path:
            self._toast("备份失败，请检查存储空间。")
            return
        if android_utils.is_android():
            # 系统选择器：成功/失败/取消统一由回调提示，避免重复弹窗
            android_utils.export_via_saf(path, os.path.basename(path), "application/zip",
                                         self._on_backup_exported)
            return
        # 非安卓：直接落在可访问的导出目录
        self._toast(f"备份已导出：\n{path}")

    def _on_backup_exported(self, ok):
        if ok:
            self._toast("备份已导出到你选择的位置。")
        else:
            self._toast("导出已取消或失败。若无法选择位置，可在 "
                        "Android/data/<包名>/files/backup 下找到备份文件。")

    # ---------------------------------------------------------------- 恢复
    def _restore(self):
        """从备份 zip 恢复数据：先关库再覆盖，最后重新打开。"""
        if not android_utils.is_android():
            self._toast("恢复功能依赖系统文件选择器，仅在安卓端可用。")
            return
        # 用 */* 而非 application/zip：部分文件管理器把 zip 报成 octet-stream，
        # 限定 MIME 会导致备份文件在选择器中不可见。
        if not android_utils.pick_file(self._on_restore_picked, mime="*/*"):
            self._toast("无法打开系统文件选择器，请稍后重试。")

    def _on_restore_picked(self, zip_path):
        if not zip_path:
            return  # 用户取消
        ok = False
        try:
            # 关闭数据库连接，释放文件句柄，允许 import_backup 覆盖数据库文件
            self.db.close()
            ok = backup.import_backup(zip_path)
        except Exception:  # noqa: BLE001
            ok = False
        finally:
            # 无论成败都要重新打开连接，保证应用可继续使用
            try:
                self.db.reopen()
            except Exception:  # noqa: BLE001
                pass
            # 清理系统选择器拷回的临时 zip
            try:
                if os.path.dirname(zip_path) == config.get_tmp_dir() and os.path.exists(zip_path):
                    os.remove(zip_path)
            except OSError:
                pass
        if ok:
            self.refresh()
            self._toast("恢复完成，已重新加载数据。")
        else:
            self._toast("恢复失败，请确认选择的是本应用的备份 zip。")

    def _build_subject_bar(self):
        bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(50), spacing=dp(8))
        for subj in ["全部"] + config.SUBJECTS:
            btn = TouchButton(text=subj, size_hint_x=None, width=dp(84), height=dp(42))
            btn.bind(on_release=lambda inst, s=subj: self.set_subject(s))
            self._subject_buttons[subj] = btn
            bar.add_widget(btn)
        bar.add_widget(BoxLayout())  # 占位撑开
        return bar

    def _build_sub_field_filter(self):
        row = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(44),
            spacing=dp(8),
        )
        label = make_label(
            "分支领域", size_hint_x=None, width=dp(80),
            size_hint_y=None, height=dp(44),
        )
        self.sub_field_filter = Spinner(
            text="全部分支",
            values=("全部分支",),
            size_hint_y=None,
            height=dp(44),
            background_color=theme.COLOR_PANEL_ALT,
            color=theme.COLOR_TEXT,
            font_size=sp(15),
            option_cls=ThemedSpinnerOption,
        )
        self.sub_field_filter.bind(text=self._on_sub_field_filter)
        delete = TouchButton(
            text="删除分支", bg=theme.COLOR_DANGER,
            size_hint_x=None, size_hint_y=None,
            width=dp(96), height=dp(44),
        )
        delete.bind(on_release=lambda *_: self._on_delete_sub_field())
        self.delete_sub_field_button = delete
        row.add_widget(label)
        row.add_widget(self.sub_field_filter)
        row.add_widget(delete)
        return row

    def _build_grid(self):
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.grid = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10))
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        self.scroll.bind(width=self._relayout_grid)
        self.empty = make_label("还没有图片，点右上角「上传图片」开始。",
                                color=theme.COLOR_MUTED, halign="center", size_hint_y=None,
                                height=dp(80))
        return self.scroll

    def _relayout_grid(self, *a):
        self._rebuild_grid()

    # ------------------------------------------------------------- 数据
    def set_subject(self, subject):
        self.current_subject = subject
        for name, btn in self._subject_buttons.items():
            btn.set_bg(theme.COLOR_ACCENT if name == subject else theme.COLOR_PANEL_ALT)
        self._refresh_sub_field_options(subject)
        self.refresh()

    def _refresh_sub_field_options(self, subject):
        try:
            # "全部" keeps only the all-sub-fields option, avoiding a mixed list
            # whose names may belong to different subjects.
            names = [] if subject == "全部" else self.db.list_sub_fields(subject)
            valid_names = set(names)
            if self.current_sub_field not in valid_names:
                self.current_sub_field = ""
            self._updating_sub_field_filter = True
            self.sub_field_filter.values = ("全部分支", *names)
            self.sub_field_filter.text = self.current_sub_field or "全部分支"
        except Exception as exc:  # noqa: BLE001
            Logger.exception("LibraryScreen", "Failed to refresh sub-field filter options")
            self._toast(f"加载分支筛选失败：{exc}")
            self.current_sub_field = ""
            self._updating_sub_field_filter = True
            self.sub_field_filter.values = ("全部分支",)
            self.sub_field_filter.text = "全部分支"
        finally:
            self._updating_sub_field_filter = False

    def _on_sub_field_filter(self, _, value):
        if self._updating_sub_field_filter:
            return
        self.current_sub_field = "" if value == "全部分支" else value
        self.refresh()

    # --------------------------------------------------------- 分支领域删除
    def _on_delete_sub_field(self):
        """删除当前选中的分支领域（不删除图片本身）。"""
        if self.current_subject == "全部":
            self._toast("请先选择具体学科，再删除分支。")
            return
        if not self.current_sub_field:
            self._toast("请先在「分支领域」中选择要删除的具体分支。")
            return
        self._confirm_delete_sub_field(self.current_subject, self.current_sub_field)

    def _confirm_delete_sub_field(self, subject, name):
        """弹出删除确认框；确认后清空图片的分支标记并刷新筛选。"""
        try:
            popup_width = min(dp(420), Window.width * 0.9)
            popup_height = min(dp(230), Window.height * 0.8)
            content = BoxLayout(
                orientation="vertical", spacing=dp(8), padding=dp(12),
            )
            message = make_label(
                f"删除分支「{name}」（学科：{subject}）？\n"
                "该分支下的图片会保留，并归入「全部分支」。",
                halign="center", size_hint_y=1,
            )
            content.add_widget(message)

            # 操作行固定在内容区底部（不放进任何滚动区域），横屏也始终可见
            actions = BoxLayout(
                orientation="horizontal", spacing=dp(8),
                size_hint_y=None, height=dp(48),
            )
            cancel = TouchButton(text="取消", size_hint_y=None, height=dp(48))
            confirm = TouchButton(
                text="删除", bg=theme.COLOR_DANGER,
                size_hint_y=None, height=dp(48),
            )
            actions.add_widget(cancel)
            actions.add_widget(confirm)
            content.add_widget(actions)

            popup = Popup(
                title="删除分支",
                content=content,
                size_hint=(None, None),
                size=(popup_width, popup_height),
                auto_dismiss=False,
                title_color=theme.COLOR_TEXT,
                separator_color=theme.COLOR_ACCENT,
            )
            popup.background_color = theme.sheet_color()

            def close_popup(*_):
                try:
                    popup.dismiss()
                except Exception:
                    Logger.exception(
                        "LibraryScreen", "Failed to close delete sub-field confirmation"
                    )
                    self._toast("关闭确认窗口失败。")

            def do_delete(*_):
                try:
                    deleted = self.db.delete_sub_field(subject, name)
                    popup.dismiss()
                    self.current_sub_field = ""
                    self._refresh_sub_field_options(subject)
                    self.refresh()
                    if deleted:
                        self._toast(f"已删除分支「{name}」，图片保留在「全部分支」。")
                    else:
                        self._toast(f"分支「{name}」不存在，已清空图片中的分支标记。")
                except Exception as exc:  # noqa: BLE001
                    Logger.exception("LibraryScreen", "Failed to delete sub-field")
                    self._toast(f"删除分支失败：{exc}")

            cancel.bind(on_release=close_popup)
            confirm.bind(on_release=do_delete)
            popup.open()
        except Exception as exc:  # noqa: BLE001
            Logger.exception("LibraryScreen", "Failed to open delete sub-field confirmation")
            self._toast(f"打开删除确认窗口失败：{exc}")

    def _on_search(self, inst, value):
        self.current_keyword = value.strip()
        self.refresh()

    def refresh(self):
        self._rebuild_grid()

    def _rebuild_grid(self):
        try:
            self.grid.clear_widgets()
            records = self.db.list_images(
                subject=self.current_subject,
                keyword=self.current_keyword,
                sub_field=self.current_sub_field,
            )
            for rec in records:
                rec["_thumb"] = (
                    importer.ensure_thumbnail(rec["file_path"])
                    if os.path.exists(rec["file_path"]) else None
                )
            if not records:
                self.grid.add_widget(self.empty)
                return

            width = self.scroll.width or 900
            cols = max(2, int(width // dp(240)))
            for i in range(0, len(records), cols):
                row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(234),
                                spacing=dp(10))
                for rec in records[i:i + cols]:
                    card = ImageCard(rec, on_open=self._open, on_edit=self._edit_metadata)
                    card.size_hint_x = 1
                    row.add_widget(card)
                # 补齐占位，保证左对齐
                for _ in range(cols - len(records[i:i + cols])):
                    row.add_widget(BoxLayout())
                self.grid.add_widget(row)
        except Exception as exc:  # noqa: BLE001
            Logger.exception("LibraryScreen", "Failed to refresh image list")
            self._toast(f"刷新图片列表失败：{exc}")

    def _open(self, image_id):
        if self.on_open_image:
            self.on_open_image(image_id)

    def _edit_metadata(self, image_id):
        try:
            image = self.db.get_image(image_id)
        except Exception as exc:  # noqa: BLE001
            Logger.exception("LibraryScreen", "Failed to load image for metadata editor")
            self._toast(f"读取图片信息失败：{exc}")
            return
        if not image:
            self._toast("图片不存在，无法编辑。")
            return

        try:
            popup_height = min(dp(360), Window.height * 0.85)
            content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
            fields = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
            fields.bind(minimum_height=fields.setter("height"))

            fields.add_widget(make_label("学科", size_hint_y=None, height=dp(24)))
            subject = Spinner(
                text=image.get("subject") or config.DEFAULT_SUBJECT,
                values=tuple(config.SUBJECTS),
                size_hint_y=None,
                height=dp(48),
                background_color=theme.COLOR_PANEL_ALT,
                color=theme.COLOR_TEXT,
                font_size=sp(15),
                option_cls=ThemedSpinnerOption,
            )
            fields.add_widget(subject)

            fields.add_widget(make_label("分支领域", size_hint_y=None, height=dp(24)))
            sub_field = TextInput(
                text=image.get("sub_field") or "",
                hint_text="输入分支领域",
                multiline=False,
                size_hint_y=None,
                height=dp(52),
                background_color=theme.COLOR_PANEL_ALT,
                foreground_color=theme.COLOR_TEXT,
                cursor_color=theme.COLOR_ACCENT,
                padding=[dp(10), dp(8)],
                font_size=sp(15),
            )
            fields.add_widget(sub_field)

            chip_scroll = ScrollView(
                size_hint_y=None, height=dp(48), do_scroll_x=True, do_scroll_y=False
            )
            chips = BoxLayout(
                orientation="horizontal", size_hint=(None, None), height=dp(40),
                spacing=dp(6),
            )
            chips.bind(minimum_width=chips.setter("width"))
            chip_scroll.add_widget(chips)
            fields.add_widget(chip_scroll)

            def refresh_sub_field_chips(selected_subject):
                try:
                    chips.clear_widgets()
                    for name in self.db.list_sub_fields(selected_subject):
                        chip = TouchButton(
                            text=name, size_hint_x=None, size_hint_y=None,
                            width=max(dp(88), dp(24) + len(name) * sp(9)),
                            height=dp(40),
                        )
                        chip.bind(
                            on_release=lambda _, value=name: setattr(sub_field, "text", value)
                        )
                        chips.add_widget(chip)
                except Exception as exc:  # noqa: BLE001
                    Logger.exception("LibraryScreen", "Failed to load saved sub-fields")
                    self._toast(f"读取已保存分支失败：{exc}")

            subject.bind(text=lambda _, value: refresh_sub_field_chips(value))
            refresh_sub_field_chips(subject.text)

            field_scroll = ScrollView(
                size_hint_y=None,
                height=max(dp(1), popup_height - dp(128)),
                do_scroll_x=False,
            )
            field_scroll.add_widget(fields)
            content.add_widget(field_scroll)

            actions = BoxLayout(
                orientation="horizontal", spacing=dp(8),
                size_hint_y=None, height=dp(48),
            )
            cancel = TouchButton(text="取消", size_hint_y=None, height=dp(48))
            confirm = TouchButton(
                text="保存", bg=theme.COLOR_ACCENT,
                size_hint_y=None, height=dp(48),
            )
            actions.add_widget(cancel)
            actions.add_widget(confirm)
            content.add_widget(actions)

            popup = Popup(
                title="编辑图片信息",
                content=content,
                size_hint=(None, None),
                size=(
                    min(dp(480), Window.width * 0.9),
                    popup_height,
                ),
                auto_dismiss=False,
                title_color=theme.COLOR_TEXT,
                separator_color=theme.COLOR_ACCENT,
            )
            popup.background_color = theme.sheet_color()

            def close_popup(*_):
                try:
                    popup.dismiss()
                except Exception:
                    Logger.exception("LibraryScreen", "Failed to close metadata editor")
                    self._toast("关闭编辑窗口失败。")

            def save_metadata(*_):
                try:
                    selected_subject = subject.text.strip()
                    selected_sub_field = sub_field.text.strip()
                    if not selected_subject:
                        self._toast("请选择学科。")
                        return
                    if selected_sub_field:
                        self.db.add_sub_field(selected_subject, selected_sub_field)
                    self.db.update_image(
                        image_id,
                        subject=selected_subject,
                        sub_field=selected_sub_field,
                    )
                    popup.dismiss()
                    self.refresh()
                except Exception as exc:  # noqa: BLE001
                    Logger.exception("LibraryScreen", "Failed to save image metadata")
                    self._toast(f"保存图片信息失败：{exc}")

            cancel.bind(on_release=close_popup)
            confirm.bind(on_release=save_metadata)
            popup.open()
        except Exception as exc:  # noqa: BLE001
            Logger.exception("LibraryScreen", "Failed to open metadata editor")
            self._toast(f"打开编辑窗口失败：{exc}")

    # ------------------------------------------------------------- 上传
    def _default_picker_path(self):
        for p in ("/storage/emulated/0/DCIM", "/storage/emulated/0/Pictures",
                  "/storage/emulated/0/Download", "/storage/emulated/0", os.path.expanduser("~")):
            if os.path.isdir(p):
                return p
        return os.path.expanduser("~")

    def open_picker(self):
        """上传图片：优先用安卓系统选择器（SAF），并处理存储权限结果。"""
        android_utils.request_storage_permissions(self._after_permission)

    def _after_permission(self, permissions, grants):
        # 系统选择器（SAF）本身不需要存储权限：无论是否授权都能选文件。
        # 权限仅用于「直读存储路径」的兜底场景；非安卓或 SAF 不可用时回退到自绘选择器。
        if android_utils.is_android():
            if android_utils.pick_file(self._on_picked, mime="image/*"):
                return
        self._open_fallback_picker()

    def _on_picked(self, src_path):
        if not src_path:
            return  # 用户取消或拷贝失败（失败详情由 _import 统一提示）
        try:
            self._import(src_path)
        finally:
            # 清理系统选择器拷回的临时文件
            try:
                if os.path.dirname(src_path) == config.get_tmp_dir() and os.path.exists(src_path):
                    os.remove(src_path)
            except OSError:
                pass

    def _open_fallback_picker(self):
        """非安卓 / SAF 不可用时的自绘文件浏览器（桌面调试用）。"""
        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        fc = FileChooserListView(
            path=self._default_picker_path(),
            filters=["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"],
        )
        content.add_widget(fc)

        actions = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(52), spacing=dp(10))
        cancel = TouchButton(text="取消")
        choose = TouchButton(text="选择此图片", bg=theme.COLOR_ACCENT)
        actions.add_widget(cancel)
        actions.add_widget(choose)
        content.add_widget(actions)

        popup = Popup(title="选择图片", content=content, size_hint=(0.94, 0.94),
                      title_color=theme.COLOR_TEXT, separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()
        cancel.bind(on_release=lambda *_: popup.dismiss())

        def _choose(*a):
            if not fc.selection:
                return
            src = fc.selection[0]
            popup.dismiss()
            Clock.schedule_once(lambda *_: self._import(src), 0.1)

        choose.bind(on_release=_choose)
        popup.open()

    def _import(self, src_path):
        """导入图片：复制到私有目录并写入数据库。

        复制过程包裹 try/except，任何失败都弹 toast 提示，不使界面崩溃（item 5）。
        """
        try:
            if not importer.is_supported(src_path):
                self._toast("不支持的图片格式")
                return
            dst = importer.import_image(src_path)
            if not dst:
                self._toast("导入失败，请检查文件是否可读或存储空间是否充足")
                return
            title = os.path.splitext(os.path.basename(src_path))[0]
            self.db.add_image(
                title=title,
                subject=self.current_subject if self.current_subject != "全部" else config.DEFAULT_SUBJECT,
                file_path=dst,
            )
            self.refresh()
        except Exception as exc:  # noqa: BLE001
            self._toast(f"导入失败：{exc}")

    def _toast(self, msg):
        popup = Popup(title="提示", content=make_label(msg, halign="center"),
                      size_hint=(0.6, 0.3), title_color=theme.COLOR_TEXT,
                      separator_color=theme.COLOR_ACCENT)
        popup.background_color = theme.sheet_color()
        popup.open()
