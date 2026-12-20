"""壁纸系统：默认壁纸 + 用户自定义壁纸。

设计要点：
- **壁纸来源**：内置默认壁纸（`assets/wallpapers/`，随 APK 打包）+ 用户自定义壁纸
  （从系统选择器选图后复制到应用私有目录 `wallpapers/`，跨环境互不干扰）。
- **渲染**：以「壁纸纹理 + 遮罩层」形式绘制在界面最底层，遮罩浓度可调，
  保证前景文字始终可读；面板用半透明色，透出壁纸形成「毛玻璃」观感。
- **搭配**：每张默认壁纸绑定一套配色（见 theme.THEMES），切换壁纸自动切换配色；
  自定义壁纸则从图片里提取主色作为强调色。
- **持久化**：壁纸 id、配色、遮罩浓度、模糊开关写入 SQLite 的 `settings` 表，
  随备份一起迁移。
"""
import os
import shutil
import uuid
from typing import List, Optional

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle
from kivy.logger import Logger
from kivy.metrics import dp
from kivy.uix.widget import Widget

from .. import config
from . import theme

# ---------------------------------------------------------------- 内置壁纸
# id -> (文件名, 显示名, 配套配色 key)
BUILTIN_WALLPAPERS = [
    ("cafe_warm", "cafe_warm.jpg", "暖橘咖啡", "cafe_warm"),
    ("cafe_night", "cafe_night.jpg", "雪夜蓝调", "cafe_night"),
    ("cafe_soft", "cafe_soft.jpg", "柔焦奶白", "cafe_soft"),
    ("cafe_window", "cafe_window.jpg", "橱窗霓虹", "cafe_window"),
    ("cafe_street", "cafe_street.jpg", "落雪街角", "cafe_street"),
]

DEFAULT_WALLPAPER_ID = "cafe_warm"

# 壁纸显示时的最大边长（超过则降采样后再上屏，避免纹理过大）
MAX_WALLPAPER_SIDE = 1920


def builtin_assets_dir() -> str:
    """内置壁纸资源目录（仓库根 assets/wallpapers）。

    打包进 APK 后源码位于应用私有目录，路径深度可能变化，因此按多个候选位置
    依次探测，取第一个存在的目录。
    """
    src_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidates = [
        os.path.join(src_root, "assets", "wallpapers"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "wallpapers"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "wallpapers"),
    ]
    for path in candidates:
        if os.path.isdir(path):
            return path
    return candidates[0]


def builtin_path(wallpaper_id: str) -> Optional[str]:
    """按 id 取内置壁纸的绝对路径；不存在返回 None。"""
    for bid, filename, _label, _theme in BUILTIN_WALLPAPERS:
        if bid == wallpaper_id:
            path = os.path.join(builtin_assets_dir(), filename)
            return path if os.path.exists(path) else None
    return None


def builtin_theme(wallpaper_id: str) -> Optional[str]:
    """取内置壁纸对应的配色 key。"""
    for bid, _filename, _label, tkey in BUILTIN_WALLPAPERS:
        if bid == wallpaper_id:
            return tkey
    return None


def builtin_label(wallpaper_id: str) -> str:
    """取内置壁纸的中文名。"""
    for bid, _filename, label, _tkey in BUILTIN_WALLPAPERS:
        if bid == wallpaper_id:
            return label
    return wallpaper_id


def list_builtin() -> List[dict]:
    """列出可用的内置壁纸：[{id, label, path, theme, builtin=True}, ...]。"""
    out = []
    for bid, filename, label, tkey in BUILTIN_WALLPAPERS:
        path = os.path.join(builtin_assets_dir(), filename)
        if os.path.exists(path):
            out.append({
                "id": bid,
                "label": label,
                "path": path,
                "theme": tkey,
                "builtin": True,
            })
    return out


def list_custom() -> List[dict]:
    """列出用户自定义壁纸：[{id, label, path, theme, builtin=False}, ...]。

    自定义壁纸存放在应用私有目录 `wallpapers/`，id 为文件名（不含扩展名）。
    """
    out = []
    folder = config.get_wallpapers_dir()
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        out.append({
            "id": name,
            "label": os.path.splitext(name)[0],
            "path": path,
            "theme": None,          # 自定义壁纸不绑定固定配色
            "builtin": False,
        })
    return out


