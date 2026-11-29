#!/usr/bin/env python3
"""Post-write academic polishing diff and lightweight audits (stdlib only).

The model writes polished.md and result.json BEFORE this tool is needed. This
script never generates or applies language edits and never blocks delivery on
findings. It creates a sentence-pair ledger draft, then checks model-supplied
reasons, protected tokens, headings, terminology, abbreviations and optional
bilingual structure. Findings require review; they are not a quality score.
"""

import argparse
from collections import Counter
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import sys

VERSION = "2.0"
EDIT_TYPES = {
    "grammar", "syntax", "collocation", "punctuation", "word_choice",
    "terminology", "register",
}
GENERIC_REASONS = {
    "improve", "improved", "improvement", "better", "polish", "polished",
    "more academic", "grammar", "language improvement", "优化", "润色",
    "语言优化", "更学术", "语法修改", "表达更好",
}
MASK_PATTERNS = [
    r"```.*?```", r"~~~.*?~~~", r"`[^`\n]*`", r"\$\$.*?\$\$",
    r"(?<!\\)\$[^$\n]+\$", r"\\\[.*?\\\]", r"\\\(.*?\\\)",
]

# Exact factual tokens. Longer/earlier alternatives win overlapping matches.
FACT_RE = re.compile(
    r"(?P<formula>`[^`\n]*`|\$[^$\n]+\$|\\\([^)]*?\\\)|\\\[[^]]*?\\\])"
    r"|(?P<url>https?://[^\s<>]+|(?:doi:\s*)?10\.\d{4,9}/[^\s<>]+)"
    r"|(?P<citation>\\(?:cite\w*|ref|eqref|autoref)\s*(?:\[[^]]*\])?\s*\{[^}]*\}"
    r"|\[(?:\d+[\s,;:\-–]*|\d+\s*)+\])"
    r"|(?P<crossref>\b(?:Fig(?:ure)?s?|Tables?|Eq(?:uation)?s?|Sections?|Appendix)\.?\s*"
    r"(?:\(?\d+[A-Za-z]?\)?(?:\s*[-–,]\s*\(?\d+[A-Za-z]?\)?)*)|(?:图|表|式|章节?|附录)\s*\d+[A-Za-z]?)"
    r"|(?P<statistic>\b(?:p|P|t|F|r|R|CI)\s*(?:<=|>=|=|<|>)\s*[-+]?\d+(?:\.\d+)?)"
    r"|(?P<number>(?<![\w.])[-+±]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
    r"(?:[eE][-+]?\d+)?(?:\s*(?:%|‰|°[CFK]|"
    r"(?:μ|u|n|p|m|c|k|M|G)?(?:g|m|L|s|A|V|W|Hz|Pa|mol)|"
    r"bar|atm|ppm|ppb|min|h|K|days?|weeks?|months?|years?))?(?![\w.]))",
    re.I,
)

