"""手写 / 打印文本的启发式判别。

重要限制（务必在 README 中告知用户）：
本模块**不是**训练过的手写识别模型，只是基于图像的统计启发式，用来给出一个「更可能是手写」
的倾向分值，用于给用户一个初始分类建议，**不做保证**。用户可在界面上手动改正。

特征（在灰度、二值化后计算，全部使用 Python 标准库 + Pillow，不依赖第三方数组库 / OpenCV）：
1. 字符高度一致性：打印体字高更一致，手写体字高波动更大。
2. 笔画粗细一致性：打印体笔画粗细更均匀。
3. 行基线整齐度：打印体行基线更平整。
4. 倾斜/歪斜程度：手写体整体倾斜波动更大。

分值越大越「像手写」（0~1）。手动校正由 UI 完成。
"""
import math
from statistics import fmean, pstdev
from typing import Dict, List


def _to_gray(pil_image):
    """转灰度（Pillow L 模式图像）。"""
    return pil_image.convert("L")


def _binarize(gray) -> List[List[bool]]:
    """简单全局阈值二值化，返回 1=墨迹 的布尔行列表。

阈值 = 均值 - 总体标准差 * 0.3（pstdev 即总体标准差，ddof=0），
    并夹在 0~255。
    """
    w, h = gray.size
    if w == 0 or h == 0:
        return []
    px = list(gray.getdata())
    n = len(px)
    m = sum(px) / n
    var = sum((v - m) ** 2 for v in px) / n
    thr = max(0.0, min(255.0, m - math.sqrt(var) * 0.3))
    return [[px[r * w + c] < thr for c in range(w)] for r in range(h)]

    
def _run_lengths(binary: List[List[bool]]) -> List[float]:
    """统计每一列上连续墨迹段的长度（近似笔画粗细）。"""
    lengths: List[float] = []
    if not binary:
        return [0.0]
    w = len(binary[0])
    for c in range(w):
        run = 0
        for r in range(len(binary)):
            if binary[r][c]:
                run += 1
            elif run:
                lengths.append(float(run))
                run = 0
        if run:
            lengths.append(float(run))
    return lengths if lengths else [0.0]


def _line_heights(binary: List[List[bool]]) -> List[float]:
    """按行投影估计文本行高度（近似字符高度）。"""
    heights: List[float] = []
    for row in binary:
        run = 0
        for v in row:
            if v:
                run += 1
            elif run:
                heights.append(float(run))
                run = 0
        if run:
            heights.append(float(run))
    return heights if heights else [0.0]

    
def estimate_handwriting(pil_image) -> Dict[str, float]:
    """返回手写倾向估计。

    返回值示例：{"score": 0.62, "confidence": 0.3, "features": {...}}
    score 越大越像手写；confidence 表示该启发式结论的把握（通常较低）。
    """
    gray = _to_gray(pil_image)
    w, h = gray.size
    if w == 0 or h == 0 or w < 8 or h < 8:
        return {"score": 0.5, "confidence": 0.0, "features": {}}

    binary = _binarize(gray)
    ink = sum(1 for row in binary for v in row if v)
    ink_ratio = ink / (w * h)
    if ink_ratio < 0.002:  # 几乎空白
        return {"score": 0.5, "confidence": 0.0, "features": {"ink_ratio": ink_ratio}}

    strokes = _run_lengths(binary)
    lines = _line_heights(binary)

    def _cv(arr: List[float]) -> float:
        if not arr:
            return 0.0
        m = fmean(arr)
        if m <= 1e-6:
            return 0.0
        sd = pstdev(arr) if len(arr) >= 2 else 0.0
        return float(sd / m)

    stroke_cv = _cv(strokes)
    line_cv = _cv(lines)

    # 倾斜：每列墨迹质心的波动（按行优先扫描、列首次出现的顺序取质心）
    col_ys: Dict[int, List[float]] = {}
    for r, row in enumerate(binary):
        for c, v in enumerate(row):
            if v:
                col_ys.setdefault(c, []).append(float(r))
    slant = 0.0
    if col_ys:
        centers = [fmean(vals) for vals in col_ys.values()]
        if len(centers) > 4:
            d = [centers[i + 1] - centers[i] for i in range(len(centers) - 1)]
            slant = float(pstdev(d) / (h + 1e-6))

    # 归一化到 0~1 的「偏手写」程度
    f_stroke = _squash(stroke_cv, 0.35)
    f_line = _squash(line_cv, 0.5)
    f_slant = _squash(slant, 0.05)

    score = _clip(0.45 * f_stroke + 0.35 * f_line + 0.20 * f_slant, 0.0, 1.0)
    # 启发式置信度：样本越多越有把握，但上限很低（明确不承诺准确性）
    samples = min(1.0, (len(strokes) + len(lines)) / 200.0)
    confidence = _clip(samples * 0.5, 0.0, 0.5)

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
    return float(1.0 - math.exp(-max(0.0, value) / scale))
def _clip(value: float, lo: float, hi: float) -> float:
    """把 value 夹在 lo 与 hi 之间。"""
    return max(lo, min(hi, value))