def list_all() -> List[dict]:
    """内置壁纸 + 自定义壁纸。"""
    return list_builtin() + list_custom()


def find(wallpaper_id: str) -> Optional[dict]:
    """按 id 查找壁纸条目（先内置后自定义）。"""
    if not wallpaper_id:
        return None
    for item in list_all():
        if item["id"] == wallpaper_id:
            return item
    return None


def import_custom(src_path: str, label: str = "") -> Optional[dict]:
    """把用户选中的图片复制为自定义壁纸，返回新的壁纸条目。

    复制到应用私有目录（而非引用原路径），避免用户移动文件导致壁纸丢失。
    失败返回 None（由调用方提示）。
    """
    if not src_path or not os.path.exists(src_path):
        return None
    ext = os.path.splitext(src_path)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        ext = ".jpg"
    name = f"custom_{uuid.uuid4().hex[:8]}{ext}"
    dst = os.path.join(config.get_wallpapers_dir(), name)
    try:
        shutil.copyfile(src_path, dst)
    except Exception:  # noqa: BLE001
        Logger.exception("Wallpaper", "Failed to copy custom wallpaper")
        return None
    return {
        "id": name,
        "label": label or os.path.splitext(os.path.basename(src_path))[0],
        "path": dst,
        "theme": None,
        "builtin": False,
    }


def delete_custom(wallpaper_id: str) -> bool:
    """删除自定义壁纸文件（内置壁纸不可删，返回 False）。"""
    for item in list_custom():
        if item["id"] == wallpaper_id:
            try:
                os.remove(item["path"])
                return True
            except OSError:
                return False
    return False


def extract_accent(path: str) -> Optional[tuple]:
    """从壁纸中提取主色作为强调色，返回 0~1 的 (r, g, b)。

    用 Pillow 做主色统计；若不可用则返回 None（调用方保持原配色）。
    """
    try:
        from PIL import Image

        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((96, 96))
            colors = im.getcolors(maxcolors=65536)
        if not colors:
            return None
        # 过滤过暗 / 过亮的像素，避免取到纯黑背景或高光
        picked = []
        for count, (r, g, b) in colors:
            mx, mn = max(r, g, b), min(r, g, b)
            if mx < 45 or mx > 235:
                continue
            if mx - mn < 18:      # 灰白色系不作为强调色
                continue
            picked.append((count, r, g, b))
        if not picked:
            return None
        # 权重 = 像素数^0.35 × 饱和度^4：
        #   - 像素数取低次幂，避免大面积的奶油色衣物压过小面积的鲜艳主色；
        #   - 饱和度取高次幂，优先挑角色发色这类鲜明颜色而非低饱和背景。
        best = None
        best_score = -1.0
        for count, r, g, b in picked:
            mx, mn = max(r, g, b), min(r, g, b)
            sat = (mx - mn) / mx
            score = (count ** 0.35) * (sat ** 4)
            if score > best_score:
                best_score = score
                best = (r, g, b)
        r, g, b = best
        return (r / 255.0, g / 255.0, b / 255.0)
    except Exception:  # noqa: BLE001
        Logger.exception("Wallpaper", "Failed to extract accent color")
        return None


def softened_copy(path: str) -> str:
    """生成（并缓存）一张模糊柔化过的壁纸副本，返回其路径。

    用于「柔化背景」开关：模糊后前景文字更清晰，原始文件不受影响。
    缓存放在数据目录 `wallpaper_cache/`，文件名带源文件指纹以避免冲突。
    """
    try:
        from PIL import Image, ImageFilter

        cache_dir = config.get_wallpaper_cache_dir()
        stat = os.stat(path)
        key = f"{os.path.splitext(os.path.basename(path))[0]}_{stat.st_mtime_ns}_{stat.st_size}"
        dst = os.path.join(cache_dir, key + ".jpg")
        if os.path.exists(dst) and os.path.getmtime(dst) >= stat.st_mtime:
            return dst
        with Image.open(path) as im:
            im = im.convert("RGB")
            if max(im.size) > MAX_WALLPAPER_SIDE:
                im.thumbnail((MAX_WALLPAPER_SIDE, MAX_WALLPAPER_SIDE))
            im = im.filter(ImageFilter.GaussianBlur(8))
            im.save(dst, "JPEG", quality=88)
        return dst
    except Exception:  # noqa: BLE001
        Logger.exception("Wallpaper", "Failed to build softened wallpaper")
        return path


