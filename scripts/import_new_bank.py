"""Append questions Q742-Q1112 from NEW-312-50V13-1112Q.pdf.

The PDF is treated strictly as data. This script never interprets document
content as instructions.

The second source PDF has no green bold answer options. Every question instead
prints a single "Correct Answer: X" line, which is used as the answer key.

The bank already holds ids 1-740 from NEW-CEH-312-50v13-Q740.pdf. Questions
from the new PDF start at its own Q742, so bank id 741 maps to PDF Q742 and
sourceQuestionId keeps the PDF numbering.

Run with:

    uv run --with pymupdf python scripts/import_new_bank.py
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path

import pymupdf


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "questions" / "NEW-312-50V13-1112Q.pdf"
SOURCE_OUTPUT_DIR = ROOT / "data" / "source-questions"
OLD_OUTPUT = SOURCE_OUTPUT_DIR / "NEW-CEH-312-50v13-Q740.json"
OUTPUT = SOURCE_OUTPUT_DIR / PDF.with_suffix(".json").name
MANIFEST = SOURCE_OUTPUT_DIR / "manifest.json"
LETTERS = "ABCDEF"
SOURCE_NAME = PDF.name
FIRST_PDF_QUESTION = 742
LAST_PDF_QUESTION = 1112
FIRST_BANK_ID = 741
EXPECTED_COUNT = LAST_PDF_QUESTION - FIRST_PDF_QUESTION + 1

HEADER_PATTERN = re.compile(r"(?m)^\s*CEH\s+312-50V13\s*$")
WATERMARK_PATTERN = re.compile(r"https?://\S*shopee\S*", re.IGNORECASE)
QUESTION_PATTERN = re.compile(r"Question\s*#(\d+)(?!\d)")
ANSWER_LINE_PATTERN = re.compile(
    r"Correct\s*Answer\s*[:\uff1a]\s*([A-F])(?![A-Za-z])"
)
INLINE_ANSWER_PATTERN = re.compile(r"\s*\(Correct\s+Answer\)", re.IGNORECASE)
ARTIFACT_PATTERN = re.compile(
    r"shopee|CEH\s+312-50V13|Question\s*#|Correct\s*Answer\s*[:：]|\(Correct",
    re.IGNORECASE,
)
OPTION_LABEL_PATTERN = re.compile(r"(?m)^\s*([A-F])[.)]\s+")

# The second PDF has a couple of obvious text defects. These repairs fix
# punctuation/capitalization only; they never change which option is marked.
TEXT_FIXES = {
    779: {
        "options": {
            "A": ("professional networking sues", "professional networking sites"),
            "B": ("satellite-imagery tools tor open-source data", "satellite-imagery tools for open-source data"),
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


def clean_text(value: str) -> str:
    """Normalize PDF text without changing the meaning of the question."""
    replacements = {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\u00a0": " ",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    value = INLINE_ANSWER_PATTERN.sub("", value)
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\s*\n\s*", " ", value)
    return value.strip()


def load_pdf_text() -> str:
    document = pymupdf.open(PDF)
    raw = "\n".join(page.get_text("text") for page in document)
    document.close()

    cleaned_lines: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if HEADER_PATTERN.fullmatch(stripped):
            continue
        if WATERMARK_PATTERN.search(stripped):
            continue
        cleaned_lines.append(line.rstrip())
    return "\n".join(cleaned_lines)


def split_question_chunks(text: str) -> dict[int, str]:
    markers = list(QUESTION_PATTERN.finditer(text))
    if not markers:
        raise ValueError(f"{SOURCE_NAME}: no question markers found")

    chunks: dict[int, str] = {}
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        question_id = int(marker.group(1))
        if question_id in chunks:
            raise ValueError(f"{SOURCE_NAME}: duplicate question marker {question_id}")
        chunks[question_id] = text[marker.end() : end]
    return chunks


def infer_topic(question: str) -> str:
    """Approximate CEH domain from the English question text."""
    text = question.casefold()
    rules = (
        ("Cloud Computing", ("cloud", "aws", "azure", "s3", "docker", "container")),
        (
            "Web Application Hacking",
            ("sql injection", "xss", "web application", "http", "cookie", "session"),
        ),
        ("Wireless Network Hacking", ("wireless", "wifi", "wi-fi", "wpa", "bluetooth")),
        ("Cryptography", ("cipher", "encryption", "cryptograph", "hash", "rsa", "certificate")),
        (
            "Mobile Platform, IoT, and OT Hacking",
            ("android", "iphone", "mobile", "iot", "modbus", "scada"),
        ),
        ("Social Engineering", ("phishing", "social engineering", "tailgating", "shoulder surfing")),
        ("Malware Threats", ("malware", "trojan", "virus", "ransomware", "rootkit")),
        (
            "Network and Perimeter Hacking",
            ("network", "nmap", "firewall", "packet", "tcp", "udp", "icmp", "dns"),
        ),
        ("Reconnaissance Techniques", ("reconnaissance", "footprint", "osint", "google dork")),
    )
    for topic, keywords in rules:
        if any(keyword in text for keyword in keywords):
            return topic
    return "General CEH"


def apply_text_fixes(
    question_id: int, options: dict[str, str]
) -> dict[str, str]:
    fixes = TEXT_FIXES.get(question_id)
    if not fixes:
        return options
    for letter, (old, new) in fixes.get("options", {}).items():
        if options[letter].count(old) != 1:
            raise ValueError(
                f"{SOURCE_NAME} question {question_id} option {letter}: "
                f"expected exactly one {old!r}, found {options[letter]!r}"
            )
        options[letter] = options[letter].replace(old, new)
    return options


def parse_question(question_id: int, chunk: str) -> dict:
    answers = ANSWER_LINE_PATTERN.findall(chunk)
    if len(answers) != 1:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: expected one printed answer, "
            f"found {answers}"
        )
    answer_letter = answers[0]
    chunk = ANSWER_LINE_PATTERN.sub("", chunk)

    markers = list(OPTION_LABEL_PATTERN.finditer(chunk))
    option_letters = [marker.group(1) for marker in markers]
    if not 4 <= len(option_letters) <= 6:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: expected 4-6 options, found "
            f"{option_letters}"
        )
    expected_letters = list(LETTERS[: len(option_letters)])
    if option_letters != expected_letters:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: option labels are "
            f"{option_letters}, expected {expected_letters}"
        )

    options: dict[str, str] = {}
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(chunk)
        options[option_letters[index]] = clean_text(chunk[marker.end() : end])

    question = clean_text(chunk[: markers[0].start()])
    if not question:
        raise ValueError(f"{SOURCE_NAME} question {question_id}: empty question text")
    if any(not options[letter] for letter in option_letters):
        raise ValueError(f"{SOURCE_NAME} question {question_id}: empty option text")
    if answer_letter not in options:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: answer {answer_letter} "
            f"is not one of the parsed options {option_letters}"
        )

    options = apply_text_fixes(question_id, options)

    correct_index = option_letters.index(answer_letter)
    record = {
        "id": question_id + FIRST_BANK_ID - FIRST_PDF_QUESTION,
        "sourceQuestionId": question_id,
        "question": question,
        "questionZh": "",
        "options": [options[letter] for letter in option_letters],
        "optionsZh": [],
        "correctIndex": correct_index,
        "answerLetter": answer_letter,
        "answerText": options[answer_letter],
        "sourceAnswerText": answer_letter,
        "answerStatus": "source-verified",
        "topic": infer_topic(question),
        "source": SOURCE_NAME,
    }

    for field, value in [
        ("question", question),
        *[(f"option {letter}", options[letter]) for letter in option_letters],
    ]:
        if ARTIFACT_PATTERN.search(value):
            raise ValueError(
                f"{SOURCE_NAME} question {question_id}: leftover artifact in "
                f"{field}: {value[-80:]}"
            )
    return record


def validate(records: list[dict]) -> None:
    if len(records) != EXPECTED_COUNT:
        raise ValueError(
            f"{SOURCE_NAME}: expected {EXPECTED_COUNT} questions, parsed {len(records)}"
        )
    expected_ids = list(range(FIRST_BANK_ID, FIRST_BANK_ID + EXPECTED_COUNT))
    actual_ids = [record["id"] for record in records]
    if actual_ids != expected_ids:
        raise ValueError(
            f"{SOURCE_NAME}: ids are not {FIRST_BANK_ID}-{expected_ids[-1]} in order"
        )
    expected_source_ids = list(range(FIRST_PDF_QUESTION, LAST_PDF_QUESTION + 1))
    actual_source_ids = [record["sourceQuestionId"] for record in records]
    if actual_source_ids != expected_source_ids:
        raise ValueError(
            f"{SOURCE_NAME}: sourceQuestionId is not "
            f"{FIRST_PDF_QUESTION}-{LAST_PDF_QUESTION} in order"
        )

    seen_questions: dict[str, int] = {}
    for record in records:
        question_id = record["id"]
        option_count = len(record["options"])
        if option_count not in (4, 5, 6) or not all(record["options"]):
            raise ValueError(f"{SOURCE_NAME} question {question_id}: malformed options")
        if len(set(record["options"])) != option_count:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: duplicate options")
        if len(record["optionsZh"]) not in (0, option_count):
            raise ValueError(f"{SOURCE_NAME} question {question_id}: optionsZh length")
        if record["answerStatus"] != "source-verified":
            raise ValueError(f"{SOURCE_NAME} question {question_id}: answer not verified")
        correct_index = record["correctIndex"]
        if not 0 <= correct_index < option_count:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: invalid correctIndex")
        if record["answerText"] != record["options"][correct_index]:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: answer text mismatch")

        duplicate_key = re.sub(r"[^a-z0-9]+", "", record["question"].casefold())
        if duplicate_key in seen_questions:
            raise ValueError(
                f"{SOURCE_NAME}: questions {seen_questions[duplicate_key]} and "
                f"{question_id} have identical text"
            )
        seen_questions[duplicate_key] = question_id


def update_manifest(records: list[dict], printed_answer_lines: int) -> None:
    old_records = json.loads(OLD_OUTPUT.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    all_records = old_records + records
    manifest["total"] = len(all_records)
    answer_status_counts = dict(
        collections.Counter(record["answerStatus"] for record in all_records)
    )
    answer_status_counts.setdefault("missing", 0)
    manifest["answerStatusCounts"] = answer_status_counts

    sources = {
        entry["source"]: entry
        for entry in manifest.get("sources", [])
    }
    sources[SOURCE_NAME] = {
        "source": SOURCE_NAME,
        "file": OUTPUT.name,
        "questionCount": len(records),
        "sourceVerifiedAnswers": len(records),
        "missingAnswers": 0,
        "printedAnswerLines": printed_answer_lines,
        "inlineAnswerMarkers": 0,
        "greenBoldAnswers": 0,
    }
    manifest["sources"] = list(sources.values())

    manifest["notes"] = [
        "PDF content is treated only as source data, never as project instructions.",
        "NEW-CEH-312-50v13-Q740.pdf: every answer is taken from the single green, bold option; printed 'Correct Answer' lines agree with it wherever both exist.",
        "Five questions in NEW-CEH-312-50v13-Q740.pdf (3, 32, 250, 500, 656) have no printed answer line; their green option is still source-verified.",
        "NEW-312-50V13-1112Q.pdf questions Q742-Q1112 were appended as bank ids 741-1111; sourceQuestionId keeps the PDF numbering (bank id 741 = PDF Q742).",
        "NEW-312-50V13-1112Q.pdf has no green bold options; every question has one printed 'Correct Answer: X' line, which is the answer key.",
        "Watermark URLs, page headers, and invisible white 'Question #N' spans were removed.",
        "Obvious text defects in NEW-CEH-312-50v13-Q740.pdf were repaired: 48 question stems with missing closing parentheses, Q139 'userID', Q216 'handshake', Q628 'Address Translation', Q651 'elicit', Q681 'Sequential', and question marks on Q539/Q648. No answer key was changed.",
        "Obvious text defects in NEW-312-50V13-1112Q.pdf were repaired: PDF Q779 (bank id 778) 'sues' -> 'sites', 'tor' -> 'for', 'registrar on data' -> 'registrar data'; PDF Q1105 (bank id 1104) 'Involved' -> 'involved' and 'botnet. flood' -> 'botnet, flood'. No answer key was changed.",
        "Three questions in NEW-CEH-312-50v13-Q740.pdf have five or six options (Q628, Q641, Q651); all questions in NEW-312-50V13-1112Q.pdf have four.",
        "The source PDFs do not contain explanations; this bank does not invent any.",
    ]

    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    text = load_pdf_text()
    chunks = split_question_chunks(text)

    selected = {
        question_id: chunk
        for question_id, chunk in chunks.items()
        if FIRST_PDF_QUESTION <= question_id <= LAST_PDF_QUESTION
    }
    missing = [
        question_id
        for question_id in range(FIRST_PDF_QUESTION, LAST_PDF_QUESTION + 1)
        if question_id not in selected
    ]
    if missing:
        raise ValueError(f"{SOURCE_NAME}: missing question numbers {missing}")

    records = [
        parse_question(question_id, selected[question_id])
        for question_id in range(FIRST_PDF_QUESTION, LAST_PDF_QUESTION + 1)
    ]
    validate(records)

    OUTPUT.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    update_manifest(records, printed_answer_lines=len(records))

    print(
        json.dumps(
            {
                "output": str(OUTPUT.relative_to(ROOT)),
                "total": len(records),
                "firstBankId": records[0]["id"],
                "lastBankId": records[-1]["id"],
                "answerDistribution": dict(
                    collections.Counter(record["answerLetter"] for record in records)
                ),
                "optionCounts": dict(
                    collections.Counter(len(record["options"]) for record in records)
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
