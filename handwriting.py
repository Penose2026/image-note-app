"""手写 / 打印文本的启发式判别。

重要限制（务必在 README 中告知用户）：
本模块**不是**训练过的手写识别模型，只是基于图像的统计启发式，用来给出一个「更可能是手写」
的倾向分值，用于给用户一个初始分类建议，**不做保证**。用户可在界面上手动改正。

特征（在灰度、二值化后计算，全部使用 numpy，避免引入 OpenCV）：
1. 字符高度一致性：打印体字高更一致，手写体字高波动更大。
2. 笔画粗细一致性：打印体笔画粗细更均匀。
3. 行基线整齐度：打印体行基线更平整。
4. 倾斜/歪斜程度：手写体整体倾斜波动更大。

分值越大越「像手写」（0~1）。手动校正由 UI 完成。
"""
from typing import Dict

import numpy as np


def _to_gray_array(pil_image) -> np.ndarray:
    im = pil_image.convert("L")
    return np.asarray(im, dtype=np.float32)


def _binarize(gray: np.ndarray) -> np.ndarray:
    """简单全局阈值二值化，返回 1=墨迹 的布尔数组。"""
    if gray.size == 0:
        return np.zeros_like(gray, dtype=bool)
    thr = gray.mean() - gray.std() * 0.3
    thr = max(0.0, min(255.0, thr))
    return gray < thr


def _run_lengths(binary: np.ndarray) -> np.ndarray:
    """统计每一列上连续墨迹段的长度（近似笔画粗细）。"""
    lengths = []
    h, w = binary.shape
    for c in range(w):
        col = binary[:, c]
        run = 0
        for v in col:
            if v:
                run += 1
            elif run:
                lengths.append(run)
                run = 0
        if run:
            lengths.append(run)
    return np.asarray(lengths, dtype=np.float32) if lengths else np.zeros(1, dtype=np.float32)


def _line_heights(binary: np.ndarray) -> np.ndarray:
    """按行投影估计文本行高度（近似字符高度）。"""
    row_ink = binary.sum(axis=1)
    heights = []
    run = 0
    for v in row_ink:
        if v > 0:
            run += 1
        elif run:
            heights.append(run)
            run = 0
    if run:
        heights.append(run)
    return np.asarray(heights, dtype=np.float32) if heights else np.zeros(1, dtype=np.float32)


def estimate_handwriting(pil_image) -> Dict[str, float]:
    """返回手写倾向估计。

    返回值示例：{"score": 0.62, "confidence": 0.3, "features": {...}}
    score 越大越像手写；confidence 表示该启发式结论的把握（通常较低）。
    """
    gray = _to_gray_array(pil_image)
    if gray.size == 0 or gray.shape[0] < 8 or gray.shape[1] < 8:
        return {"score": 0.5, "confidence": 0.0, "features": {}}

    binary = _binarize(gray)
    ink_ratio = float(binary.mean())
    if ink_ratio < 0.002:  # 几乎空白
        return {"score": 0.5, "confidence": 0.0, "features": {"ink_ratio": ink_ratio}}

    strokes = _run_lengths(binary)
    lines = _line_heights(binary)

    def _cv(arr: np.ndarray) -> float:
        m = float(arr.mean())
        return float(arr.std() / m) if m > 1e-6 else 0.0

    stroke_cv = _cv(strokes)
    line_cv = _cv(lines)

    # 倾斜：每列墨迹质心的波动
    ys, xs = np.nonzero(binary)
    slant = 0.0
    if xs.size:
        cols = {}
        for x, y in zip(xs, ys):
            cols.setdefault(int(x), []).append(float(y))
        centers = np.asarray([np.mean(v) for v in cols.values()], dtype=np.float32)
        if centers.size > 4:
            d = np.diff(centers)
            slant = float(np.std(d) / (gray.shape[0] + 1e-6))

    # 归一化到 0~1 的「偏手写」程度
    f_stroke = _squash(stroke_cv, 0.35)
    f_line = _squash(line_cv, 0.5)
    f_slant = _squash(slant, 0.05)

    score = float(np.clip(0.45 * f_stroke + 0.35 * f_line + 0.20 * f_slant, 0.0, 1.0))
    # 启发式置信度：样本越多越有把握，但上限很低（明确不承诺准确性）
    samples = min(1.0, (strokes.size + lines.size) / 200.0)
    confidence = float(np.clip(samples * 0.5, 0.0, 0.5))

    return {
        "score": score,
        "confidence": confidence,
        "features": {
            "ink_ratio": round(ink_ratio, 4),
            "stroke_cv": round(stroke_cv, 4),
            "line_cv": round(line_cv, 4),
            "slant": round(slant, 4),
        },
    }


def describe_score(score: float) -> str:
    """把分值翻译成中文标签。"""
    if score >= 0.62:
        return "偏手写"
    if score <= 0.42:
        return "偏打印"
    return "不确定"


def _squash(value: float, scale: float) -> float:
    """把 value 平滑映射到 0~1。"""
    if scale <= 1e-6:
        return 0.0
    return float(1.0 - np.exp(-max(0.0, value) / scale))
