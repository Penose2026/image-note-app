"""全局配置与路径解析。

数据目录策略：
- 安卓 APK：使用 App 私有目录（android.storage.app_storage_path()），无需外部存储权限即可读写。
- Termux / 桌面：使用 $HOME/.local/share/image_notes（可用环境变量 IMAGENOTES_DATA_DIR 覆盖）。

注意：APK 与 Termux 的数据目录互不相同（见 README「数据目录与备份」），两者不能直接共用，
需要走导出/导入备份。
"""
import os

from kivy.utils import platform

APP_NAME = "图片笔记"
APP_DIR_NAME = "image_notes"
DB_FILENAME = "imagenotes.db"

# 学科分类：直接在此追加即可扩展
SUBJECTS = ["数学", "政治", "历史", "生物", "未分类"]
DEFAULT_SUBJECT = "未分类"

# OCR 引擎选择：auto / tesseract / none
OCR_ENGINE = os.environ.get("IMAGENOTES_OCR", "auto")
# 识别语言（Tesseract 语言包），默认中英混合
OCR_LANG = os.environ.get("IMAGENOTES_OCR_LANG", "chi_sim+eng")


def _base_dir() -> str:
    override = os.environ.get("IMAGENOTES_DATA_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if platform == "android":
        try:
            from android.storage import app_storage_path  # type: ignore

            return app_storage_path()
        except Exception:
            return os.path.expanduser("~")
    return os.path.join(os.path.expanduser("~"), ".local", "share")


def get_data_dir() -> str:
    """应用私有数据根目录（会自动创建）。"""
    path = os.path.join(_base_dir(), APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def get_images_dir() -> str:
    path = os.path.join(get_data_dir(), "images")
    os.makedirs(path, exist_ok=True)
    return path


def get_thumbs_dir() -> str:
    path = os.path.join(get_data_dir(), "thumbs")
    os.makedirs(path, exist_ok=True)
    return path


def get_note_images_dir() -> str:
    """标注笔记附加图片目录（数据库只存文件名）。"""
    path = os.path.join(get_data_dir(), "note_images")
    os.makedirs(path, exist_ok=True)
    return path


def get_wallpapers_dir() -> str:
    """用户自定义壁纸目录（复制进来的图片，与应用数据同生命周期）。"""
    path = os.path.join(get_data_dir(), "wallpapers")
    os.makedirs(path, exist_ok=True)
    return path


def get_wallpaper_cache_dir() -> str:
    """壁纸派生文件缓存目录（柔化副本、缩略图）。"""
    path = os.path.join(get_data_dir(), "wallpaper_cache")
    os.makedirs(path, exist_ok=True)
    return path


def get_backup_dir() -> str:
    """备份导出目录（放在应用私有目录之外的可访问位置时更方便导出）。"""
    path = os.path.join(get_data_dir(), "backup")
    os.makedirs(path, exist_ok=True)
    return path


def get_display_dir() -> str:
    """显示用（最大纹理尺寸以内的降采样）图片缓存目录。"""
    path = os.path.join(get_data_dir(), "display")
    os.makedirs(path, exist_ok=True)
    return path


def get_tmp_dir() -> str:
    """临时文件目录（系统选择器拷回的图片先落这里，导入后删除）。"""
    path = os.path.join(get_data_dir(), "tmp")
    os.makedirs(path, exist_ok=True)
    return path


def get_db_path() -> str:
    return os.path.join(get_data_dir(), DB_FILENAME)


def get_ocr_assets_dir() -> str:
    """OCR 语言包/模型放置目录（默认无需，Tesseract 语言包在 Termux 里单独安装）。"""
    path = os.path.join(get_data_dir(), "ocr_assets")
    os.makedirs(path, exist_ok=True)
    return path
