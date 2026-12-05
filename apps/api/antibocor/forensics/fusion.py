"""Evidence fusion over independent channels.

Every printed question in the papers in use is compared with the evidence
through five channels: the decoded paper code, the wording (digits masked),
the printed numbers read near that wording, the numbers and operators of a
displayed equation, and the semantic rank. Their agreement ranks candidate
questions, families, papers and storage sites, and fixed rules turn it into a
lead or an abstention. A lead is a suggestion for examiner review: fusion never
confirms anything, and its scores are heuristics, not probabilities.
"""
from collections import Counter
import re
import unicodedata

from rapidfuzz import fuzz

from antibocor.domain.models import Compilation, ExamForm

WORDING = 85            # wording score at which a question's wording agrees
COVERAGE = 0.6          # share of the stem the aligned wording must cover
FAMILY_SPAN = 30        # non-digit characters a family-level match must span
WEAK_WORDING = 60       # below this, wording alone lists nothing and a short reading's numbers all count
PAPER_WORDING = 70      # wording that lists a paper without other support
PARAPHRASE_WORDING = 50 # wording a paraphrase needs with all its numbers and semantic rank 1
NUMBER_PAD = 15         # characters searched for numbers around the aligned wording
SHORT_READING = 400     # readings up to this length count every number when the wording is weak
MIN_READING = 12        # normalised characters needed before wording is compared
LEVELS = {"instance": 2, "family": 1, "none": 0}
SCORE_NOTE = "Scores rank the evidence; they are heuristics, not probabilities. A lead is for examiner review and never confirms anything."
CODE_CONFLICT = "The decoded paper code conflicts with the questions read."
TOKEN = re.compile(r"(?:\w|(?<=\d)[.,](?=\d))+")      # words; a point or comma between digits stays in its number
NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"  # 1,250.50, 2.5 and 72 are one number each
TIMES = re.compile(r"(?<=\d)\s+[xX]\s+(?=\d)")  # 5 x 3; not the term 3x before a number, nor 3x2 read from 3x²


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(TOKEN.findall(value))


def _canonical(number: str) -> str:
    """One spelling per value: grouping commas and trailing decimal zeros dropped (RM1,250.50 is 1250.5)."""
    whole, _, fraction = number.replace(",", "").partition(".")
    fraction = fraction.rstrip("0")
    return f"{int(whole)}.{fraction}" if fraction else str(int(whole))


def _numbers(text: str) -> list[tuple[int, int, str]]:
    """Start, end and canonical value of every number in normalised text."""
    return [(m.start(), m.end(), _canonical(m.group())) for m in re.finditer(NUMBER, text)]


