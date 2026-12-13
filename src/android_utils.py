"""安卓平台辅助。

包含：
- 存储权限申请（带结果回调）；
- 系统文件选择器（SAF）：ACTION_OPEN_DOCUMENT 选文件、ACTION_CREATE_DOCUMENT 导出文件；
- 可访问的外部目录（用于备份落盘）。

全部做了 try/except 兼容非安卓环境（桌面 / Termux 直接返回失败，调用方回退到桌面实现）。

关于 Android 11+ 的限制（重要）：
    普通应用无法任意读写共享存储（分区存储）。因此这里**不使用**自绘文件浏览器，
    而是交给**系统文件选择器（Storage Access Framework）**：用户自己选择文件/保存位置，
    系统授予该 URI 的临时读写权限。这样无需 WRITE_EXTERNAL_STORAGE，也能把备份导出到
    用户可见的位置（下载/文档等）。若系统选择器不可用，则回退到应用外部私有目录
    `Android/data/<包名>/files/`（无需权限即可被文件管理器/USB 访问）。
"""
import os
import uuid
from typing import Callable, Optional

from kivy.utils import platform

# 请求码（区分不同 SAF 操作）
REQ_OPEN_FILE = 0x4A21
REQ_CREATE_FILE = 0x4A22

# 进行中的 SAF 回调：request_code -> handler(uri_or_None)
_handlers = {}
_bound = False


def is_android() -> bool:
    return platform == "android"


# ---------------------------------------------------------------- 权限
def request_storage_permissions(callback: Optional[Callable] = None) -> None:
    """申请读取外部存储所需权限（Android 13+ 使用 READ_MEDIA_IMAGES）。

    callback(permissions, grants) 会在用户响应后调用（非安卓环境立即回调空结果）。
    注意：使用 SAF 选择文件本身不需要该权限（系统按 URI 授权），这里申请是为了
    兼容部分需要直读存储路径的场景，并按要求处理权限结果。
    """
    if platform != "android":
        if callback:
            callback([], [])
        return
    try:
        from android.permissions import Permission, request_permissions  # type: ignore

        perms = []
        if hasattr(Permission, "READ_MEDIA_IMAGES"):
            perms.append(Permission.READ_MEDIA_IMAGES)
        if hasattr(Permission, "READ_EXTERNAL_STORAGE"):
            perms.append(Permission.READ_EXTERNAL_STORAGE)
        if perms:
            request_permissions(perms, callback)
        elif callback:
            callback([], [])
    except Exception:  # noqa: BLE001
        if callback:
            callback([], [])


# ---------------------------------------------------------- SAF 基础设施
def _ensure_bound() -> None:
    """把 on_activity_result 绑定到安卓 activity（只绑一次）。"""
    global _bound
    if _bound or platform != "android":
        return
    try:
        from android import activity  # type: ignore

        activity.bind(on_activity_result=_on_activity_result)
        _bound = True
    except Exception:  # noqa: BLE001
        pass


def _on_activity_result(request_code, result_code, data) -> None:
    handler = _handlers.pop(request_code, None)
    if handler is None:
        return
    # Activity.RESULT_OK == -1
    if result_code != -1 or data is None:
        handler(None)
        return
    try:
        handler(data.getData())
    except Exception:  # noqa: BLE001
        handler(None)


def _activity():
    from jnius import autoclass  # type: ignore

    return autoclass("org.kivy.android.PythonActivity").mActivity


def _copy_uri_to_file(uri, dst_path: str) -> bool:
    """把 content:// URI 内容拷贝到本地文件（用 ParcelFileDescriptor 的 fd 读写）。"""
    try:
        resolver = _activity().getContentResolver()
        pfd = resolver.openFileDescriptor(uri, "r")
        fd = pfd.detachFd()          # 取得 fd 所有权，PFD 随之关闭
        try:
            with open(dst_path, "wb") as out:
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    out.write(chunk)
        finally:
            os.close(fd)
        return True
    except Exception:  # noqa: BLE001
        return False


def _copy_file_to_uri(src_path: str, uri) -> bool:
    """把本地文件写入 SAF 返回的 URI。"""
    try:
        resolver = _activity().getContentResolver()
        pfd = resolver.openFileDescriptor(uri, "w")
        fd = pfd.detachFd()
        try:
            with open(src_path, "rb") as src:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    os.write(fd, chunk)
        finally:
            os.close(fd)
        return True
    except Exception:  # noqa: BLE001
        return False