# Semantic values are normalized only for inflection within the same rhetorical
# function. Numbers, units, citations and formulas remain exact above.
SEMANTIC_RULES = [
    ("hedge", "may", r"\bmay\b"),
    ("hedge", "might", r"\bmight\b"),
    ("hedge", "could", r"\bcould\b"),
    ("hedge", "can", r"\bcan\b"),
    ("hedge", "should", r"\bshould\b"),
    ("certainty", "will", r"\bwill\b"),
    ("certainty", "must", r"\bmust\b"),
    ("hedge", "suggest", r"\bsuggest(?:s|ed|ing)?\b"),
    ("hedge", "indicate", r"\bindicat(?:e|es|ed|ing)\b"),
    ("hedge", "imply", r"\bimpl(?:y|ies|ied|ying)\b"),
    ("hedge", "appear", r"\bappear(?:s|ed|ing)?\b"),
    ("hedge", "seem", r"\bseem(?:s|ed|ing)?\b"),
    ("hedge", "tend", r"\btend(?:s|ed|ing)?\b"),
    ("hedge", "likely", r"\b(?:likely|unlikely|probably|possibly)\b"),
    ("hedge", "approximate", r"\b(?:approximately|about|roughly|nearly|around)\b"),
    ("hedge", "可能", r"可能|或许|也许|大概"),
    ("hedge", "approximate", r"大约|约莫|近(?=\d)|左右"),
    ("hedge", "suggest", r"提示|表明|似乎|倾向于"),
    ("negation", "not", r"\b(?:not|no|never|neither|nor|none|without|hardly|seldom|rarely)\b"),
    ("negation", "不", r"不|无|没有|未能?|并非|绝不|很少"),
    ("quantifier", "all", r"\ball\b"),
    ("quantifier", "some", r"\b(?:some|several|few|many)\b"),
    ("quantifier", "any", r"\bany\b"),
    ("quantifier", "each", r"\b(?:each|every)\b"),
    ("quantifier", "most", r"\b(?:most|majority|minority)\b"),
    ("quantifier", "only", r"\b(?:only|solely)\b"),
    ("quantifier", "at_least", r"\bat\s+least\b"),
    ("quantifier", "at_most", r"\b(?:at\s+most|up\s+to)\b"),
    ("quantifier", "all", r"所有|全部"),
    ("quantifier", "some", r"一些|部分|若干"),
    ("quantifier", "most", r"大多数|少数"),
    ("quantifier", "only", r"仅仅?|只有"),
    ("quantifier", "at_least", r"至少"),
    ("quantifier", "at_most", r"至多|最多"),
    ("comparison", "more", r"\bmore\b|更多|高于|超过"),
    ("comparison", "less", r"\bless\b|更少|低于"),
    ("comparison", "than", r"\bthan\b|相比|较之"),
    ("correlation", "associated", r"\bassociat(?:e|es|ed|ing)\s+with\b|相关|关联"),
    ("correlation", "correlated", r"\bcorrelat(?:e|es|ed|ing)\s+with\b"),
    ("causality", "cause", r"\bcaus(?:e|es|ed|ing)\b|导致|引起"),
    ("causality", "lead_to", r"\blead(?:s|ing)?\s+to\b|\bled\s+to\b"),
    ("causality", "result_in", r"\bresult(?:s|ed|ing)?\s+in\b"),
    ("certainty", "prove", r"\b(?:prove|proves|proved|proven|demonstrate|demonstrates|demonstrated)\b|证明|证实"),
    ("certainty", "significant", r"\b(?:significant|non-significant|nonsignificant)\b|显著"),
]


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def mask_protected(text):
    chars = list(text)
    for pattern in MASK_PATTERNS:
        for match in re.finditer(pattern, text, flags=re.S):
            for index in range(match.start(), match.end()):
                if chars[index] != "\n":
                    chars[index] = " "
    return "".join(chars)


def line_at(text, position):
    return text.count("\n", 0, position) + 1


def blocks(text):
    """Return non-whitespace blocks with stable IDs and character offsets."""
    result = []
    for match in re.finditer(r"\S(?:.*?\S)?(?=\n[\t ]*(?:\n|\Z)|\Z)", text, flags=re.S):
        result.append({
            "id": "b%04d" % (len(result) + 1), "text": match.group(0),
            "start": match.start(), "end": match.end(),
        })
    return result


def sentences(block):
    """Conservative sentence spans; uncertain blocks remain one audit unit."""
    text = block["text"]
    if text.startswith(("```", "~~~", "$$", "\\[")):
        spans = [(0, len(text))]
    else:
        spans = []
        start = 0
        index = 0
        abbrevs = {"Fig", "Dr", "Prof", "Mr", "Ms", "Mrs", "St", "Eq", "No", "et al", "i.e", "e.g"}
        while index < len(text):
            char = text[index]
            terminal = char in ".!?。！？"
            if char == "." and index + 1 < len(text) and text[index + 1].isdigit():
                index += 1
                continue
            if char == ".":
                prefix = text[:index].split()[-1] if text[:index].split() else ""
                if prefix in abbrevs or re.search(r"(?:^|\s)[A-Za-z]$", text[:index]):
                    index += 1
                    continue
            if terminal:
                end = index + 1
                while end < len(text) and text[end] in "\"'”’)]}】》":
                    end += 1
                following = text[end:]
                whitespace = re.match(r"\s+", following)
                next_pos = end + (len(whitespace.group(0)) if whitespace else 0)
                next_char = text[next_pos:next_pos + 1]
                should_split = next_pos >= len(text) or bool(whitespace) or char in "。！？"
                if char == "." and next_char and next_char.islower():
                    should_split = False
                if should_split:
                    spans.append((start, end))
                    start = next_pos
                    index = next_pos
                    continue
            index += 1
        if start < len(text):
            spans.append((start, len(text)))
    output = []
    for number, (start, end) in enumerate(spans, 1):
        value = text[start:end].strip()
        if not value:
            continue
        left = start + len(text[start:end]) - len(text[start:end].lstrip())
        right = left + len(value)
        output.append({
            "id": block["id"] + ".s%04d" % number, "text": value,
            "start": block["start"] + left, "end": block["start"] + right,
        })
    return output