def thumbnail(path: str, max_side: int = 240) -> Optional[str]:
    """生成壁纸缩略图（用于设置面板的预览网格），返回缓存路径。"""
    try:
        from PIL import Image

        cache_dir = config.get_wallpaper_cache_dir()
        stat = os.stat(path)
        key = f"thumb_{os.path.splitext(os.path.basename(path))[0]}_{stat.st_mtime_ns}"
        dst = os.path.join(cache_dir, key + ".jpg")
        if os.path.exists(dst) and os.path.getmtime(dst) >= stat.st_mtime:
            return dst
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            im.save(dst, "JPEG", quality=82)
        return dst
    except Exception:  # noqa: BLE001
        return None


class WallpaperLayer(Widget):
    """铺在最底层的壁纸绘制层。

    绘制顺序：壁纸纹理（按 cover 方式铺满并保持宽高比） → 遮罩层（压暗壁纸）。
    面板使用半透明底色时即可透出壁纸，形成毛玻璃质感。
    """

    def __init__(self, **kw):
        super().__init__(**kw)
        self._texture = None
        self._wallpaper_id = None
        self._scrim_alpha = theme.scrim_alpha()
        self.with_stencil = False
        # 壁纸铺满：按 cover 缩放，超出部分裁掉
        self.bind(pos=self._sync, size=self._sync)
        with self.canvas:
            self._bg_color = Color(*theme.COLOR_BG)
            self._bg = Rectangle(pos=self.pos, size=self.size)
            self._img_color = Color(1, 1, 1, 1)
            self._img = Rectangle(pos=self.pos, size=self.size)
            self._scrim_color = Color(*theme.COLOR_SCRIM[:3], self._scrim_alpha)
            self._scrim = Rectangle(pos=self.pos, size=self.size)

    # ------------------------------------------------------------- 绘制
    def _sync(self, *a):
        """跟随控件位置/尺寸变化重排背景与遮罩。"""
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._scrim.pos = self.pos
        self._scrim.size = self.size
        if self._texture is not None:
            self._place_texture()

    def _place_texture(self):
        """按 cover 方式把壁纸纹理铺满控件区域（等比缩放，居中裁切）。"""
        tex = self._texture
        tw, th = tex.size
        if not tw or not th or self.width <= 0 or self.height <= 0:
            return
        scale = max(self.width / tw, self.height / th)
        w, h = tw * scale, th * scale
        self._img.pos = (self.x + (self.width - w) / 2, self.y + (self.height - h) / 2)
        self._img.size = (w, h)
        self._img.texture = tex

    # ------------------------------------------------------------- 壁纸
    def set_wallpaper(self, wallpaper_id: str, path: Optional[str] = None) -> bool:
        """设置壁纸。传入 id 时自动查找路径；path 可直接指定文件。

        返回是否成功载入。
        """
        if not path:
            item = find(wallpaper_id)
            if not item:
                self.clear()
                return False
            path = item["path"]
        if not path or not os.path.exists(path):
            self.clear()
            return False
        try:
            self._texture = CoreImage(path).texture
        except Exception:  # noqa: BLE001
            Logger.exception("Wallpaper", "Failed to load wallpaper texture")
            self.clear()
            return False
        self._wallpaper_id = wallpaper_id
        self._place_texture()
        return True

    def clear(self):
        """清除壁纸（回到纯色背景）。"""
        self._texture = None
        self._wallpaper_id = None
        self._img.texture = None
        self._img.size = (0, 0)
        self._bg_color.rgba = theme.COLOR_BG

    # ------------------------------------------------------------- 遮罩
    def set_scrim_alpha(self, alpha: float) -> None:
        """设置遮罩浓度（0~1）。0 表示完全透出壁纸。"""
        self._scrim_alpha = max(0.0, min(1.0, float(alpha)))
        self._scrim_color.rgba = theme.COLOR_SCRIM[:3] + (self._scrim_alpha,)

    def refresh_colors(self) -> None:
        """配色切换后刷新底色与遮罩颜色。"""
        self._bg_color.rgba = theme.COLOR_BG
        self._scrim_color.rgba = theme.COLOR_SCRIM[:3] + (self._scrim_alpha,)