def _math_expressions(text: str) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Extract comparable number/operator sequences without executing them.

    Only explicit arithmetic operators are compared. If OCR omits an operator,
    extraction cannot establish a contradiction and other evidence must decide.
    A spaced ``x`` between digits is a multiplication sign.
    """
    expressions = []
    for match in re.finditer(r"\d[\dxX%()\s+\-−–×*/=]*", TIMES.sub("×", unicodedata.normalize("NFKC", text))):
        value = match.group().replace("−", "-").replace("–", "-")
        numbers = tuple(re.findall(r"\d+", value))
        operators = tuple(re.findall(r"[+\-×*/=]", value))
        if len(numbers) >= 2 and operators:
            expressions.append((numbers, operators))
    return expressions


def _operator_conflict(stem: str, observed: str) -> bool:
    expected = _math_expressions(stem)
    evidence = _math_expressions(observed)
    # Same ordered numbers and a different explicit operator sequence is
    # contradictory. A matching expression elsewhere prevents a false alarm
    # on a multi-question page; this channel does not infer missing operators.
    comparable = [(wanted_ops, found_ops) for wanted_numbers, wanted_ops in expected for found_numbers, found_ops in evidence if wanted_numbers == found_numbers]
    return bool(comparable) and all(wanted != found for wanted, found in comparable)


def _unit_values(text: str) -> dict[str, set[str]]:
    """Explicit adjacent units give extra evidence about what a number means."""
    found: dict[str, set[str]] = {}
    pattern = rf"\brm\s*({NUMBER})\b|\b({NUMBER})\s*(cm|mm|km|kg|ml|hours|hour|years|year|minutes|minute|min|n|m|g|s)\b"
    for match in re.finditer(pattern, text):
        unit = "rm" if match.group(1) is not None else match.group(3)
        number = match.group(1) or match.group(2)
        found.setdefault(unit, set()).add(_canonical(number))
    return found


def _reading_order(lines: list[dict]) -> list[int]:
    """Keep separate side-by-side OCR columns together when a clear gutter exists.

    Coordinates are local to a file and page. A split is only used where no
    OCR box crosses a substantial empty gutter and both sides contain several
    substantial lines at overlapping heights. Unboxed or revised text keeps its
    original order: its position on the image is unknown.
    """
    groups: dict[tuple, list[int]] = {}
    for index, line in enumerate(lines):
        groups.setdefault((line.get("file", 0), line.get("page", 0)), []).append(index)
    ordered: list[int] = []
    for indices in groups.values():
        if any(not isinstance(lines[i].get("box"), (list, tuple)) or len(lines[i]["box"]) != 4 for i in indices):
            ordered.extend(indices)
            continue
        boxes = [(lines[i]["box"], i) for i in indices]
        boxes.sort(key=lambda item: item[0][0])
        if not boxes:
            continue
        left_edge = min(box[0] for box, _ in boxes)
        right_edge = max(box[2] for box, _ in boxes)
        extent = right_edge - left_edge
        rightmost = boxes[0][0][2]
        best: tuple[float, int] | None = None
        for position in range(1, len(boxes)):
            gap = boxes[position][0][0] - rightmost
            if gap > max(20, extent * 0.05) and (best is None or gap > best[0]):
                best = (gap, position)
            rightmost = max(rightmost, boxes[position][0][2])
        if best is None:
            ordered.extend(indices)
            continue
        position = best[1]
        left, right = boxes[:position], boxes[position:]
        substantial = lambda group: sum(len(lines[i].get("text", "").strip()) >= 12 for _, i in group)
        vertical_overlap = min(max(box[3] for box, _ in left), max(box[3] for box, _ in right)) - max(min(box[1] for box, _ in left), min(box[1] for box, _ in right))
        if (substantial(left) < 2 or substantial(right) < 2 or vertical_overlap <= 0
                or max(box[2] for box, _ in left) - left_edge < extent * 0.2
                or right_edge - min(box[0] for box, _ in right) < extent * 0.2):
            ordered.extend(indices)
            continue
        for column in (left, right):
            ordered.extend(i for _, i in sorted(column, key=lambda item: (item[0][1], item[0][0])))
    return ordered


def reading(lines: list[dict]) -> dict:
    """Normalised evidence lines joined by spaces, with each line's character range.

    ``words`` masks every digit with ``#`` so offsets stay aligned with ``text``.
    """
    parts: list[str] = []
    ranges: list[tuple[int, int]] = [(0, 0)] * len(lines)
    position = 0
    for index in _reading_order(lines):
        line = lines[index]
        text = _normalize(line["text"])
        if text:
            position += 1 if parts else 0
            parts.append(text)
        ranges[index] = (position, position + len(text))
        position += len(text)
    text = " ".join(parts)
    return {"text": text, "words": re.sub(r"\d", "#", text), "ranges": ranges,
            "numbers": _numbers(text)}


def _align(stem: str, read: dict) -> dict:
    """Wording, coverage, supporting lines and numbers of one stem against the reading."""
    normal = _normalize(stem)
    words = re.sub(r"\d", "#", normal)
    expected_order = [value for _, _, value in _numbers(normal)]
    expected = Counter(expected_order)
    if len(read["text"]) < MIN_READING or not words:
        return {"wording": 0.0, "coverage": 0.0, "dest": (0, 0), "span_chars": 0, "spans": [], "numbers": {"expected": sum(expected.values()), "found": 0}, "number_order_conflict": False}
    match = fuzz.partial_ratio_alignment(words, read["words"])
    if match.score < WEAK_WORDING and len(read["text"]) <= SHORT_READING:
        window = read["numbers"]
        window_text = read["text"]
    else:
        low, high = match.dest_start - NUMBER_PAD, match.dest_end + NUMBER_PAD
        window = [n for n in read["numbers"] if n[0] < high and n[1] > low]
        window_text = read["text"][max(0, low):high]
    found = expected & Counter(value for _, _, value in window)
    # A bag of the same numbers does not prove the same quantities were
    # reported: e.g. exchanging the force and distance changes the question.
    # Only flag an explicit conflict when all expected numbers were read;
    # missing or cropped values remain ambiguous, not contradictory.
    observed = iter(value for _, _, value in window)
    ordered = all(any(value == expected_value for value in observed) for expected_value in expected_order)
    order_conflict = bool(expected_order) and sum(found.values()) == sum(expected.values()) and not ordered
    expected_units, observed_units = _unit_values(normal), _unit_values(window_text)
    unit_conflict = any(len(values) == len(observed_units[unit]) == 1 and values != observed_units[unit]
                        for unit, values in expected_units.items() if unit in observed_units)
    return {"wording": round(match.score, 1), "coverage": round((match.src_end - match.src_start) / len(words), 2), "dest": (match.dest_start, match.dest_end),
            "span_chars": sum(char != "#" for char in words[match.src_start:match.src_end]),
            "spans": [i for i, (start, end) in enumerate(read["ranges"]) if start < match.dest_end and end > match.dest_start],
            "numbers": {"expected": sum(expected.values()), "found": sum(found.values())}, "number_order_conflict": order_conflict or unit_conflict}


def _equation(math: dict[str, str] | None, lines: list[dict]) -> str | None:
    """"exact" when a line shows the displayed equation; "operators_differ" when only its numbers match."""
    expected = _math_expressions(math["text"]) if math else []
    if not expected:
        return None
    if any(expression in expected for line in lines for expression in _math_expressions(line["text"])):
        return "exact"
    return "operators_differ" if any(_operator_conflict(math["text"], line["text"]) for line in lines) else None


def match(extraction: dict, compilation: Compilation) -> dict:
    """Compare every printed question with the evidence on the wording, number, equation and code channels."""
    read = reading(extraction["lines"])
    codes = set(extraction["codes"])
    printed: dict[str, tuple] = {}
    for form in compilation.forms:
        for number, instance in enumerate(form.instances, 1):
            printed.setdefault(instance.id, (instance, []))[1].append((form, number))
    candidates, detail = [], {}
    for instance_id, (instance, places) in sorted(printed.items()):
        alignments = {lang: _align(getattr(instance.stem, lang), read) for lang in ("ms", "en")}
        language = max(alignments, key=lambda lang: (alignments[lang]["wording"], alignments[lang]["coverage"]))
        aligned = alignments[language]
        # A bilingual paper prints each question twice; both copies support the match when both align,
        # and the numbers count as read near either copy (a displayed equation follows the English line).
        strong = [a for lang, a in alignments.items() if lang == language or a["wording"] >= WORDING]
        numbers = max((a["numbers"] for a in strong), key=lambda n: n["found"])
        equation = _equation(instance.math, extraction["lines"])
        places.sort(key=lambda place: place[0].id)
        contradictions = []
        if equation == "operators_differ":
            contradictions.append("The arithmetic operators differ from the evidence.")
        if all(a["number_order_conflict"] for a in strong):
            contradictions.append("The printed numbers appear in a different order or with conflicting units.")
        candidates.append({
            "instance_id": instance_id, "family_id": instance.family_id, "form_ids": [form.id for form, _ in places],
            "batch_ids": sorted({form.batch_id for form, _ in places if form.batch_id}), "storage_site_ids": sorted({form.storage_site_id for form, _ in places}),
            "question_numbers": {form.id: number for form, number in places}, "language": language, "stem": getattr(instance.stem, language),
            "channels": {"code": any(form.id in codes for form, _ in places), "wording": aligned["wording"], "coverage": aligned["coverage"], "numbers": numbers,
                         "equation": equation, "semantic_rank": None, "semantic_cosine": None},
            "spans": sorted({i for a in strong for i in a["spans"]}), "contradictions": contradictions})
        detail[instance_id] = {"dest": aligned["dest"], "dests": [a["dest"] for a in strong], "span_chars": aligned["span_chars"], "math": instance.math is not None}
    return {"reading": read, "decoded": sorted(form.id for form in compilation.forms if form.id in codes), "candidates": candidates, "detail": detail}


def _all_read(numbers: dict) -> bool:
    return numbers["expected"] > 0 and numbers["found"] == numbers["expected"]


def _level(candidate: dict, detail: dict) -> str:
    channels, numbers = candidate["channels"], candidate["channels"]["numbers"]
    wording = channels["wording"] >= WORDING and channels["coverage"] >= COVERAGE
    if not candidate["contradictions"] and ((wording and _all_read(numbers)) or channels["equation"] == "exact"
                                            or (numbers["expected"] >= 2 and _all_read(numbers) and channels["semantic_rank"] == 1 and channels["wording"] >= PARAPHRASE_WORDING)):
        return "instance"
    if wording and not detail["math"] and detail["span_chars"] >= FAMILY_SPAN:
        return "family"
    return "none"


def _overlap(left: tuple[int, int], right: tuple[int, int]) -> bool:
    shared = min(left[1], right[1]) - max(left[0], right[0])
    return shared > 0 and shared >= 0.5 * min(left[1] - left[0], right[1] - right[0])


def _explained(candidates: list[dict], detail: dict) -> set[str]:
    """Matches whose wording is better explained by another candidate on the same lines.

    Masking digits makes different families with near-identical wording look
    alike, and sibling families can share small numbers. A family-level match
    yields to an instance-level match, or to a better-worded family-level match
    of another family; an instance-level match yields to a better-worded
    instance-level match of another family, on the same evidence.
    """
    explained = set()
    for candidate in candidates:
        if candidate["level"] == "none":
            continue
        for other in candidates:
            rival = other["family_id"] != candidate["family_id"] and other["channels"]["wording"] > candidate["channels"]["wording"]
            stronger = (other["level"] == "instance" and rival) if candidate["level"] == "instance" else \
                other["level"] == "instance" or (other["level"] == "family" and rival)
            if other is not candidate and stronger and any(_overlap(detail[candidate["instance_id"]]["dest"], dest) for dest in detail[other["instance_id"]]["dests"]):
                explained.add(candidate["instance_id"])
                break
    return explained


def _agreeing(channels: dict) -> list[str]:
    """The channels that agree on a candidate; their number ranks candidates of the same level."""
    agrees = {"code": channels["code"], "wording": channels["wording"] >= WORDING and channels["coverage"] >= COVERAGE, "numbers": _all_read(channels["numbers"]),
              "equation": channels["equation"] == "exact", "semantic": channels["semantic_rank"] is not None and channels["semantic_rank"] <= 3}
    return [name for name, agrees in agrees.items() if agrees]


def _rank(candidate: dict) -> tuple:
    channels, numbers = candidate["channels"], candidate["channels"]["numbers"]
    return (-LEVELS[candidate["level"]], -len(candidate["agreeing"]), -channels["wording"], -(numbers["found"] / numbers["expected"] if numbers["expected"] else 0),
            -(channels["semantic_cosine"] or 0), candidate["instance_id"])


def _scope(form: ExamForm) -> dict:
    return {"type": "batch", "id": form.batch_id} if form.batch_id and not form.is_reserve else {"type": "paper", "id": form.id}


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _support(candidate: dict) -> str:
    channels = candidate["channels"]
    words = {"code": "the printed code", "wording": "its wording", "numbers": f"all {channels['numbers']['expected']} numbers",
             "equation": "the displayed equation", "semantic": f"semantic rank {channels['semantic_rank']}"}
    return f"One printed question is supported by {_join([words[name] for name in candidate['agreeing']])}."


def _question_leads(questions: list[dict], decoded: list[str], forms: dict[str, ExamForm]) -> tuple[list[dict], str]:
    """Group instance-level questions by paper, strongest paper first (rules 2 and 3)."""
    groups, remaining = [], list(questions)
    while remaining:
        counts = Counter(form_id for candidate in remaining for form_id in candidate["form_ids"])
        first = {form_id: next(i for i, c in enumerate(remaining) if form_id in c["form_ids"]) for form_id in counts}
        paper = min(counts, key=lambda form_id: (-counts[form_id], form_id not in decoded, first[form_id], form_id))
        groups.append((paper, [c for c in remaining if paper in c["form_ids"]]))
        remaining = [c for c in remaining if paper not in c["form_ids"]]
    leads, reason = [], None
    for paper, members in groups:
        carriers = set.intersection(*(set(c["form_ids"]) for c in members))
        if paper in decoded or (len(members) >= 2 and carriers == {paper}):
            leads.append(_scope(forms[paper]))
            reason = f"The printed code and {len(members)} matching question{'s' if len(members) > 1 else ''} identify this paper." if paper in decoded \
                else f"{len(members)} matching questions are all printed on this paper and on no other."
        else:
            leads += [{"type": "instance", "id": c["instance_id"]} for c in members]
            reason = _support(members[0]) if len(members) == 1 else "The matching questions are each printed on several papers."
    if len(groups) > 1:
        reason = f"The questions read are printed on {len(groups)} different papers; the strongest is the lead and the others are listed."
    return leads, reason


def _lead(ranked: list[dict], decoded: list[str], forms: dict[str, ExamForm], readable: bool) -> tuple[list[dict], str | None, str | None]:
    """Lead rules 1–5. Returns the leads (strongest first), the lead reason and the abstention reason."""
    questions = [c for c in ranked if c["level"] == "instance"]
    if decoded and questions and not set(decoded) & {form_id for c in questions for form_id in c["form_ids"]}:
        return [], None, CODE_CONFLICT
    if questions:
        leads, reason = _question_leads(questions, decoded, forms)
        return leads, reason, None
    matched = [c for c in ranked if c["level"] == "family"]
    if decoded and matched and not set(decoded) & {form_id for c in matched for form_id in c["form_ids"]}:
        return [], None, CODE_CONFLICT
    if len(decoded) == 1:
        return [_scope(forms[decoded[0]])], "Only the printed code identifies this paper; no printed question met the thresholds.", None
    families = list(dict.fromkeys(c["family_id"] for c in matched))
    if len(families) == 1:
        return [{"type": "family", "id": families[0]}], "The wording matches one question family, but its printed numbers were not all found, so no single question is identified.", None
    common = set.intersection(*(set(c["form_ids"]) for c in matched)) if matched else set()
    if len(common) == 1:
        return [_scope(forms[common.pop()])], f"{len(families)} question families match, all printed on this paper.", None
    if not readable:
        return [], None, "No readable text was found."
    if len(families) > 1:
        return [{"type": "family", "id": family} for family in families], f"{len(families)} question families match by wording; they are printed on different papers, so no single paper is identified.", None
    if len(decoded) > 1:
        return [], None, "Codes of several papers were decoded, and no printed question met the thresholds."
    if ranked and ranked[0]["contradictions"]:
        return [], None, f"The closest match has contradictions: {ranked[0]['contradictions'][0].rstrip('.').lower()}."
    return [], None, "No printed question met the matching thresholds."


def paper_label(form: ExamForm, compilation: Compilation) -> str:
    """"Perak paper", "Selangor replacement" or "Reserve 2", as the web app names papers."""
    reserve = re.search(r"-reserve-(\d+)$", form.id)
    if reserve:
        return f"Reserve {reserve.group(1)}"
    name = next((batch.name for batch in compilation.batches if batch.id == form.batch_id), form.batch_id)
    return f"{name} {'paper' if form.id.startswith(f'{compilation.id}-') else 'replacement'}"


def describe(item: dict, compilation: Compilation) -> str:
    """A lead in words: "question 2 on the Selangor paper", "question 1 on Reserve 2", "the whole Sabah paper"."""
    forms = sorted(compilation.forms, key=lambda form: form.id)
    if item["type"] == "instance":
        places = [(form, n) for form in forms for n, instance in enumerate(form.instances, 1) if instance.id == item["id"]]
        label = paper_label(places[0][0], compilation)
        more = f" and {len(places) - 1} other paper{'s' if len(places) > 2 else ''}" if len(places) > 1 else ""
        return f"question {places[0][1]} on {label if label.startswith('Reserve') else f'the {label}'}{more}"
    if item["type"] == "family":
        return f"question family {item['id']}"
    if item["type"] == "batch":
        return f"the whole {next(batch.name for batch in compilation.batches if batch.id == item['id'])} paper"
    return f"the whole {paper_label(next(form for form in forms if form.id == item['id']), compilation)}"


def summary(fusion: dict, compilation: Compilation) -> str:
    """The fused outcome in one line for the step timeline (without the "Lead:" of the page's lead box)."""
    if fusion["lead"] is None:
        reason = fusion["abstention_reason"]
        return f"No lead: {reason[:1].lower()}{reason[1:]}"
    also = "; also " + ", ".join(describe(item, compilation) for item in fusion["other_leads"]) if fusion["other_leads"] else ""
    return f"{_capital(describe(fusion['lead'], compilation))}{also}"


def fuse(extraction: dict, compilation: Compilation, semantic: dict, *, matched: dict | None = None) -> dict:
    """Rank candidate questions, families, papers and storage sites, and choose a lead or abstain.

    ``matched`` is the result of :func:`match` when the caller already ran it.
    The semantic channel only adds a rank; on its own it never yields a lead.
    """
    matched = matched or match(extraction, compilation)
    detail = matched["detail"]
    ranks = {c["instance_id"]: (rank, c["cosine_similarity"]) for rank, c in enumerate(semantic.get("candidates", []), 1)} if semantic.get("status") == "completed" else {}
    candidates = []
    for candidate in matched["candidates"]:
        rank, cosine = ranks.get(candidate["instance_id"], (None, None))
        candidates.append({**candidate, "channels": {**candidate["channels"], "semantic_rank": rank, "semantic_cosine": cosine}})
    for candidate in candidates:
        candidate["level"] = _level(candidate, detail[candidate["instance_id"]])
    explained = _explained(candidates, detail)
    for candidate in candidates:
        candidate["level"] = "none" if candidate["instance_id"] in explained else candidate["level"]
        candidate["agreeing"] = _agreeing(candidate["channels"])
    ranked = sorted(candidates, key=_rank)
    listed = [c for c in ranked if c["level"] != "none" or c["agreeing"] or c["channels"]["wording"] >= WEAK_WORDING]
    forms = {form.id: form for form in compilation.forms}
    decoded = matched["decoded"]
    papers, best = [], {}
    for form in compilation.forms:
        printed = [c for c in ranked if form.id in c["form_ids"]]
        if form.id in decoded or any(c["level"] != "none" or c["channels"]["wording"] >= PAPER_WORDING for c in printed):
            best[form.id] = ranked.index(printed[0]) if printed else len(ranked)
            papers.append({"form_id": form.id, "batch_id": form.batch_id, "storage_site_id": form.storage_site_id, "is_reserve": form.is_reserve, "code": form.id in decoded,
                           "questions": [c["instance_id"] for c in printed if c["level"] == "instance"], "families": [c["family_id"] for c in printed if c["level"] == "family"]})
    papers.sort(key=lambda p: (-len(p["questions"]), -len(p["families"]), not p["code"], best[p["form_id"]], p["form_id"]))
    sites: dict[str, dict] = {}
    for paper in papers:
        site = sites.setdefault(paper["storage_site_id"], {"storage_site_id": paper["storage_site_id"], "form_ids": [], "questions": 0, "families": 0, "code": False})
        site["form_ids"].append(paper["form_id"])
        site["questions"] += len(paper["questions"])
        site["families"] += len(paper["families"])
        site["code"] = site["code"] or paper["code"]
    leads, lead_reason, abstention = _lead(ranked, decoded, forms, len(matched["reading"]["text"]) >= MIN_READING)
    shown = [{"type": "instance", "id": c["instance_id"]} for c in ranked if c["level"] == "instance"]
    shown += [{"type": "family", "id": family} for family in dict.fromkeys(c["family_id"] for c in ranked if c["level"] == "family")]
    shown += [{"type": "paper", "id": form_id} for form_id in decoded]
    contradictions = ([abstention] if abstention == CODE_CONFLICT else []) \
        + [f"{_capital(describe({'type': 'instance', 'id': c['instance_id']}, compilation))}: {text}" for c in listed for text in c["contradictions"]]
    if decoded and abstention != CODE_CONFLICT:
        other_families = sorted({c["family_id"] for c in ranked if c["level"] == "family" and not set(c["form_ids"]) & set(decoded)})
        if other_families:
            contradictions.append("Family-level wording also matches content outside the decoded paper; the evidence may contain multiple papers.")
    families: dict[str, dict] = {}
    for candidate in listed:
        families.setdefault(candidate["family_id"], candidate)
    return {"lead": leads[0] if leads else None, "lead_reason": lead_reason, "other_leads": leads[1:], "shown": shown, "abstention_reason": abstention,
            "contradictions": contradictions, "score_note": SCORE_NOTE, "instances": listed[:10], "families": list(families.values())[:5], "papers": papers,
            "storage_sites": sorted(sites.values(), key=lambda s: (-s["questions"], -s["families"], not s["code"]))}
