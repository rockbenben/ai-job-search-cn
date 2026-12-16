"""对已核实的数据做只读计算。从标准输入读 JSON，不访问用户目录。"""
import argparse
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations
import json
import sys

import _cli  # noqa: F401  统一 Windows 管道中的中文输入输出
import scoring

DIMENSIONS = tuple(scoring.DIM_WEIGHTS)
STRONG, REACHABLE, MARGINAL = (low for low, _ in scoring.VERDICT_CEILINGS)


def number(value, low=0, high=100):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"需要 {low} 到 {high} 之间的数字")
    return Decimal(str(value))


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("编号或技能名不能为空")
    return value.strip()


def array(value):
    if not isinstance(value, list):
        raise ValueError("需要 JSON 数组")
    return value


def weight_tenths(score):
    """分低可能是方向不对，避免把不相关的岗位排在学习清单前面。"""
    if score is None:
        return 0
    value = number(score)
    if REACHABLE <= value < STRONG:
        return 10
    return 3 if MARGINAL <= value < REACHABLE else 0


def skills(data):
    """jobs 每项含 id、可空 score、skills 和可选 advanced。无正文的岗不传入。"""
    jobs = {}
    for item in array(data["jobs"]):
        key = label(item["id"])
        names = {label(s) for s in array(item["skills"])}
        advanced = {label(s) for s in array(item.get("advanced", []))}
        if not advanced <= names:
            raise ValueError("进阶任务必须属于同一岗位的技能")
        score = item.get("score")
        job = jobs.setdefault(key, {"score": None, "skills": set(), "advanced": set()})
        if score is not None:
            number(score)
            if job["score"] not in (None, score):
                raise ValueError("同一岗位的评分不一致，请核对来源")
            job["score"] = score
        job["skills"].update(names)
        job["advanced"].update(advanced)

    totals = {}
    for key, job in jobs.items():
        points = weight_tenths(job["score"])
        for name in job["skills"]:
            row = totals.setdefault(name, {"skill": name, "jobs": [], "advanced": [], "points": 0})
            row["jobs"].append(key)
            if name in job["advanced"]:
                row["advanced"].append(key)
            row["points"] += points
    for row in totals.values():
        row["count"] = len(row["jobs"])
        row["advanced_count"] = len(row["advanced"])
        row["points"] /= 10
    return {"total": len(jobs), "unscored": sum(j["score"] is None for j in jobs.values()),
            "skills": sorted(totals.values(), key=lambda r: (-r["points"], -r["count"], r["skill"]))}


def annual(pay):
    """人民币元。只接受年包或月薪与薪数，缺薪数时显式标记假设。"""
    if isinstance(pay, dict) and set(pay) in ({"monthly"}, {"monthly", "months"}):
        return number(pay["monthly"], 0.01, 10**10) * number(pay.get("months", 12), 1, 100)
    return number(pay, 0.01, 10**12)


def money(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def probation_loss(terms):
    if terms is None:
        return None
    base = number(terms["monthly"], 0.01, 10**10)
    fraction = number(terms["paid_pct"]) / 100
    months = number(terms["months"], 0, 12)
    return money(base * months * (1 - fraction))


def vector(values):
    if not isinstance(values, dict) or set(values) != set(DIMENSIONS):
        raise ValueError("评分和权重须使用完整的四个维度")
    return {k: float(number(values[k])) for k in DIMENSIONS}


def offers(data):
    """pay 为年包或 {monthly, months}，dims 与 weights 按评分维度命名。"""
    weights = scoring.DIM_WEIGHTS
    if "weights" in data:
        weights = vector(data["weights"])
        if sum(Decimal(str(x)) for x in weights.values()) != 100:
            raise ValueError("四项权重之和必须为 100")
        weights = {k: v / 100 for k, v in weights.items()}

    assumed = []

    def amount(value, key):
        if value is None:
            return None
        total = annual(value)
        if isinstance(value, dict) and "months" not in value:
            assumed.append(key)
        return total

    current = amount(data.get("current"), "current")
    floor = amount(data.get("floor"), "floor")
    result = {"assumed_12": assumed, "offers": [], "pairs": []}
    if "expected" in data:
        low, high = array(data["expected"])
        low, high = amount(low, "low"), amount(high, "high")
        if low is None or high is None or low > high:
            raise ValueError("请按从低到高提供期望区间")
        result["opening"] = money(high)
        result["target_range"] = [money(low), money((low + high) / 2)]
    amounts = {}
    if not array(data["offers"]):
        raise ValueError("至少需要一份真实报价")
    for item in data["offers"]:
        key = label(item["id"])
        if key in amounts:
            raise ValueError("每份报价需要不同的编号")
        pay = amounts[key] = amount(item["pay"], f"offer:{key}")
        dims = item.get("dims")
        total = scoring.composite(vector(dims), weights=weights) if dims is not None else None
        result["offers"].append({
            "probation_loss": probation_loss(item.get("probation")),
            "id": key, "annual": money(pay) if pay else None, "score": total,
            "below_floor": pay < floor if pay and floor else None,
            "raise_pct": money((pay / current - 1) * 100) if current and pay else None,
        })
    for a, b in combinations(result["offers"], 2):
        x, y = amounts[a["id"]], amounts[b["id"]]
        known = a["score"] is not None and b["score"] is not None
        result["pairs"].append({
            "ids": [a["id"], b["id"]],
            "annual_gap": money(abs(x - y)) if x and y else None,
            "check_terms": abs(x - y) <= min(x, y) * Decimal(".05") if x and y else None,
            "tied": abs(a["score"] - b["score"]) <= 5 if known else None,
        })
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("skills", "offers"))
    args = parser.parse_args(argv)
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("需要 JSON 对象")
        result = (skills if args.mode == "skills" else offers)(data)
    except (KeyError, ValueError, TypeError) as exc:
        parser.error(f"请检查输入字段和取值（{exc}）")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
