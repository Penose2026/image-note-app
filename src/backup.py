"""备份与导出。

把数据库、图片与用户自定义壁纸打包成一个 zip，便于在 APK 与 Termux 之间迁移，
或在换机时保留数据。
"""
import os
import zipfile
from datetime import datetime
from typing import Optional

from . import android_utils, config


def export_backup() -> Optional[str]:
    """导出备份 zip，返回文件路径。"""
    dst_dir = android_utils.get_export_dir()
    name = "imagenotes_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".zip"
    zip_path = os.path.join(dst_dir, name)
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            db_path = config.get_db_path()
            if os.path.exists(db_path):
                # sqlite 文件直接复制（先确保已提交）
                z.write(db_path, "imagenotes.db")
            images_dir = config.get_images_dir()
            for root, _dirs, files in os.walk(images_dir):
                for f in files:
                    p = os.path.join(root, f)
                    z.write(p, os.path.join("images", f))
            # 用户自定义壁纸一并备份（壁纸设置本身在 db 的 settings 表里）
            walls_dir = config.get_wallpapers_dir()
            for root, _dirs, files in os.walk(walls_dir):
                for f in files:
                    p = os.path.join(root, f)
                    z.write(p, os.path.join("wallpapers", f))
        return zip_path
    except Exception:  # noqa: BLE001
        return None


def import_backup(zip_path: str) -> bool:
    """从备份 zip 恢复数据（覆盖当前数据库、图片与自定义壁纸）。"""
    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            names = z.namelist()
            if "imagenotes.db" in names:
                z.extract("imagenotes.db", config.get_data_dir())
            for n in names:
                if n.startswith("images/") and not n.endswith("/"):
                    z.extract(n, config.get_data_dir())
                elif n.startswith("wallpapers/") and not n.endswith("/"):
                    z.extract(n, config.get_data_dir())
        return True
    except Exception:  # noqa: BLE001
        return False
