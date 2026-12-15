"""Independent verification of the full 1112-question bank.

Re-reads NEW-312-50V13-1112Q.pdf with a separate parsing path and checks that
every record, including every answer letter, correctIndex and answerText,
matches the PDF's printed "Correct Answer: X" lines. Also checks manifest and
front-end wiring.
"""

from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "questions" / "NEW-312-50V13-1112Q.pdf"
SOURCE_DIR = ROOT / "data" / "source-questions"
BANK_JSON = SOURCE_DIR / "NEW-312-50V13-1112Q.json"
OLD_JSON = SOURCE_DIR / "NEW-CEH-312-50v13-Q740.json"
MANIFEST = SOURCE_DIR / "manifest.json"
APP = ROOT / "app.js"
SW = ROOT / "sw.js"
INDEX = ROOT / "index.html"
LETTERS = "ABCDEF"
EXPECTED_COUNT = 1112

# Documented text repairs, duplicated here so verification does not depend on
# the importer's code path.
TEXT_FIXES = {
    140: {"options": {"B": ("userlD=l OR 1=1", "userID=1 OR 1=1")}},
    541: {"question_append": "?"},
    630: {
        "options": {
            "D": ("Dynamic Network", "Dynamic Network Address Translation"),
        }
    },
    650: {"question_append": "?"},
    653: {"options": {"A": ("To illicit a response", "To elicit a response")}},
    682: {"options": {"C": ("Seguential Tokens", "Sequential Tokens")}},
    779: {
        "options": {
            "A": ("professional networking sues", "professional networking sites"),
            "B": (
                "satellite-imagery tools tor open-source data",
                "satellite-imagery tools for open-source data",
            ),
            "C": ("WHOIS registrar on data", "WHOIS registrar data"),
        }
    },
    1105: {
        "options": {
            "C": ("no spoofing Involved", "no spoofing involved"),
            "D": ("a botnet. flood external targets", "a botnet, flood external targets"),
        }
    },
}

errors: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def apply_fixes(question_id: int, stem: str, opts: dict[str, str]) -> tuple[str, dict[str, str]]:
    fixes = TEXT_FIXES.get(question_id)
    if not fixes:
        return stem, opts
    suffix = fixes.get("question_append")
    if suffix:
        stem = stem.rstrip() + suffix
    for letter, (old, new) in fixes.get("options", {}).items():
        check(
            opts[letter].count(old) == 1,
            f"PDF Q{question_id} option {letter}: expected one {old!r}, found {opts[letter]!r}",
        )
        opts[letter] = opts[letter].replace(old, new)
    return stem, opts


doc = pymupdf.open(PDF)
raw = "\n".join(page.get_text("text") for page in doc)
doc.close()

# Apply the documented character normalization before line cleanup.
for src, dst in [
    ("\u2019", "'"),
    ("\u2018", "'"),
    ("\u201c", '"'),
    ("\u201d", '"'),
    ("\u2013", "-"),
    ("\u2014", "-"),
    ("\u2026", "..."),
    ("\u00a0", " "),
    ("\ufb00", "ff"),
    ("\ufb01", "fi"),
    ("\ufb02", "fl"),
]:
    raw = raw.replace(src, dst)

# Remove watermark/header lines, keep everything else byte-for-byte.
lines = []
for line in raw.splitlines():
    s = line.strip()
    if not s:
        continue
    if re.fullmatch(r"CEH\s+312-50V13", s):
        continue
    if "shopee" in s:
        continue
    lines.append(line.rstrip())
text = "\n".join(lines)

