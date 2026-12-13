"""图片笔记管理与二次标注应用入口。

运行：
    python main.py            # 桌面调试
    buildozer android debug   # 构建 Android APK
    bash termux/run.sh        # Termux 运行
"""
import traceback

from kivy.app import App
from kivy.uix.screenmanager import NoTransition, ScreenManager
from kivy.utils import platform

from src import config
from src.db import Database
from src.ui import theme
from src.ui.library import LibraryScreen
from src.ui.viewer import ViewerScreen


class ImageNoteApp(App):
    title = config.APP_NAME

    def build(self):
        # 注册中文字体（否则中文显示为方块）
        theme.register_cjk_font()
        theme.apply_window_theme()

        if platform != "android":
            # 桌面调试窗口（模拟安卓平板横屏比例）；延迟导入避免无显示环境下导入失败
            from kivy.core.window import Window

            Window.size = (1280, 800)

        self.db = Database()

        self.sm = ScreenManager(transition=NoTransition())
        self.library = LibraryScreen(self.db, on_open_image=self.open_image)
        self.viewer = ViewerScreen(self.db, on_back=self.go_library)
        self.sm.add_widget(self.library)
        self.sm.add_widget(self.viewer)
        return self.sm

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


def _write_crash_log(exc_text: str) -> str:
    """把异常堆栈追加写入应用可写目录的 crash_log.txt，返回成功写入的路径。

    依次尝试：1) 与数据库同目录的数据目录（config.get_data_dir()）；
    2) 安卓外部私有目录（android_utils.get_external_files_dir()）；
    3) 应用主目录（os.path.expanduser("~")，Android 上即 App 私有 files 目录）。
    全部失败时返回空字符串（此时无法落盘，异常仍会照常抛出）。
    """
    import os
    import time

    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    content = f"\n===== crash {stamp} =====\n{exc_text}\n"

    targets = []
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

    for path in targets:
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(content)
            return path
        except OSError:
            continue
    return ""


if __name__ == "__main__":
    try:
        ImageNoteApp().run()
    except Exception:  # noqa: BLE001
        # 崩溃前把完整堆栈写入应用可写目录，便于无 PC 时排查
        _write_crash_log(traceback.format_exc())
        raise
