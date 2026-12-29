"""Golden set, recorded runs and small helpers shared by every step."""
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

GOLDEN, RESULTS = ROOT / "golden", ROOT / "eval" / "results"
BASELINE = ROOT / "eval" / "regression" / "baseline.json"


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".tmp")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    part.replace(path)


def questions():
    return read(GOLDEN / "questions.json")["questions"]


def number(printed):
    """'(1,608,817)' -> -1608817.0, '21.24%' -> 0.2124"""
    value = float(re.sub(r"[(),%]", "", printed))
    return -value if printed.startswith("(") else value / 100 if printed.endswith("%") else value


def expected(fact):
    """The correct value in the fact's unit, from printed numbers only."""
    if "calc" in fact:
        if not re.fullmatch(r"[\d,.\s()*/+-]+", fact["calc"]):
            raise ValueError(f"Not a calculation: {fact['calc']}")
        return eval(fact["calc"].replace(",", ""), {"__builtins__": {}})
    value = number(fact["printed"])
    return value * {"bn": 1e-6, "%": 100, "Rs": 1}[fact["unit"]]


def in_unit(value, unit):
    """An app value (Rs thousand, or a fraction for ratios) in a fact's unit."""
    return value * {"bn": 1e-6, "%": 100, "Rs": 1}[unit]


def close(a, b):
    return abs(a - b) <= max(abs(b) * 1e-4, 0.006)


def golden_report():
    """What Docling read from the report, so figures can be checked without Docling or a model."""
    return json.loads(gzip.decompress((GOLDEN / "report.json.gz").read_bytes()))


def fingerprint():
    """Changes when the code or questions behind a recorded run change."""
    text = "".join((ROOT / p).read_text(encoding="utf-8") for p in ("backend/ubl_rag.py", "golden/questions.json"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def share(top, bottom):
    return top / bottom if bottom else None


def mean(values):
    values = list(values)
    return share(sum(values), len(values))


def percentile(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, round(p * (len(values) - 1)))] if values else None


def metric(name, value, target=None, better="higher", unit="share", n=None):
    return {"name": name, "value": None if value is None else round(value, 4), "target": target, "better": better, "unit": unit, "n": n}
