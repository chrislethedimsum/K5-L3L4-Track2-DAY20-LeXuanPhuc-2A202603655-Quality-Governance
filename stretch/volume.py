from datetime import datetime
from fractions import Fraction
import math
import statistics


def _num(value: object, name: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} phải là số hữu hạn")
    return value


def volume_check(baseline: int, observed: int, minimum: float = 0.75) -> dict:
    """Nhận số hàng nền, số quan sát cùng cửa sổ và ngưỡng tối thiểu.
    Trả {"volume_ratio": float hoặc None, "action": "WARN" hoặc "PASS"}.
    Mẫu số 0 cho tỷ lệ None. Báo lỗi với số hàng âm hoặc ngưỡng ngoài đoạn từ 0 đến 1.
    260/1.000 = 0,26, thấp hơn 0,75 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    base = _num(baseline, "baseline")
    obs = _num(observed, "observed")
    min_ratio = _num(minimum, "minimum")
    if base < 0 or obs < 0 or not (0 <= min_ratio <= 1):
        raise ValueError("Tham số volume_check ngoài miền hợp lệ")
    if base == 0:
        return {"volume_ratio": None, "action": "WARN"}
    ratio = obs / base
    return {"volume_ratio": ratio, "action": "WARN" if ratio < min_ratio else "PASS"}


def freshness_check(checked_at: str, latest_published_at: str, max_minutes: float = 15) -> dict:
    """Nhận thời điểm kiểm và mốc công bố mới nhất dạng ISO-8601 có múi giờ (chấp nhận hậu tố Z).
    Trả {"age_minutes": float, "action": "WARN" hoặc "PASS"}.
    WARN khi tuổi dữ liệu lớn hơn ngưỡng; đúng bằng ngưỡng vẫn PASS.
    Báo lỗi khi thiếu múi giờ, khi mốc công bố nằm sau thời điểm kiểm, hoặc ngưỡng không dương hay không hữu hạn.
    Kiểm 08:20, mốc mới nhất 08:01 cho 19 phút, lớn hơn 15 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    threshold = _num(max_minutes, "max_minutes")
    if threshold <= 0:
        raise ValueError("max_minutes phải dương")
    if not isinstance(checked_at, str) or not isinstance(latest_published_at, str):
        raise ValueError("Mốc thời gian phải là chuỗi ISO-8601")
    checked = datetime.fromisoformat(checked_at)
    latest = datetime.fromisoformat(latest_published_at)
    if checked.tzinfo is None or latest.tzinfo is None:
        raise ValueError("Mốc thời gian phải có múi giờ")
    delta_seconds = (checked - latest).total_seconds()
    if delta_seconds < 0:
        raise ValueError("latest_published_at không được sau checked_at")
    return {
        "age_minutes": round(delta_seconds / 60, 2),
        "action": "WARN" if delta_seconds > threshold * 60 else "PASS",
    }


