"""图片导入与缩略图生成。

把用户从文件选择器选中的图片复制到应用私有目录，并生成缩略图。
"""
import os
import shutil
import uuid
from typing import Optional

from . import config

SUPPORTED_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

# 显示用图片的最大边长。超过 GPU 最大纹理尺寸的图片会导致 Kivy 上传纹理失败/白屏或 OOM，
# 因此在显示前统一降采样到该尺寸以内（2048 对绝大多数安卓设备是安全值）。
MAX_DISPLAY_SIDE = 2048


def is_supported(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXT


def import_image(src_path: str) -> Optional[str]:
    """把外部图片复制进应用私有目录，返回新的绝对路径。

    复制而非引用原路径，避免安卓外部存储权限变化或用户移动文件导致图片丢失。
    复制/处理失败时返回 None（由调用方给出提示），不抛出异常。
    """
    if not src_path or not os.path.exists(src_path):
        return None
    try:
        ext = os.path.splitext(src_path)[1].lower()
        if ext not in SUPPORTED_EXT:
            ext = ".jpg"
        name = f"{uuid.uuid4().hex}{ext}"
        dst = os.path.join(config.get_images_dir(), name)
        shutil.copyfile(src_path, dst)
        make_thumbnail(dst)
        ensure_display_image(dst)   # 预生成显示用降采样图，避免首次打开大图卡顿
        return dst
    except Exception:  # noqa: BLE001
        return None


def thumb_path_for(image_path: str) -> str:
    base = os.path.splitext(os.path.basename(image_path))[0]
    return os.path.join(config.get_thumbs_dir(), base + ".jpg")


def make_thumbnail(image_path: str, max_side: int = 512) -> Optional[str]:
    """生成缩略图（失败不影响主流程）。"""
    try:
        from PIL import Image

        dst = thumb_path_for(image_path)
        with Image.open(image_path) as im:
            im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            im.save(dst, "JPEG", quality=82)
        return dst
    except Exception:  # noqa: BLE001
        return None


def ensure_thumbnail(image_path: str) -> Optional[str]:
    dst = thumb_path_for(image_path)
    if os.path.exists(dst):
        return dst
    return make_thumbnail(image_path)


def display_path_for(image_path: str) -> str:
    base = os.path.splitext(os.path.basename(image_path))[0]
    return os.path.join(config.get_display_dir(), base + ".jpg")


def ensure_display_image(image_path: str, max_side: int = MAX_DISPLAY_SIDE) -> str:
    """返回用于显示的图片路径：超过最大边长时降采样并缓存，否则直接返回原图。

    目的：把上游图片限制在 GPU 最大纹理尺寸以内，避免纹理上传失败 / 白屏 / OOM。
    任何异常都回退为原始路径，保证「有图可显示」。
    """
    if not image_path or not os.path.exists(image_path):
        return image_path
    try:
        from PIL import Image

        dst = display_path_for(image_path)
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(image_path):
            return dst
        with Image.open(image_path) as im:
            w, h = im.size
            if max(w, h) <= max_side:
                return image_path   # 本身就在限制内，直接用原图
            im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            im.save(dst, "JPEG", quality=88)
        return dst
    except Exception:  # noqa: BLE001
        return image_path


def delete_image_files(image_path: str) -> None:
    """删除图片及其缩略图、显示缓存（忽略不存在的情况）。"""
    for p in (image_path, thumb_path_for(image_path), display_path_for(image_path)):
        try:
            if p and os.path.exists(p):
                os.remove(p)
        except OSError:
            pass
