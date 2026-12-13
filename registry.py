"""OCR 后端注册与选择。"""
from typing import List

from .. import config
from .base import NullBackend, OcrBackend, TesseractBackend


def _all_backends() -> List[OcrBackend]:
    # 顺序：优先能力更强的后端
    return [TesseractBackend(), NullBackend()]


def list_backends() -> List[OcrBackend]:
    return _all_backends()


def get_backend(prefer: str = None) -> OcrBackend:
    """按偏好返回可用后端；始终保证返回一个可用后端（最差为 NullBackend）。"""
    prefer = prefer or config.OCR_ENGINE
    backends = _all_backends()
    by_name = {b.name: b for b in backends}

    if prefer and prefer != "auto":
        b = by_name.get(prefer)
        if b and b.available():
            return b
        # 指定后端不可用则回退

    for b in backends:
        if b.available():
            return b
    return NullBackend()
