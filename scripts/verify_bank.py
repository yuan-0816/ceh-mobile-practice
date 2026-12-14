"""Independent verification of the appended question bank.

Re-reads the source PDF with a separate code path, compares every record
against the generated JSON, and checks cross-file consistency.
"""

import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "questions" / "NEW-312-50V13-1112Q.pdf"
NEW_JSON = ROOT / "data" / "source-questions" / "NEW-312-50V13-1112Q.json"
OLD_JSON = ROOT / "data" / "source-questions" / "NEW-CEH-312-50v13-Q740.json"
MANIFEST = ROOT / "data" / "source-questions" / "manifest.json"
APP = ROOT / "app.js"
SW = ROOT / "sw.js"

errors: list[str] = []


def check(condition, message):
    if not condition:
        errors.append(message)


doc = pymupdf.open(PDF)
raw = "\n".join(page.get_text("text") for page in doc)
doc.close()

# Apply the documented character normalization before line cleanup.
for src, dst in [
    ("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'),
    ("\u2013", "-"), ("\u2014", "-"), ("\u2026", "..."), ("\u00a0", " "),
    ("\ufb00", "ff"), ("\ufb01", "fi"), ("\ufb02", "fl"),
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
pdf = {}
for i in range(1, len(parts), 2):
    qid = int(parts[i])
    block = parts[i + 1]
    ans = re.findall(r"Correct\s*Answer\s*:\s*([A-F])", block)
    if len(ans) != 1:
        errors.append(f"PDF Q{qid}: expected 1 answer line, found {ans}")
        continue
    block = re.sub(r"Correct\s*Answer\s*:\s*[A-F]", "", block)
    labels = list(re.finditer(r"(?m)^\s*([A-F])[.)]\s+", block))
    opts = {}
    for j, m in enumerate(labels):
        end = labels[j + 1].start() if j + 1 < len(labels) else len(block)
        opts[m.group(1)] = " ".join(block[m.end():end].split())
    stem = " ".join(block[: labels[0].start()].split())
    if qid == 779:
        opts["A"] = opts["A"].replace("professional networking sues", "professional networking sites")
        opts["B"] = opts["B"].replace(
            "satellite-imagery tools tor open-source data",
            "satellite-imagery tools for open-source data",
        )
        opts["C"] = opts["C"].replace("WHOIS registrar on data", "WHOIS registrar data")
    if qid == 1105:
        opts["C"] = opts["C"].replace("no spoofing Involved", "no spoofing involved")
        opts["D"] = opts["D"].replace(
            "a botnet. flood external targets", "a botnet, flood external targets"
        )
    pdf[qid] = {"stem": stem, "opts": opts, "ans": ans[0]}

records = json.loads(NEW_JSON.read_text(encoding="utf-8"))
check(len(records) == 371, f"expected 371 records, got {len(records)}")

for index, rec in enumerate(records):
    expected_bank_id = 741 + index
    expected_pdf_id = 742 + index
    check(rec["id"] == expected_bank_id, f"record {index}: id {rec['id']} != {expected_bank_id}")
    check(
        rec["sourceQuestionId"] == expected_pdf_id,
        f"record {index}: sourceQuestionId {rec['sourceQuestionId']} != {expected_pdf_id}",
    )
    source = pdf.get(expected_pdf_id)
    if source is None:
        errors.append(f"record {index}: PDF Q{expected_pdf_id} missing")
        continue
    check(rec["question"] == source["stem"], f"Q{expected_pdf_id}: stem mismatch")
    check(
        list(rec["options"]) == [source["opts"][L] for L in "ABCD"[: len(source["opts"])]],
        f"Q{expected_pdf_id}: options mismatch",
    )
    check(rec["answerLetter"] == source["ans"], f"Q{expected_pdf_id}: answer line mismatch")
    check(
        rec["answerText"] == source["opts"][source["ans"]],
        f"Q{expected_pdf_id}: answerText does not match source option",
    )
    check(
        rec["correctIndex"] == "ABCD".index(source["ans"]),
        f"Q{expected_pdf_id}: correctIndex mismatch",
    )
    check(rec["source"] == PDF.name, f"Q{expected_pdf_id}: wrong source")
    check(rec["answerStatus"] == "source-verified", f"Q{expected_pdf_id}: wrong status")
    check(not rec["questionZh"] and rec["optionsZh"] == [], f"Q{expected_pdf_id}: unexpected zh fields")

# Cross-file id continuity and uniqueness.
old = json.loads(OLD_JSON.read_text(encoding="utf-8"))
merged = old + records
all_ids = [r["id"] for r in merged]
check(all_ids == list(range(1, 1112)), "combined ids are not 1-1111 in order")
check(len(set(all_ids)) == 1111, "combined ids are not unique")

seen_text = {}
for rec in merged:
    option_count = len(rec["options"])
    check(0 <= rec["correctIndex"] < option_count, f"Q{rec['id']}: bad correctIndex")
    check(
        rec["answerText"] == rec["options"][rec["correctIndex"]],
        f"Q{rec['id']}: answerText mismatch",
    )
    key = re.sub(r"[^a-z0-9]+", "", rec["question"].casefold())
    check(key not in seen_text, f"Q{rec['id']}: duplicates Q{seen_text.get(key)}")
    seen_text[key] = rec["id"]

# Manifest consistency.
manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
check(manifest["total"] == 1111, f"manifest total {manifest['total']} != 1111")
check(
    manifest["answerStatusCounts"].get("source-verified") == 1111,
    "manifest source-verified count is wrong",
)
src_map = {s["source"]: s for s in manifest["sources"]}
check(PDF.name in src_map, "manifest missing new source")
new_manifest = src_map.get(PDF.name, {})
check(new_manifest.get("questionCount") == 371, "manifest new questionCount wrong")
check(new_manifest.get("printedAnswerLines") == 371, "manifest printed answer lines wrong")

# Front-end wiring.
app = APP.read_text(encoding="utf-8")
check(NEW_JSON.name in app, "app.js does not load the new bank")
sw = SW.read_text(encoding="utf-8")
check("ceh-v35" in sw, "sw.js cache key was not bumped")
check(NEW_JSON.name in sw, "sw.js does not cache the new bank")

print(f"PDF questions parsed: {len(pdf)}")
print(f"Records checked: {len(records)}")
print(f"Errors: {len(errors)}")
for error in errors[:40]:
    print(" -", error)

sys.exit(1 if errors else 0)
