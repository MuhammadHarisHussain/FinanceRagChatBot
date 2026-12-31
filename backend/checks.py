"""Checks a written answer against the evidence the model was given, with fixed rules and no language model.

An invented number is easy to see. These find a real number used wrongly: for another period, item or unit, with the
wrong direction, or with a citation that does not hold it. A rule only speaks up when the evidence contradicts the answer,
so no warning means "nothing found", not "proven correct"."""
import re

CITE = re.compile(r"\[[^\]]*\b(?:F|S\d+)\b[^\]]*\]")
UP = r"\b(rose|risen|rise|rising|increas\w*|gr[eo]w\w*|higher|improv\w*|surg\w*|up)\b"
DOWN = r"\b(fell|fall\w*|declin\w*|decreas\w*|lower|reduc\w*|drop\w*)\b"
NAMES = [  # longest first, so 'non-interest income' is not read as 'interest income'
    ("Total non mark-up / interest income", r"non[- ]?(?:mark-?up|interest)(?: */ *(?:non-)?interest)? income"),
    ("Net mark-up / interest income", r"net (?:mark-?up|interest)(?: */ *interest)? income|net mark-?up"),
    ("Mark-up / interest expensed", r"(?:mark-?up|interest) (?:/ interest )?expens\w+"),
    ("Mark-up / interest earned", r"(?:mark-?up|interest) (?:/ interest )?earned"),
    ("Fee and commission income", r"fees?(?: and commission)? income"), ("Total income", r"total income"),
    ("Operating expenses", r"operating (?:expenses|costs)"), ("Profit before taxation", r"profit before tax\w*"),
    ("Profit after taxation", r"profit after tax\w*|net profit"), ("Earnings per share (Rs)", r"earnings per share|\beps\b"),
    ("NPL ratio", r"npl ratio|non-performing loans? ratio"),
    ("Stage 3 coverage of NPLs", r"(?:stage 3 )?coverage(?: ratio)?(?: of (?:npls?|non-performing loans))|stage 3 coverage|npl coverage"),
    ("Non-performing loans", r"non-performing loans|\bnpls?\b"),
    ("Net advances-to-deposits", r"(?:net )?advances?[- ]to[- ]deposits?(?: ratio)?"), ("Deposits and other accounts", r"deposits(?: and other accounts)?"),
    ("Total capital adequacy ratio", r"capital adequacy ratio"), ("Liquidity coverage ratio", r"liquidity coverage ratio"),
]
MORE_NAMES = [  # items a person may be misled about, but whose direction words are too loose to judge
    ("CET1 ratio", r"\bcet-?1\b|common equity tier 1"), ("Total capital adequacy ratio", r"\bcar\b"), ("Leverage ratio", r"leverage ratio"),
    ("Net stable funding ratio", r"net stable funding ratio|\bnsfr\b"), ("Liquidity coverage ratio", r"\blcr\b"),
    ("Staff compensation", r"(?:staff|employee|personnel) (?:costs?|compensation|expens\w+)|compensation expens\w+"),
    ("Effective tax rate", r"effective tax rate"), ("Taxation", r"\btax(?:ation)?\b"), ("Cost-to-income", r"cost[- ]to[- ]income"),
    ("Credit loss allowance charge / (reversal)", r"credit loss|provision\w*"), ("Total assets", r"total assets"),
    ("Net operating cash flow", r"operating cash flow|operating activities"), ("Net investing cash flow", r"investing (?:cash flow|activities)"),
    ("Net financing cash flow", r"financing (?:cash flow|activities)"),
]
LOWER_IS_BETTER = {"Non-performing loans", "NPL ratio", "Operating expenses"}
MONTH = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_M = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DATE = rf"(?:\d{{1,2}}(?:st|nd|rd|th)? )?({_M})\.?(?: \d{{1,2}}(?:st|nd|rd|th)?)?,?[ '\u2019-]*(20\d\d|(?<=['\u2019])\d\d)\b"
_LENGTH = {"three": 3, "six": 6, "nine": 9, "twelve": 12, "quarter": 3, "half": 6, "year": 12}
PERIODS = [
    (re.compile(r"\bfy ?'?(20\d\d|\d\d)\b", re.I), lambda m: (_year(m[1]), 12, 12)),
    (re.compile(r"\bq([1-4])[ '\u2019-]*(20\d\d|(?<=['\u2019])\d\d)\b", re.I), lambda m: (_year(m[2]), int(m[1]) * 3, 3)),
    (re.compile(r"\b(first|second|third|fourth) quarter (?:of )?(20\d\d)\b", re.I),
     lambda m: (int(m[2]), ("first", "second", "third", "fourth").index(m[1].lower()) * 3 + 3, 3)),
    (re.compile(rf"\b(\d+)m to {_DATE}", re.I), lambda m: (_year(m[3]), MONTH[m[2][:3].lower()], int(m[1]))),
    (re.compile(rf"\b(\d+|three|six|nine|twelve)[- ]months?(?: period)? (?:ended|ending|to)(?: on)? {_DATE}", re.I),
     lambda m: (_year(m[3]), MONTH[m[2][:3].lower()], int(m[1]) if m[1].isdigit() else _LENGTH[m[1].lower()])),
    (re.compile(rf"\b(quarter|half|year)(?: year)? (?:ended|ending)(?: on)? {_DATE}", re.I),
     lambda m: (_year(m[3]), MONTH[m[2][:3].lower()], _LENGTH[m[1].lower()])),
    (re.compile(rf"\b{_DATE}", re.I), lambda m: (_year(m[2]), MONTH[m[1][:3].lower()], None)),
    (re.compile(r"\b(20\d\d)\b"), lambda m: (int(m[1]), None, None)),
]
SCALE = {"trillion": 1e12, "tn": 1e12, "billion": 1e9, "bn": 1e9, "million": 1e6, "mn": 1e6, "thousand": 1e3}
CLAIM = re.compile(r"(?P<rs>\b(?:Rs\.?|PKR)\s*)?(?P<sign>[-+(]?)(?P<n>(?<![\w.,])\d[\d,]*(?:\.\d+)?)\)?"
                   r"(?:\s*(?P<unit>%|per ?cent\b|percentage points\b|points\b|trillion\b|tn\b|billion\b|bn\b|million\b|mn\b|thousand\b))?", re.I)
