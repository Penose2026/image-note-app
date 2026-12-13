"""OCR 后端抽象与实现。

所有后端均为本地离线实现，不发起任何网络请求。
"""
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class OcrResult:
    """OCR 结果。"""

    text: str = ""
    engine: str = "none"
    ok: bool = False
    message: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)


class OcrBackend:
    """OCR 后端接口。"""

    name = "base"
    display_name = "基础"

    def available(self) -> bool:  # pragma: no cover - 抽象
        return False

    def recognize(self, image_path: str, lang: Optional[str] = None) -> OcrResult:  # pragma: no cover
        raise NotImplementedError

    def reason_unavailable(self) -> str:
        return "未知原因"


class NullBackend(OcrBackend):
    """无识别后端：始终可用，返回空文本。

    用于：APK 未内置 OCR 引擎 / 用户选择手动录入时。应用其它功能完全不受影响。
    """

    name = "none"
    display_name = "无识别（手动录入）"

    def available(self) -> bool:
        return True

    def recognize(self, image_path: str, lang: Optional[str] = None) -> OcrResult:
        return OcrResult(
            text="",
            engine=self.name,
            ok=False,
            message="当前未启用 OCR 引擎，请手动录入文字。",
        )


class TesseractBackend(OcrBackend):
    """Tesseract 后端（通过 pytesseract 调用系统 tesseract 可执行文件）。

    - Termux：`pkg install tesseract tesseract-lang` 后可用（离线，含中文语言包）。
    - 桌面：安装 tesseract-ocr 与中文包后可用。
    - Android APK：默认不含 tesseract 二进制，因此通常不可用（会自动降级）。

    是否支持离线运行：是（本机执行，无网络）。
    是否可打包进 APK：需要额外将 tesseract 交叉编译为 Android 可执行文件（libtesseract 的
    交叉编译成本高），本项目默认不打包，见 README 说明。
    """

    name = "tesseract"
    display_name = "Tesseract（离线）"

    def __init__(self):
        self._mod = None
        self._reason = "未安装 pytesseract"
        try:
            import pytesseract  # type: ignore

            self._mod = pytesseract
            # 检查 tesseract 可执行文件是否可用
            try:
                self._mod.get_tesseract_version()
                self._reason = ""
            except Exception as exc:  # noqa: BLE001
                self._reason = f"未找到 tesseract 可执行文件：{exc}"
                self._mod = None
        except Exception as exc:  # noqa: BLE001
            self._reason = f"未安装 pytesseract：{exc}"

    def available(self) -> bool:
        return self._mod is not None

    def reason_unavailable(self) -> str:
        return self._reason

    def recognize(self, image_path: str, lang: Optional[str] = None) -> OcrResult:
        from .. import config

        if not self.available():
            return OcrResult(engine=self.name, ok=False, message=self._reason)
        try:
            from PIL import Image

            with Image.open(image_path) as im:
                text = self._mod.image_to_string(im, lang=lang or config.OCR_LANG)
            return OcrResult(text=text.strip(), engine=self.name, ok=True)
        except Exception as exc:  # noqa: BLE001
            return OcrResult(engine=self.name, ok=False, message=f"识别失败：{exc}")