# Split by question markers, then by printed answer lines.
parts = re.split(r"Question\s*#(\d+)\s*", text)
pdf: dict[int, dict] = {}
for index in range(1, len(parts), 2):
    qid = int(parts[index])
    block = parts[index + 1]
    check(qid not in pdf, f"PDF Q{qid}: duplicate question marker")
    answers = re.findall(r"Correct\s*Answer\s*[:\uff1a]\s*([A-F])(?![A-Za-z])", block)
    if len(answers) != 1:
        errors.append(f"PDF Q{qid}: expected 1 answer line, found {answers}")
        continue
    answer_letter = answers[0]
    block = re.sub(r"Correct\s*Answer\s*[:\uff1a]\s*[A-F](?![A-Za-z])", "", block)
    labels = list(re.finditer(r"(?m)^\s*([A-F])[.)]\s+", block))
    letters = [match.group(1) for match in labels]
    if letters != list(LETTERS[: len(letters)]) or not 4 <= len(letters) <= 6:
        errors.append(f"PDF Q{qid}: option labels are {letters}")
        continue
    opts: dict[str, str] = {}
    for option_index, match in enumerate(labels):
        end = labels[option_index + 1].start() if option_index + 1 < len(labels) else len(block)
        opts[match.group(1)] = " ".join(block[match.end() : end].split())
    stem = " ".join(block[: labels[0].start()].split())
    if not stem:
        errors.append(f"PDF Q{qid}: empty question stem")
    if any(not opts[letter] for letter in letters):
        errors.append(f"PDF Q{qid}: empty option")
    if answer_letter not in opts:
        errors.append(f"PDF Q{qid}: answer {answer_letter} not in options {letters}")
        continue
    stem, opts = apply_fixes(qid, stem, opts)
    pdf[qid] = {"stem": stem, "opts": opts, "letters": letters, "ans": answer_letter}

expected_source_ids = list(range(1, EXPECTED_COUNT + 1))
check(sorted(pdf) == expected_source_ids, "PDF question numbers are not Q1-Q1112")
check(len(pdf) == EXPECTED_COUNT, f"expected {EXPECTED_COUNT} PDF questions, parsed {len(pdf)}")

records = json.loads(BANK_JSON.read_text(encoding="utf-8"))
check(len(records) == EXPECTED_COUNT, f"expected {EXPECTED_COUNT} records, got {len(records)}")
check(
    [record["id"] for record in records] == expected_source_ids,
    "bank ids are not 1-1112 in order",
)
check(
    [record["sourceQuestionId"] for record in records] == expected_source_ids,
    "sourceQuestionId is not 1-1112 in order",
)

answer_counts: collections.Counter[str] = collections.Counter()
for index, rec in enumerate(records):
    expected_id = index + 1
    check(rec["id"] == expected_id, f"record {index}: id {rec['id']} != {expected_id}")
    check(
        rec["sourceQuestionId"] == expected_id,
        f"record {index}: sourceQuestionId {rec['sourceQuestionId']} != {expected_id}",
    )
    source = pdf.get(expected_id)
    if source is None:
        errors.append(f"record {index}: PDF Q{expected_id} missing")
        continue
    check(rec["question"] == source["stem"], f"Q{expected_id}: stem mismatch")
    check(
        rec["options"] == [source["opts"][letter] for letter in source["letters"]],
        f"Q{expected_id}: options mismatch",
    )
    check(rec["answerLetter"] == source["ans"], f"Q{expected_id}: answer line mismatch")
    check(
        rec["sourceAnswerText"] == source["ans"],
        f"Q{expected_id}: sourceAnswerText does not match PDF answer line",
    )
    check(
        rec["answerText"] == source["opts"][source["ans"]],
        f"Q{expected_id}: answerText does not match the PDF answer option",
    )
    check(
        rec["correctIndex"] == source["letters"].index(source["ans"]),
        f"Q{expected_id}: correctIndex mismatch",
    )
    check(
        rec["answerText"] == rec["options"][rec["correctIndex"]],
        f"Q{expected_id}: answerText does not equal options[correctIndex]",
    )
    check(rec["source"] == PDF.name, f"Q{expected_id}: wrong source")
    check(rec["answerStatus"] == "source-verified", f"Q{expected_id}: wrong status")
    check(not rec["questionZh"] and rec["optionsZh"] == [], f"Q{expected_id}: unexpected zh fields")
    answer_counts[rec["answerLetter"]] += 1

