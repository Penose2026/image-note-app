"""备份与导出。

把数据库、图片与用户自定义壁纸打包成一个 zip，便于在 APK 与 Termux 之间迁移，
或在换机时保留数据。
"""
import os
import shutil
import zipfile
from datetime import datetime
from typing import Optional

from kivy.logger import Logger

from . import android_utils, config

NOTE_IMAGES_PREFIX = "note_images/"


def _restore_note_image(z, member: str) -> None:
    """校验并恢复单个 note_images/ 成员，防止 Zip Slip。"""
    file_name = member[len(NOTE_IMAGES_PREFIX):]
    parts = member.replace("\\", "/").split("/")
    if (
        not file_name
        or file_name in (".", "..")
        or os.path.isabs(file_name)
        or "/" in file_name
        or "\\" in file_name
        or os.path.basename(file_name) != file_name
        or any(part == ".." for part in parts)
    ):
        Logger.warning("Backup", "Reject unsafe note_images member: %s", member)
        return
    try:
        note_dir = os.path.realpath(config.get_note_images_dir())
        dest = os.path.realpath(os.path.join(note_dir, file_name))
        if os.path.commonpath([note_dir, dest]) != note_dir:
            Logger.warning("Backup", "Reject note image outside note_images dir: %s", member)
            return
    except (OSError, ValueError) as exc:
        Logger.warning("Backup", "Skip unsafe note image %s: %s", member, exc)
        return
    try:
        with z.open(member) as src:
            with open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
    except Exception as exc:  # noqa: BLE001
        Logger.warning("Backup", "Failed to restore note image %s: %s", member, exc)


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
            # 笔记附加图片（数据库只记录文件名）
            try:
                note_images_dir = config.get_note_images_dir()
            except Exception as exc:  # noqa: BLE001
                Logger.warning("Backup", "Failed to open note_images dir: %s", exc)
                note_images_dir = ""
            if note_images_dir:
                try:
                    note_files = sorted(os.listdir(note_images_dir))
                except Exception as exc:  # noqa: BLE001
                    Logger.warning("Backup", "Failed to list note_images: %s", exc)
                    note_files = []
                for f in note_files:
                    p = os.path.join(note_images_dir, f)
                    if not os.path.isfile(p):
                        continue
                    try:
                        z.write(p, os.path.join("note_images", f))
                    except Exception as exc:  # noqa: BLE001
                        Logger.warning("Backup", "Skip unreadable note image %s: %s", f, exc)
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
                elif n.startswith(NOTE_IMAGES_PREFIX) and not n.endswith("/"):
                    try:
                        _restore_note_image(z, n)
                    except Exception as exc:  # noqa: BLE001
                        Logger.warning("Backup", "Skip note image %s: %s", n, exc)
        return True
    except Exception:  # noqa: BLE001
        return False