def align_modified(left, right):
    """Similarity alignment inside a non-exact diff region; gaps are allowed."""
    rows, cols = len(left), len(right)
    similarity = {
        (i, j): SequenceMatcher(None, left[i]["text"], right[j]["text"], autojunk=False).ratio()
        for i in range(rows) for j in range(cols)
    }
    scores = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            scores[i][j] = max(
                scores[i - 1][j], scores[i][j - 1],
                scores[i - 1][j - 1] + similarity[i - 1, j - 1] - 0.30,
            )
    pairs = []
    i, j = rows, cols
    while i or j:
        value = scores[i][j]
        if i and j and abs(value - (scores[i - 1][j - 1] + similarity[i - 1, j - 1] - 0.30)) < 1e-9 and similarity[i - 1, j - 1] >= 0.30:
            pairs.append((left[i - 1], right[j - 1]))
            i, j = i - 1, j - 1
        elif i and (not j or scores[i - 1][j] >= scores[i][j - 1]):
            pairs.append((left[i - 1], None))
            i -= 1
        else:
            pairs.append((None, right[j - 1]))
            j -= 1
    pairs.reverse()
    return pairs


def pair_items(left, right):
    """One-to-one deterministic pairing; every source/output item is retained."""
    if len(left) == len(right):
        return list(zip(left, right))
    pairs = []
    matcher = SequenceMatcher(a=[x["text"] for x in left], b=[x["text"] for x in right], autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            pairs.extend(zip(left[a0:a1], right[b0:b1]))
        elif tag == "replace":
            pairs.extend(align_modified(left[a0:a1], right[b0:b1]))
        elif tag == "delete":
            pairs.extend((item, None) for item in left[a0:a1])
        elif tag == "insert":
            pairs.extend((None, item) for item in right[b0:b1])
    return pairs


def factual_tokens(text):
    return [(match.lastgroup, match.group(0)) for match in FACT_RE.finditer(text)]


def semantic_tokens(text):
    found = []
    for kind, value, pattern in SEMANTIC_RULES:
        for match in re.finditer(pattern, text, flags=re.I):
            found.append((match.start(), kind, value, match.group(0)))
    found.sort(key=lambda item: (item[0], item[1], item[2]))
    return [(kind, value) for _, kind, value, _ in found]


def protection_diff(original, revised):
    missing, added = [], []
    for label, extractor in (("factual", factual_tokens), ("rhetorical", semantic_tokens)):
        before, after = Counter(extractor(original)), Counter(extractor(revised))
        for token, count in (before - after).items():
            missing.append({"class": label, "kind": token[0], "text": token[1], "count": count})
        for token, count in (after - before).items():
            added.append({"class": label, "kind": token[0], "text": token[1], "count": count})
    return {"missing": missing, "added": added}


def location(source_item, polished_item):
    return {
        "source": None if source_item is None else {
            "sentence_id": source_item["id"], "start": source_item["start"], "end": source_item["end"],
        },
        "polished": None if polished_item is None else {
            "sentence_id": polished_item["id"], "start": polished_item["start"], "end": polished_item["end"],
        },
    }


def make_draft(source, polished, case_id):
    entries = []
    for source_block, polished_block in pair_items(blocks(source), blocks(polished)):
        left = sentences(source_block) if source_block else []
        right = sentences(polished_block) if polished_block else []
        for source_sentence, polished_sentence in pair_items(left, right):
            original = source_sentence["text"] if source_sentence else ""
            revised = polished_sentence["text"] if polished_sentence else ""
            unchanged = original == revised and bool(original)
            protection = protection_diff(original, revised) if not unchanged else {"missing": [], "added": []}
            entries.append({
                "edit_id": "e%04d" % (len(entries) + 1),
                "location": location(source_sentence, polished_sentence),
                "original": original, "revised": revised,
                "type": "unchanged" if unchanged else [],
                "reason": "Retained verbatim; no language edit required." if unchanged else "",
                "status": "unchanged" if unchanged else "reason_needed",
                "protection": protection,
            })
    changed = [entry for entry in entries if entry["original"] != entry["revised"]]
    return {
        "format_version": VERSION, "case_id": case_id,
        "synthetic": case_id.lower().startswith("synthetic"),
        "source_sha256": sha256(source), "polished_sha256": sha256(polished),
        "alignment": "Deterministic block/sentence pairing; original/revised/location are generated evidence, not model-authored claims.",
        "entries": entries,
        "summary": {
            "sentence_pairs": len(entries), "changed": len(changed),
            "unchanged": len(entries) - len(changed),
            "source_only": sum(bool(e["original"]) and not e["revised"] for e in entries),
            "polished_only": sum(bool(e["revised"]) and not e["original"] for e in entries),
        },
        "instructions_for_model": "For every changed pair, replace type with one or more allowed labels and supply a specific linguistic reason. Do not silently alter generated original/revised/location evidence.",
    }


def signature(entry):
    loc = entry.get("location") if isinstance(entry, dict) else {}
    return json.dumps([loc, entry.get("original"), entry.get("revised")], ensure_ascii=False, sort_keys=True)


def audit_ledger(ledger, draft):
    issues = []
    if not isinstance(ledger, dict) or not isinstance(ledger.get("entries"), list):
        return [{"type": "invalid_ledger"}], []
    if ledger.get("source_sha256") != draft["source_sha256"]:
        issues.append({"type": "stale_source_hash"})
    if ledger.get("polished_sha256") != draft["polished_sha256"]:
        issues.append({"type": "stale_polished_hash"})
    expected = Counter(signature(entry) for entry in draft["entries"])
    actual = Counter(signature(entry) for entry in ledger["entries"] if isinstance(entry, dict))
    if expected != actual:
        issues.append({
            "type": "ledger_alignment_mismatch",
            "missing_pairs": sum((expected - actual).values()),
            "unexpected_pairs": sum((actual - expected).values()),
            "action": "Refresh from edits.draft.json after confirming the current polished text; do not invent pairs.",
        })
    ids = []
    for index, entry in enumerate(ledger["entries"]):
        if not isinstance(entry, dict):
            issues.append({"type": "invalid_ledger_entry", "index": index})
            continue
        ids.append(entry.get("edit_id"))
        original, revised = entry.get("original"), entry.get("revised")
        if not isinstance(original, str) or not isinstance(revised, str):
            issues.append({"type": "original_revised_required", "index": index})
            continue
        unchanged = original == revised and bool(original)
        kind, reason = entry.get("type"), entry.get("reason")
        if unchanged:
            if kind != "unchanged":
                issues.append({"type": "unchanged_type_required", "edit_id": entry.get("edit_id")})
            continue
        kinds = kind if isinstance(kind, list) else [kind]
        if not kinds or any(not isinstance(item, str) or item not in EDIT_TYPES for item in kinds):
            issues.append({"type": "valid_edit_type_required", "edit_id": entry.get("edit_id"), "allowed": sorted(EDIT_TYPES)})
        normalized_reason = reason.strip().lower() if isinstance(reason, str) else ""
        if not normalized_reason or len(normalized_reason) < 8 or normalized_reason in GENERIC_REASONS:
            issues.append({"type": "specific_reason_required", "edit_id": entry.get("edit_id")})
        if not original and revised:
            issues.append({"type": "content_added_review", "edit_id": entry.get("edit_id")})
        if original and not revised:
            issues.append({"type": "content_deleted_review", "edit_id": entry.get("edit_id")})
    duplicates = [item for item, count in Counter(ids).items() if item is None or count > 1]
    if duplicates:
        issues.append({"type": "edit_id_missing_or_duplicate", "values": duplicates})
    protection = []
    for entry in draft["entries"]:
        flags = entry["protection"]["missing"] + entry["protection"]["added"]
        if entry["original"] != entry["revised"] and flags:
            protection.append({
                "edit_id": entry["edit_id"], "location": entry["location"],
                "missing": entry["protection"]["missing"], "added": entry["protection"]["added"],
            })
    return issues, protection


def headings(text):
    found = []
    for line_number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            found.append({"line": line_number, "text": match.group(1)})
            continue
        match = re.search(r"\\(?:chapter|section|subsection|subsubsection)\*?\{([^{}]+)\}", line)
        if match:
            found.append({"line": line_number, "text": match.group(1)})
    return found


def audit_structure(source, polished, draft, required_sections):
    source_heads, polished_heads = headings(source), headings(polished)
    before = Counter(item["text"] for item in source_heads)
    after = Counter(item["text"] for item in polished_heads)
    issues = []
    if not polished.strip():
        issues.append({"type": "polished_empty"})
    for title, count in (before - after).items():
        issues.append({"type": "source_heading_not_exactly_preserved", "heading": title, "count": count})
    for section in required_sections:
        if not any(section.casefold() in item["text"].casefold() for item in polished_heads):
            issues.append({"type": "required_section_heading_not_found", "section": section})
    for entry in draft["entries"]:
        if entry["original"] and not entry["revised"]:
            issues.append({"type": "source_sentence_missing_from_polished", "location": entry["location"]})
    return {
        "source_heading_count": len(source_heads), "polished_heading_count": len(polished_heads),
        "source_sentence_count": sum(bool(e["original"]) for e in draft["entries"]),
        "polished_sentence_count": sum(bool(e["revised"]) for e in draft["entries"]),
        "changed_pair_count": draft["summary"]["changed"], "issues": issues,
    }


def audit_glossary(text, glossary, supplied, required, load_error):
    issues = []
    if load_error:
        return [{"type": "glossary_load_error", "error": load_error}]
    if required and not supplied:
        return [{"type": "glossary_required_but_missing"}]
    if not supplied:
        return []
    entries = glossary.get("entries") if isinstance(glossary, dict) else None
    if not isinstance(entries, list):
        return [{"type": "glossary_entries_must_be_list"}]
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            issues.append({"type": "invalid_glossary_entry", "index": index})
            continue
        canonical = entry.get("canonical")
        aliases = entry.get("aliases", [])
        if not isinstance(canonical, str) or not canonical.strip():
            issues.append({"type": "missing_canonical", "index": index})
            continue
        if not isinstance(aliases, list):
            issues.append({"type": "aliases_must_be_list", "term_id": entry.get("term_id")})
            continue
        if canonical in aliases:
            issues.append({"type": "canonical_alias_conflict", "term_id": entry.get("term_id"), "term": canonical})
        for other in entries[index + 1:]:
            if isinstance(other, dict) and entry.get("abbreviation") and entry.get("abbreviation") == other.get("abbreviation") and canonical != other.get("canonical"):
                issues.append({"type": "abbreviation_conflict", "abbreviation": entry.get("abbreviation")})
            if isinstance(other, dict) and canonical in other.get("aliases", []):
                issues.append({"type": "cross_entry_alias_conflict", "term": canonical})
        for alias in aliases:
            if not isinstance(alias, str) or not alias:
                issues.append({"type": "invalid_alias", "term_id": entry.get("term_id")})
                continue
            pattern = r"(?<![\w-])" + re.escape(alias) + r"(?![\w-])"
            for match in re.finditer(pattern, text):
                issues.append({"type": "nonpreferred_alias_remaining", "term_id": entry.get("term_id"), "alias": alias, "line": line_at(text, match.start())})
        if aliases and not re.search(re.escape(canonical), text):
            issues.append({"type": "canonical_not_found", "term_id": entry.get("term_id"), "canonical": canonical})
    return issues


def audit_abbreviations(text):
    definitions = {}
    definition_re = re.compile(r"[（(]([A-Z][A-Z0-9-]{1,15})[）)]")
    occurrence_counts = Counter()
    first_occurrence = {}
    for match in re.finditer(r"(?<![A-Za-z0-9-])([A-Z][A-Z0-9-]{1,15})(?![A-Za-z0-9-])", text):
        abbr = match.group(1)
        occurrence_counts[abbr] += 1
        first_occurrence.setdefault(abbr, match.start())
    for match in definition_re.finditer(text):
        abbr = match.group(1)
        definitions.setdefault(abbr, []).append({"position": match.start(1), "line": line_at(text, match.start(1)), "prefix": text[max(0, match.start() - 120):match.start()].strip()})
    issues = []
    ignored_undefined = {"AM", "PM", "AD", "BC", "CM", "MM", "KM", "KG", "ML", "MS"}
    for abbr, entries in sorted(definitions.items()):
        if first_occurrence.get(abbr, entries[0]["position"]) < entries[0]["position"]:
            issues.append({"type": "used_before_definition", "abbreviation": abbr, "line": line_at(text, first_occurrence[abbr])})
        if len(entries) > 1:
            issues.append({"type": "duplicate_definition", "abbreviation": abbr, "lines": [item["line"] for item in entries]})
        prefix = entries[0]["prefix"]
        if not prefix or prefix.endswith((".", "。", ";", "；", ":", "：")):
            issues.append({"type": "definition_context_needs_review", "abbreviation": abbr, "line": entries[0]["line"]})
    for abbr, count in sorted(occurrence_counts.items()):
        if abbr not in definitions and abbr not in ignored_undefined and count > 1:
            issues.append({"type": "abbreviation_definition_not_detected", "abbreviation": abbr, "occurrences": count})
    return {"definition_count": sum(len(value) for value in definitions.values()), "issues": issues}


def optional_json(path, supplied):
    if not supplied:
        return None, None
    try:
        return load_json(path), None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def audit_bilingual(path, supplied, required, draft, load_error):
    result = {"required": required, "provided": supplied, "issues": [], "scope": "structure and exact source/polished coverage only; translation meaning needs source-based model/human review"}
    issues = result["issues"]
    if load_error:
        issues.append({"type": "bilingual_load_error", "error": load_error})
        return result
    if required and not supplied:
        issues.append({"type": "bilingual_required_but_missing"})
        return result
    if not supplied:
        return result
    data, _ = optional_json(path, True)
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        issues.append({"type": "bilingual_entries_missing"})
        return result
    required_fields = ["location", "source", "polished", "translation", "back_translation", "terminology_matches", "notes"]
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            issues.append({"type": "invalid_bilingual_entry", "index": index})
            continue
        for field in required_fields:
            if field not in entry:
                issues.append({"type": "bilingual_field_missing", "index": index, "field": field})
        for field in ["source", "polished", "translation", "back_translation"]:
            if field in entry and (not isinstance(entry[field], str) or not entry[field].strip()):
                issues.append({"type": "bilingual_field_empty", "index": index, "field": field})
        if "terminology_matches" in entry and not isinstance(entry["terminology_matches"], list):
            issues.append({"type": "terminology_matches_must_be_list", "index": index})
    source_expected = Counter(e["original"] for e in draft["entries"] if e["original"])
    polished_expected = Counter(e["revised"] for e in draft["entries"] if e["revised"])
    source_actual = Counter(e.get("source") for e in entries if isinstance(e, dict) and e.get("source"))
    polished_actual = Counter(e.get("polished") for e in entries if isinstance(e, dict) and e.get("polished"))
    if source_expected != source_actual:
        issues.append({"type": "bilingual_source_coverage_mismatch", "missing": sum((source_expected - source_actual).values()), "unexpected": sum((source_actual - source_expected).values())})
    if polished_expected != polished_actual:
        issues.append({"type": "bilingual_polished_coverage_mismatch", "missing": sum((polished_expected - polished_actual).values()), "unexpected": sum((polished_actual - polished_expected).values())})
    result["entry_count"] = len(entries)
    return result


def run(args):
    source = Path(args.source).read_text(encoding="utf-8-sig")
    polished = Path(args.polished).read_text(encoding="utf-8-sig")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result_path = out_dir / "result.json"
    case_id = args.case_id
    if not case_id and result_path.is_file():
        try:
            case_id = str(load_json(result_path).get("case_id", ""))
        except (OSError, ValueError):
            case_id = ""
    draft = make_draft(source, polished, case_id or "")
    write_json(out_dir / "edits.draft.json", draft)
    ledger_path = out_dir / "edits.json"
    if not ledger_path.exists():
        write_json(ledger_path, draft)
    ledger, ledger_error = optional_json(ledger_path, True)
    if ledger_error:
        ledger_issues, protection = [{"type": "ledger_load_error", "error": ledger_error}], []
    else:
        ledger_issues, protection = audit_ledger(ledger, draft)
        for pair in protection:
            ledger_issues.append({
                "type": "protected_tokens_changed", "edit_id": pair["edit_id"],
                "missing": pair["missing"], "added": pair["added"],
                "action": "Compare with the source; revert unintended changes or document an explicitly authorized equivalent format change.",
            })

    glossary_path = Path(args.glossary) if args.glossary else out_dir / "glossary.json"
    glossary_supplied = glossary_path.is_file()
    glossary, glossary_error = optional_json(glossary_path, glossary_supplied)
    bilingual_path = Path(args.bilingual) if args.bilingual else out_dir / "bilingual.json"
    bilingual_supplied = bilingual_path.is_file()
    bilingual, bilingual_error = optional_json(bilingual_path, bilingual_supplied)

    masked = mask_protected(polished)
    checks = {
        "structure": audit_structure(source, polished, draft, args.required_section),
        "ledger": {"issues": ledger_issues, "protected_pair_count": len(protection), "protected_pairs": protection},
        "terminology": {"issues": audit_glossary(masked, glossary, glossary_supplied or bool(args.glossary), args.glossary_required, glossary_error)},
        "abbreviations": audit_abbreviations(masked),
        "bilingual": audit_bilingual(bilingual_path, bilingual_supplied or bool(args.bilingual), args.bilingual_required, draft, bilingual_error),
    }
    issues = []
    for name, check in checks.items():
        for issue in check["issues"]:
            issues.append(dict(issue, check=name))
    report = {
        "format_version": VERSION, "case_id": case_id or "",
        "synthetic": case_id.lower().startswith("synthetic"),
        "source_sha256": draft["source_sha256"], "polished_sha256": draft["polished_sha256"],
        "main_artifacts": {"polished_exists": Path(args.polished).is_file(), "result_exists": result_path.is_file()},
        "checks": checks, "issue_count": len(issues), "issues": issues,
        "status": "review_required" if issues else "mechanical_checks_completed",
        "manual_review_required": ["complete requested-section coverage", "grammar/syntax/collocation quality", "genre/register fit", "domain terminology suitability", "semantic fidelity and hedging", "translation and back-translation meaning when applicable"],
        "limitations": "Heuristic diff and audits only. A flag is a review prompt, not an automatic rejection; no flag is not proof of language quality, factual correctness, or complete semantic preservation.",
    }
    if not result_path.is_file():
        report["issues"].append({"type": "result_json_missing", "check": "main_artifacts"})
        report["issue_count"] += 1
        report["status"] = "review_required"
    write_json(out_dir / "audit_report.json", report)
    print(json.dumps({"status": report["status"], "issue_count": report["issue_count"], "changed_pairs": draft["summary"]["changed"], "edits_draft": str(out_dir / "edits.draft.json"), "report": str(out_dir / "audit_report.json")}, ensure_ascii=False))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--polished", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--case-id")
    parser.add_argument("--glossary")
    parser.add_argument("--glossary-required", action="store_true")
    parser.add_argument("--bilingual")
    parser.add_argument("--bilingual-required", action="store_true")
    parser.add_argument("--required-section", action="append", default=[])
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc), "note": "Existing polished.md and result.json were not modified."}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