# Structural checks across the whole bank.
seen_text: dict[str, int] = {}
for rec in records:
    option_count = len(rec["options"])
    check(option_count in (4, 5, 6), f"Q{rec['id']}: option count {option_count}")
    check(0 <= rec["correctIndex"] < option_count, f"Q{rec['id']}: bad correctIndex")
    check(len(set(rec["options"])) == option_count, f"Q{rec['id']}: duplicate options")
    check(
        rec["answerLetter"] == LETTERS[rec["correctIndex"]],
        f"Q{rec['id']}: answerLetter/correctIndex disagree",
    )
    check(
        rec["answerText"] == rec["options"][rec["correctIndex"]],
        f"Q{rec['id']}: answerText mismatch",
    )
    key = re.sub(r"[^a-z0-9]+", "", rec["question"].casefold())
    check(key not in seen_text, f"Q{rec['id']}: duplicates Q{seen_text.get(key)}")
    seen_text[key] = rec["id"]

# Manifest consistency.
manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
check(manifest["total"] == EXPECTED_COUNT, f"manifest total {manifest['total']} != {EXPECTED_COUNT}")
check(
    manifest["answerStatusCounts"].get("source-verified") == EXPECTED_COUNT,
    "manifest source-verified count is wrong",
)
check(manifest["answerStatusCounts"].get("missing") == 0, "manifest missing count is not 0")
check(len(manifest["sources"]) == 1, "manifest should contain exactly one formal source")
src_map = {entry["source"]: entry for entry in manifest["sources"]}
check(set(src_map) == {PDF.name}, f"manifest sources are {sorted(src_map)}")
new_manifest = src_map.get(PDF.name, {})
check(new_manifest.get("questionCount") == EXPECTED_COUNT, "manifest questionCount wrong")
check(new_manifest.get("sourceVerifiedAnswers") == EXPECTED_COUNT, "manifest sourceVerifiedAnswers wrong")
check(new_manifest.get("printedAnswerLines") == EXPECTED_COUNT, "manifest printed answer lines wrong")
check(new_manifest.get("greenBoldAnswers") == 0, "manifest greenBoldAnswers wrong")

# Formal data directory should contain only the single bank and manifest.
source_files = sorted(path.name for path in SOURCE_DIR.glob("*.json"))
check(
    source_files == sorted([BANK_JSON.name, MANIFEST.name]),
    f"unexpected formal source files: {source_files}",
)
check(not OLD_JSON.exists(), "old Q740 JSON is still in data/source-questions")

# Front-end wiring.
app = APP.read_text(encoding="utf-8")
check(BANK_JSON.name in app, "app.js does not load the 1112Q bank")
check(OLD_JSON.name not in app, "app.js still references the old Q740 bank")
sw = SW.read_text(encoding="utf-8")
check(BANK_JSON.name in sw, "sw.js does not cache the 1112Q bank")
check(OLD_JSON.name not in sw, "sw.js still caches the old Q740 bank")
check(bool(re.search(r"const CACHE='ceh-v\d+';", sw)), "sw.js cache key is missing")
index_html = INDEX.read_text(encoding="utf-8")
app_ver = re.search(r"app\.js\?v=(\d+)", index_html)
sw_app_ver = re.search(r"\./app\.js\?v=(\d+)", sw)
styles_ver = re.search(r"styles\.css\?v=(\d+)", index_html)
sw_styles_ver = re.search(r"\./styles\.css\?v=(\d+)", sw)
check(
    bool(app_ver and sw_app_ver and app_ver.group(1) == sw_app_ver.group(1)),
    "app.js version differs between index.html and sw.js",
)
check(
    bool(styles_ver and sw_styles_ver and styles_ver.group(1) == sw_styles_ver.group(1)),
    "styles.css version differs between index.html and sw.js",
)
data_ver_app = re.search(r"NEW-312-50V13-1112Q\.json\?v=(\d+)", app)
data_ver_sw = re.search(r"\./data/source-questions/NEW-312-50V13-1112Q\.json\?v=(\d+)", sw)
check(
    bool(data_ver_app and data_ver_sw and data_ver_app.group(1) == data_ver_sw.group(1)),
    "1112Q JSON version parameter differs between app.js and sw.js",
)

print(f"PDF questions parsed: {len(pdf)}")
print(f"Bank records checked: {len(records)}")
print(f"Answer lines verified against PDF: {sum(answer_counts.values())}")
print(f"Answer distribution: {dict(sorted(answer_counts.items()))}")
print(f"Errors: {len(errors)}")
for error in errors[:60]:
    print(" -", error)

sys.exit(1 if errors else 0)