COMPARED = r"\b(from|compared|versus|vs|against|than|previous(?:ly)?|prior|earlier|last year|between)\b"
BASE = r"\b(?:compared (?:to|with)|versus|vs\.?|than|against|over|relative to)[\s(]*(?:(?:in|at|the|end|of|on|as|for|year|ended|ending)\b\s*)*$"
MONTH_END = re.compile(rf"\b{_M}\.? (?:28|29|30|31)\b,?|\b(?:28|29|30|31)(?:st|th)? {_M}\b", re.I)  # "years ending December 31", without a year
JOINED = re.compile(r"[\s()*_]*(?:(?:in|at|as of|as at|for|on|during|by|the|end of|of|period|year|ended|ending|unconsolidated|consolidated)\b[\s()*_]*)*", re.I)
UNSURE = r"\b(not|no|never|would|could|may|might|will|if|scenario|assum\w*|offset\w*|slow\w*|pace|expect\w*|less|limit\w*)\b|n't\b"


def _year(text):
    return int(text) if len(text) == 4 else 2000 + int(text)


def sentences(answer):
    """Sentences and list items; a citation after the full stop stays with its sentence."""
    return [p for p in parts(answer) if len(re.findall(r"[A-Za-z]{2,}", CITE.sub("", p))) >= 4
            and not re.match(r"\s*(#|\*\*[^*]+\*\*:?\s*$)", p) and not p.rstrip().endswith(":")]


def parts(answer):
    return [p.strip() for p in re.split(r"\n+|(?<!Rs\.)(?<=[.!?])\s+(?=[^\[\s])", answer) if p.strip()]


def sources(evidence):
    """{'F': the figures and signals, 'S1': first passage, ...}"""
    figures, _, passages = evidence.partition("\n\nPASSAGES\n")
    pieces = re.split(r"(?:^|\n\n)\[S(\d+)\] ", passages)
    return {"F": figures, **{f"S{n}": text for n, text in zip(pieces[1::2], pieces[2::2])}}