def _display_name(uri) -> str:
    """尽力从 URI 解析文件名，用于决定扩展名。"""
    try:
        from jnius import autoclass  # type: ignore

        OpenableColumns = autoclass("android.provider.OpenableColumns")
        resolver = _activity().getContentResolver()
        cursor = resolver.query(uri, None, None, None, None)
        if cursor is not None:
            try:
                idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if idx >= 0 and cursor.moveToFirst():
                    return cursor.getString(idx) or ""
            finally:
                cursor.close()
    except Exception:  # noqa: BLE001
        pass
    return ""


# ------------------------------------------------------------- 选文件
def pick_file(on_result: Callable[[Optional[str]], None], mime: str = "*/*") -> bool:
    """打开系统文件选择器选择文件。

    on_result(local_path_or_None)：用户选中后，内容会被拷贝到应用临时目录，
    回调返回该本地路径；取消或失败返回 None。
    返回是否成功发起系统选择器（非安卓或异常时返回 False，调用方回退）。
    """
    if platform != "android":
        on_result(None)
        return False
    _ensure_bound()
    try:
        from jnius import autoclass  # type: ignore

        Intent = autoclass("android.content.Intent")
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType(mime)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)

        from . import config

        def handler(uri):
            if uri is None:
                on_result(None)
                return
            ext = os.path.splitext(_display_name(uri))[1].lower()
            if not ext:
                ext = ".jpg" if mime.startswith("image/") else ".dat"
            dst = os.path.join(config.get_tmp_dir(), uuid.uuid4().hex + ext)
            on_result(dst if _copy_uri_to_file(uri, dst) else None)

        _handlers[REQ_OPEN_FILE] = handler
        _activity().startActivityForResult(intent, REQ_OPEN_FILE)
        return True
    except Exception:  # noqa: BLE001
        _handlers.pop(REQ_OPEN_FILE, None)
        on_result(None)
        return False


# -------------------------------------------------------------- 导出
def export_via_saf(src_path: str, suggested_name: str, mime: str,
                   on_result: Callable[[bool], None]) -> bool:
    """用系统选择器把文件导出到用户可见位置（下载/文档等）。

    会弹出 ACTION_CREATE_DOCUMENT 让用户选择保存位置；用户确认后把 src_path 内容写入。
    on_result(True/False) 表示是否成功导出。
    返回是否成功发起系统对话框（非安卓或异常返回 False，调用方回退到应用私有目录）。
    """
    if platform != "android":
        on_result(False)
        return False
    _ensure_bound()
    try:
        from jnius import autoclass  # type: ignore

        Intent = autoclass("android.content.Intent")
        intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType(mime)
        if suggested_name:
            intent.putExtra(Intent.EXTRA_TITLE, suggested_name)
        intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)

        def handler(uri):
            on_result(_copy_file_to_uri(src_path, uri) if uri is not None else False)

        _handlers[REQ_CREATE_FILE] = handler
        _activity().startActivityForResult(intent, REQ_CREATE_FILE)
        return True
    except Exception:  # noqa: BLE001
        _handlers.pop(REQ_CREATE_FILE, None)
        on_result(False)
        return False


# ------------------------------------------------------ 可访问目录
def get_external_files_dir() -> Optional[str]:
    """返回 App 外部私有目录（/sdcard/Android/data/<pkg>/files）。

    该目录无需额外权限即可被文件管理器 / USB 访问，适合放导出备份。
    Android 11+ 普通应用无法随意写共享存储，这个目录是最稳妥的兜底导出位置。
    """
    if platform != "android":
        return None
    try:
        from jnius import autoclass  # type: ignore

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        d = activity.getExternalFilesDir(None)
        if d is not None:
            path = d.getAbsolutePath()
            os.makedirs(path, exist_ok=True)
            return path
    except Exception:  # noqa: BLE001
        return None
    return None


def get_export_dir() -> str:
    """备份导出目录：安卓优先用外部私有目录，其它平台用数据目录下的 backup/。"""
    ext = get_external_files_dir()
    if ext:
        path = os.path.join(ext, "backup")
    else:
        from . import config

        path = config.get_backup_dir()
    os.makedirs(path, exist_ok=True)
    return path