def baseline_band(history: list, observed, sensitivity: float = 3, direction: str = "drop") -> dict:
    """Nhận lịch sử cùng khung giờ, giá trị quan sát, hệ số nhạy và hướng theo dõi.
    Kỳ vọng là trung bình lịch sử, độ lệch chuẩn mẫu (n−1), dải là kỳ vọng ± sensitivity·std.
    Trả {"expected", "lower", "upper", "z_score", "action"} với các số làm tròn 2 chữ số.
    direction nhận "drop", "spike" hoặc "both"; WARN khi quan sát ra ngoài dải về phía theo dõi.
    Độ lệch chuẩn 0 cho z_score None và vẫn WARN nếu quan sát khác kỳ vọng theo hướng theo dõi.
    Báo lỗi khi lịch sử dưới 2 điểm, có giá trị âm, không phải số hoặc không hữu hạn (NaN, vô cực),
    sensitivity ≤ 0 hoặc không hữu hạn, direction lạ.
    Lịch sử 940, 984, 1.020 cho dải 861,13–1.101,53; hôm nay 260 nên z ≈ −18,0 và WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if direction not in {"drop", "spike", "both"}:
        raise ValueError("direction phải là drop, spike hoặc both")
    sens = _num(sensitivity, "sensitivity")
    if sens <= 0:
        raise ValueError("sensitivity phải dương")
    obs = _num(observed, "observed")
    if obs < 0:
        raise ValueError("observed không được âm")
    if not isinstance(history, list) or len(history) < 2:
        raise ValueError("history cần ít nhất 2 điểm")
    clean_history = [_num(item, "history") for item in history]
    if any(item < 0 for item in clean_history):
        raise ValueError("history không được chứa giá trị âm")

    expected = statistics.mean(clean_history)
    std = statistics.stdev(clean_history)
    lower = expected - sens * std
    upper = expected + sens * std
    z_score = None if std == 0 else round((obs - expected) / std, 2)

    if direction == "drop":
        warn = obs < lower
    elif direction == "spike":
        warn = obs > upper
    else:
        warn = obs < lower or obs > upper

    return {
        "expected": round(expected, 2),
        "lower": round(lower, 2),
        "upper": round(upper, 2),
        "z_score": z_score,
        "action": "WARN" if warn else "PASS",
    }


def distribution_check(history: list, observed: dict, value: str = "paid", sensitivity: float = 3) -> dict:
    """Nhận lịch sử số hàng theo trạng thái của từng lô (kết quả GROUP BY status) và lô quan sát.
    Tính tỷ trọng của trạng thái value trong mỗi lô rồi so bằng baseline_band(direction="both").
    Trả {"share", "expected", "lower", "upper", "z_score", "action"}.
    Báo lỗi khi một lô có tổng 0, khi số hàng âm hoặc không phải số.
    Ba lô trước có paid 22 %, 23 %, 21 %; lô thứ tư còn 4 % nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    def _share(counts: dict) -> float:
        if not isinstance(counts, dict) or not counts:
            raise ValueError("Mỗi lô phải là dict đếm theo trạng thái")
        total = 0.0
        for count in counts.values():
            num = _num(count, "count")
            if num < 0:
                raise ValueError("Số hàng không được âm")
            total += num
        if total <= 0:
            raise ValueError("Tổng số hàng của lô phải dương")
        target = _num(counts.get(value, 0), "target")
        return target / total

    hist_shares = [_share(batch) for batch in history]
    obs_share = _share(observed)
    band = baseline_band(hist_shares, obs_share, sensitivity=sensitivity, direction="both")
    return {"share": round(obs_share, 4), **band}


def slo_check(good: int, total: int, target: float = 0.99) -> dict:
    """Nhận số lượt tốt, tổng số lượt và mục tiêu SLO trong khoảng (0, 1).
    Trả {"sli": float hoặc None, "budget_remaining": float hoặc None, "action": "PASS" hoặc "WARN"}.
    budget_remaining = 1 − bad/((1 − target)·total), có thể âm. Tổng 0 cho None và PASS.
    So tại đúng biên bằng Fraction. Báo lỗi khi good > total, khi số âm, khi target ngoài (0, 1).
    199/200 = 0,995 ≥ 0,99 nên PASS với budget_remaining 0,5.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if isinstance(good, bool) or isinstance(total, bool) or not isinstance(good, int) or not isinstance(total, int):
        raise ValueError("good và total phải là số nguyên")
    tgt = _num(target, "target")
    if good < 0 or total < 0 or good > total or not (0 < tgt < 1):
        raise ValueError("Tham số slo_check ngoài miền hợp lệ")
    if total == 0:
        return {"sli": None, "budget_remaining": None, "action": "PASS"}

    sli_frac = Fraction(good, total)
    target_frac = Fraction(str(tgt))
    budget_frac = Fraction(1) - Fraction(total - good, total) / (Fraction(1) - target_frac)
    return {
        "sli": round(float(sli_frac), 6),
        "budget_remaining": round(float(budget_frac), 6),
        "action": "PASS" if sli_frac >= target_frac else "WARN",
    }