def items(text, names=NAMES + MORE_NAMES):
    """[(position, item)] for the figures a text names."""
    left, found = text.lower(), []
    for name, pattern in names:
        for m in re.finditer(pattern, left):
            found.append((m.start(), name))
        left = re.sub(pattern, lambda m: " " * len(m[0]), left)
    return sorted(found)


def periods(text):
    """[(start, end, (year, month or None, months covered or None))]"""
    found = []
    for pattern, read in PERIODS:
        for m in pattern.finditer(text):
            found.append((m.start(), m.end(), read(m)))
        text = pattern.sub(lambda m: " " * len(m[0]), text)
    return sorted(found)


def blank(text, spans):
    for start, end in spans:
        text = text[:start] + " " * (end - start) + text[end:]
    return text


def claims(text):
    """Figures with a unit: [{start, end, text, value, half, kind}]. Money is in rupees; `half` is the rounding allowed."""
    text = CITE.sub(lambda m: " " * len(m[0]), text)
    text, found = blank(text, [p[:2] for p in periods(text)]), []
    for m in CLAIM.finditer(text):
        unit, size = (m["unit"] or "").lower(), float(m["n"].replace(",", ""))
        half = .5 * 10 ** -len(m["n"].partition(".")[2])
        if unit in SCALE:
            kind, scale = "money", SCALE[unit]
        elif unit.startswith("per") and "point" not in unit or unit == "%":
            kind, scale = "%", 1
        elif m["rs"] and not unit:
            kind, scale = "Rs", 1
        else:
            continue
        found.append({"start": m.start(), "end": m.end(), "text": m[0].strip(" ()"), "value": size * scale, "half": half * scale, "kind": kind,
                      "digits": len(re.sub(r"\D", "", m["n"]).lstrip("0"))})
    return found


def table(evidence):
    """The FIGURES table as rows: {name, item, change, period, order, value, half, kind}"""
    rows = []
    for line in evidence.partition("FIGURES [F]")[2].partition("YEAR-ON-YEAR SIGNALS")[0].splitlines():
        cells = [c.strip() for c in line.split(" | ")]
        when, value = periods(cells[1]) if len(cells) >= 3 else [], claims(cells[2]) if len(cells) >= 3 else []
        if when and value:
            year, month, months = when[0][2]
            named = items(cells[0])
            rows.append({**value[0], "name": cells[0], "item": named[0][1] if named else cells[0], "period": cells[1],
                         "change": bool(re.search(r"growth| share of | change from |^SCENARIO", cells[0])), "order": (year, month, months or 0),
                         "sign": -1 if "-" in cells[2] else 1})
    return rows


def same(claim, row):
    return claim["kind"] == row["kind"] and abs(claim["value"] - row["value"]) <= max(claim["half"], row["half"]) * 1.001


def fits(row, period):
    (year, month, months), (y, m, n) = period, row["order"]
    return y == year and (month is None or m == month) and (months is None or n in (0, months))


def period_of(claim, text, when, others):
    """The period a sentence gives for one figure, or None when that is not clear."""
    label = next((p for p in when if re.fullmatch(r"[\s*_]*:[\s*_]*", text[p[1]:claim["start"]])), None)
    if label:  # "Q1 2025: Rs 35.6 billion"
        return label[2]
    when = [p for p in when if p[0] < claim["end"] or not re.match(r"[\s*_]*:", text[p[1]:])]  # a later label is for the next figure
    after = next((p for p in when if p[0] >= claim["end"]), None)
    if after and JOINED.fullmatch(text[claim["end"]:after[0]]) and not re.match(r"[\s*_]*:", text[after[1]:]):
        return after[2]
    before = [p for p in when if p[1] <= claim["start"]]
    earlier = max([o["end"] for o in others if o["end"] <= claim["start"]] + [0])
    if before:
        if re.search(BASE, text[:before[-1][0]], re.I):
            return None  # "13% more than in 2022, with a ratio of 14%": that year is only what the figure before is compared with
        if any(o["end"] <= before[-1][0] and JOINED.fullmatch(text[o["end"]:before[-1][0]]) for o in others):
            return None  # that period belongs to an earlier figure
        between = text[max(before[-1][1], earlier):claim["start"]]
        moved = earlier > before[-1][1] and re.search(r"\bto\b", between, re.I)
        return None if moved or re.search(COMPARED, between, re.I) else before[-1][2]
    if len({p[2] for p in when}) == 1 and not re.search(COMPARED, text[earlier:when[0][0]], re.I) and not re.search(BASE, text[:when[0][0]], re.I):
        return when[0][2]
    return None


