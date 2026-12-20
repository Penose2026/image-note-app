"""图片笔记管理与二次标注应用入口。

运行：
    python main.py            # 桌面调试
    buildozer android debug   # 构建 Android APK
    bash termux/run.sh        # Termux 运行
"""
import sys
import traceback


def _write_crash_log(exc_text: str) -> str:
    """把异常堆栈追加写入 crash_log.txt，返回成功写入的路径。

    写入优先级：
    1) 公共可见位置：内部存储根目录（EXTERNAL_STORAGE / /sdcard /
       Kivy primary_external_storage_path()）——平板文件管理器直接可见；
       Android 11+ 写入该位置需要 MANAGE_EXTERNAL_STORAGE（"所有文件访问"）。
    2) 私有兜底：数据目录 / 安卓外部私有目录 / 应用主目录（无需任何权限）。
    全部失败时返回空字符串（异常仍会照常抛出）。
    """
    import os
    import time

    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    content = f"\n===== crash {stamp} =====\n{exc_text}\n"

    targets = []
    # 1) 公共可见位置（平板内部存储根目录）
    for base in (os.getenv("EXTERNAL_STORAGE"), "/sdcard"):
        if base and os.path.isdir(base):
            targets.append(os.path.join(base, "crash_log.txt"))
    try:
        from kivy.utils import primary_external_storage_path

        public = primary_external_storage_path()
        if public:
            targets.append(os.path.join(public, "crash_log.txt"))
    except Exception:  # noqa: BLE001
        pass

    # 2) 私有兜底（公共路径因权限写不进时，至少还能落盘）
    try:
        from src import config

        targets.append(os.path.join(config.get_data_dir(), "crash_log.txt"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from src import android_utils

        ext = android_utils.get_external_files_dir()
        if ext:
            targets.append(os.path.join(ext, "crash_log.txt"))
    except Exception:  # noqa: BLE001
        pass
    try:
        targets.append(os.path.join(os.path.expanduser("~"), "crash_log.txt"))
    except Exception:  # noqa: BLE001
        pass

    seen = set()
    for path in targets:
        if path in seen:
            continue
        seen.add(path)
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(content)
            return path
        except OSError:
            continue
    return ""


def _excepthook(exc_type, exc_value, exc_tb):
    """全局未捕获异常钩子：先落盘 crash_log.txt，再走默认流程打印并退出。"""
    if issubclass(exc_type, Exception):
        try:
            _write_crash_log(
                "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
            )
        except Exception:  # noqa: BLE001
            pass
    sys.__excepthook__(exc_type, exc_value, exc_tb)


# 在导入 kivy 之前安装全局钩子：即使启动导入阶段崩溃也能写日志
sys.excepthook = _excepthook

from kivy.app import App
from kivy.uix.screenmanager import NoTransition, ScreenManager
from kivy.utils import platform

from src import config
from src.appearance import Appearance
from src.db import Database
from src.ui import theme
from src.ui.library import LibraryScreen
from src.ui.viewer import ViewerScreen


class ImageNoteApp(App):
    title = config.APP_NAME

    def build(self):
        # 注册中文字体（否则中文显示为方块）
        theme.register_cjk_font()

        if platform != "android":
            # 桌面调试窗口（模拟安卓平板横屏比例）；延迟导入避免无显示环境下导入失败
            from kivy.core.window import Window

            Window.size = (1280, 800)

        self.db = Database()

        # 外观设置（壁纸 + 配色）：先读库，再把配色应用到主题模块
        self.appearance = Appearance(self.db)
        self.appearance.apply()
        theme.apply_window_theme()

        self.sm = ScreenManager(transition=NoTransition())
        self._build_screens()
        return self.sm

    # ------------------------------------------------------------- 界面
    def _build_screens(self):
        """创建（或重建）两个主界面。"""
        self.library = LibraryScreen(
            self.db,
            on_open_image=self.open_image,
            appearance=self.appearance,
            on_appearance_change=self.rebuild_screens,
        )
        self.viewer = ViewerScreen(
            self.db,
            on_back=self.go_library,
            appearance=self.appearance,
        )
        self.sm.add_widget(self.library)
        self.sm.add_widget(self.viewer)

    def rebuild_screens(self):
        """外观变化后重建界面。

        控件在创建时读取颜色，配色切换必须重建才能生效；重建时保留当前所在的
        页面、正在查看的图片以及图片库的筛选条件。
        """
        try:
            current = self.sm.current
            image_id = self.viewer.image_id if current == "viewer" else None
            # 保留图片库的筛选/搜索状态
            lib_state = {
                "subject": self.library.current_subject,
                "keyword": self.library.current_keyword,
                "sub_field": self.library.current_sub_field,
            }
            self.appearance.apply()
            theme.apply_window_theme()
            self.sm.remove_widget(self.library)
            self.sm.remove_widget(self.viewer)
            self._build_screens()
            self.library.current_subject = lib_state["subject"]
            self.library.current_keyword = lib_state["keyword"]
            self.library.current_sub_field = lib_state["sub_field"]
            self.library.refresh()
            if current == "viewer" and image_id:
                self.viewer.load(image_id)
                self.sm.current = "viewer"
            else:
                self.sm.current = "library"
        except Exception:  # noqa: BLE001
            import traceback

            traceback.print_exc()

    # ------------------------------------------------------------- 导航
    def open_image(self, image_id):
        self.viewer.load(image_id)
        self.sm.current = "viewer"

    def go_library(self):
        self.library.refresh()
        self.sm.current = "library"

    # -------------------------------------------------------- 生命周期
    def on_pause(self):
        # 切后台前先把待保存的笔记正文/标签落库，避免延迟保存丢失
        self._flush_pending()
        return True

    def on_resume(self):
        pass

    def on_stop(self):
        self._flush_pending()
        try:
            self.db.close()
        except Exception:  # noqa: BLE001
            pass

    def _flush_pending(self):
        """冲刷查看页中尚未保存的笔记正文与标签。"""
        try:
            self.viewer.flush_notes()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    try:
        ImageNoteApp().run()
    except Exception:  # noqa: BLE001
        # 崩溃前把完整堆栈写入可写目录；写入后退出（避免与全局钩子重复记录）
        _write_crash_log(traceback.format_exc())
        sys.exit(1)