def amounts(text):
    """Every amount of money a source states, in rupees. Numbers without a unit are in thousands, as UBL's statements are."""
    found = [c["value"] for c in claims(text) if c["kind"] in ("money", "Rs")]
    scales = [1e3] + ([1e6] if re.search(r"in millions?|million'", text, re.I) else [])
    return found + [float(n.replace(",", "")) * s for n in re.findall(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?!\.?\d)", text) for s in scales]


def small_numbers(answer, evidence):
    """Invented whole numbers up to 12 with a unit, such as '9 percent'. Without a unit they are too common to judge."""
    known, bad = claims(evidence), []
    for part in parts(answer):
        for c in claims(part):
            if c["digits"] <= 2 and "." not in c["text"] and c["kind"] != "Rs" and re.search(r"(?<!\d)(\d|1[0-2])(?!\d)", c["text"]):
                values = [k["value"] for k in known if k["kind"] == "%"] if c["kind"] == "%" else amounts(evidence)
                if not any(abs(c["value"] - v) <= c["half"] * 1.001 for v in values):
                    bad.append(c["text"])
    return bad


def wrong_labels(question, answer, evidence):
    """Real figures given for the wrong period, item or unit: [{kind, text, sentence}]"""
    rows, given, found, recent = table(evidence), sources(evidence), [], [n for _, n in items(question)]
    for part in parts(answer):
        text = CITE.sub(lambda m: " " * len(m[0]), part)
        when, named, stated = periods(text), items(text), claims(part)
        cited = [m for m in re.findall(r"\b(F|S\d+)\b", " ".join(CITE.findall(part))) if m in given]
        passages = " ".join(given[m] for m in cited if m != "F")
        about = {n for _, n in named} or set(recent)
        for c in stated:
            if c["kind"] == "money" or c["kind"] == "Rs" and c["value"] >= 1e6:
                known = amounts(" ".join(given[m] for m in cited) or evidence)
                close = lambda k: any(abs(c["value"] * k - v) <= c["half"] * k * 1.001 for v in known)
                if not close(1) and any(close(k) for k in (1e3, 1e6, 1e-3, 1e-6)):
                    found.append({"kind": "unit", "text": f"{c['text']}: the unit does not match the report", "sentence": part})
                    continue
            match = [r for r in rows if same(c, r)]
            if not match:
                continue
            period = period_of(c, text, when, stated)
            mine = [r for r in match if r["item"] in about]
            if period and mine and not any(fits(r, period) for r in match) and not (all(r["change"] for r in mine) and len({p[2] for p in when}) > 1):
                right = next((r for m in mine for r in rows if r["name"] == m["name"] and fits(r, period)), None)
                if right:
                    found.append({"kind": "period", "text": f"{c['text']} is {mine[0]['name']} for {mine[0]['period']}, not {right['period']}", "sentence": part})
                    continue
            start = max([o["end"] for o in stated if o["end"] <= c["start"]] + [0])
            near = {n for at, n in named if start <= at < c["start"]}
            if len(near) == 1 and not mine and c["digits"] >= 3 and any(r["item"] in near and r["kind"] == c["kind"] for r in rows):
                if not any(same(c, k) for k in claims(passages)):
                    found.append({"kind": "item", "text": f"{c['text']} is {match[0]['name']}, not {next(iter(near))}", "sentence": part})
        recent = [n for _, n in named] or recent
    return found


def earlier_first(sentence, clause):
    """Does the sentence compare an earlier year with a later one ('lower in 2023 than in 2024'), and the clause speak of the earlier one?"""
    sides = re.split(r"\b(?:than|compared|versus|vs)\b", sentence, maxsplit=1, flags=re.I)
    if len(sides) < 2:
        return False
    word = list(re.finditer(r"\b(?:higher|lower)\b", sides[0], re.I))
    if not word:
        return False
    # The year just after "lower" is the one it speaks of, or else the last one before it
    year = lambda text: [p[2][0] for p in periods(text)]
    first, last = year(sides[0][word[-1].end():])[:1] or year(sides[0][:word[-1].start()])[-1:], year(sides[1])[:1]
    own = year(clause)
    return bool(first and last and first < last and (not own or first[0] in own))


def wrong_directions(answer, evidence):
    """'Rose' for a figure that fell, or the other way round."""
    if "\nSCENARIO" in evidence:
        return []  # a what-if says how a figure would move, not how it moved
    rows, found = [r for r in table(evidence) if not r["change"]], []
    for part in parts(answer):
        whole = [p[2] for p in periods(part)]
        for clause in re.split(r"[;,\n]|(?<!\d)\.\s|\b(?:and|but|while|whereas|despite|although|due to|driven by|because|as a result of)\b", CITE.sub("", part)):
            named = {n for _, n in items(clause, NAMES)}
            left = clause.lower()
            for _, pattern in NAMES:
                left = re.sub(pattern, " ", left)
            up, down = re.search(UP, left), re.search(DOWN, left)
            if len(named) != 1 or bool(up) == bool(down) or re.search(UNSURE, left):
                continue
            item = next(iter(named))
            # "lower in 2023 than in 2024" says that the figure rose
            backwards = (up or down)[0] in ("higher", "lower") and earlier_first(part, clause)
            rose = bool(up) != backwards
            if "improv" in (up or down)[0] and item in LOWER_IS_BETTER:
                continue
            mine = sorted((r for r in rows if r["item"] == item), key=lambda r: r["order"])
            asked = whole if backwards else [p[2] for p in periods(clause)] or whole
            ends = [r for r in mine if any(fits(r, p) for p in asked)] if asked else mine[-1:]
            moves = set()
            for r in ends:
                before = [b for b in mine if b["order"] < r["order"] and b["order"][2] == r["order"][2]]
                if r["order"][2]:  # never another part of the year
                    before = [b for b in before if b["order"][1] == r["order"][1]]
                for b in before:
                    if b in ends or not backwards and (b["order"][0] == r["order"][0] - 1 or b is before[-1]):
                        moves.add((r["value"] * r["sign"] > b["value"] * b["sign"]) - (r["value"] * r["sign"] < b["value"] * b["sign"]))
            if moves == {-1 if rose else 1}:
                says = f'"{(up or down)[0]}"' + (" for the earlier period" if backwards else "")
                found.append({"kind": "direction", "text": f"{item} {'fell' if rose else 'rose'}, but the answer says {says}", "sentence": part})
    return found


def bad_citations(answer, evidence, unsupported):
    """Figures without a citation, or whose cited source does not hold them. `unsupported(text, source)` lists missing numbers."""
    given, found, invented = sources(evidence), [], set(unsupported(answer, evidence))
    for part in parts(answer):
        marks = re.findall(r"\b(F|S\d+)\b", " ".join(CITE.findall(part)))
        for mark in sorted(set(marks) - set(given)):
            found.append({"kind": "citation", "text": f"Source [{mark}] does not exist", "sentence": part})
        valid = [m for m in marks if m in given]
        stated = claims(part)
        if stated and not marks:
            found.append({"kind": "citation", "text": f"No source is given for {stated[0]['text']}", "sentence": part})
        elif stated and valid:
            text = MONTH_END.sub(" ", blank(part, [p[:2] for p in periods(part)]))
            missing = [n for n in unsupported(text, " ".join(given[m] for m in valid)) if n not in invented]
            if missing:
                found.append({"kind": "citation", "text": f"{', '.join(missing)} is not in the source cited ({', '.join(dict.fromkeys(valid))})", "sentence": part})
    return found


def warnings(question, answer, evidence, unsupported):
    """All of the above, once each."""
    found = (wrong_labels(question, answer, evidence) + wrong_directions(answer, evidence)
             + bad_citations(answer, evidence, lambda text, source: unsupported(text, source + " " + question)))
    return list({(w["kind"], w["text"]): w for w in found}.values())
