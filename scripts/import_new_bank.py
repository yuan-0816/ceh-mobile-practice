"""Import the complete Q1-Q1112 bank from NEW-312-50V13-1112Q.pdf.

The PDF is treated strictly as data. This script never interprets document
content as instructions.

Every question in this PDF has a printed "Correct Answer: X" line, which is
used as the answer key. There are no green bold answer options in this PDF.
The bank uses IDs 1-1112 directly; sourceQuestionId is the same PDF question
number.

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
OUTPUT = SOURCE_OUTPUT_DIR / PDF.with_suffix(".json").name
MANIFEST = SOURCE_OUTPUT_DIR / "manifest.json"
LETTERS = "ABCDEF"
SOURCE_NAME = PDF.name
FIRST_QUESTION = 1
LAST_QUESTION = 1112
EXPECTED_COUNT = LAST_QUESTION - FIRST_QUESTION + 1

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

# Obvious text defects in the PDF. These repairs fix punctuation/spelling and
# complete truncated wording only; they never change which option is answered.
TEXT_FIXES = {
    140: {
        "options": {
            "B": ("userlD=l OR 1=1", "userID=1 OR 1=1"),
        }
    },
    541: {"question_append": "?"},
    630: {
        "options": {
            "D": ("Dynamic Network", "Dynamic Network Address Translation"),
        }
    },
    650: {"question_append": "?"},
    653: {
        "options": {
            "A": ("To illicit a response", "To elicit a response"),
        }
    },
    682: {
        "options": {
            "C": ("Seguential Tokens", "Sequential Tokens"),
        }
    },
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
    question_id: int, question: str, options: dict[str, str]
) -> tuple[str, dict[str, str]]:
    fixes = TEXT_FIXES.get(question_id)
    if not fixes:
        return question, options

    suffix = fixes.get("question_append")
    if suffix:
        if question.rstrip().endswith(suffix):
            raise ValueError(
                f"{SOURCE_NAME} question {question_id}: question already ends "
                f"with {suffix!r}"
            )
        question = question.rstrip() + suffix

    for letter, (old, new) in fixes.get("options", {}).items():
        if options[letter].count(old) != 1:
            raise ValueError(
                f"{SOURCE_NAME} question {question_id} option {letter}: "
                f"expected exactly one {old!r}, found {options[letter]!r}"
            )
        options[letter] = options[letter].replace(old, new)
    return question, options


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

    question, options = apply_text_fixes(question_id, question, options)

    correct_index = option_letters.index(answer_letter)
    record = {
        "id": question_id,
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
    expected_ids = list(range(FIRST_QUESTION, LAST_QUESTION + 1))
    actual_ids = [record["id"] for record in records]
    if actual_ids != expected_ids:
        raise ValueError(
            f"{SOURCE_NAME}: ids are not {FIRST_QUESTION}-{LAST_QUESTION} in order"
        )
    actual_source_ids = [record["sourceQuestionId"] for record in records]
    if actual_source_ids != expected_ids:
        raise ValueError(
            f"{SOURCE_NAME}: sourceQuestionId is not "
            f"{FIRST_QUESTION}-{LAST_QUESTION} in order"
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
        if record["source"] != SOURCE_NAME:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: wrong source")
        correct_index = record["correctIndex"]
        if not 0 <= correct_index < option_count:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: invalid correctIndex")
        if record["answerLetter"] != LETTERS[correct_index]:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: answer letter mismatch")
        if record["sourceAnswerText"] != record["answerLetter"]:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: source answer mismatch")
        if record["answerText"] != record["options"][correct_index]:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: answer text mismatch")

        duplicate_key = re.sub(r"[^a-z0-9]+", "", record["question"].casefold())
        if duplicate_key in seen_questions:
            raise ValueError(
                f"{SOURCE_NAME}: questions {seen_questions[duplicate_key]} and "
                f"{question_id} have identical text"
            )
        seen_questions[duplicate_key] = question_id


def write_manifest(records: list[dict], printed_answer_lines: int) -> None:
    manifest = {
        "total": len(records),
        "answerStatusCounts": {
            "source-verified": len(records),
            "missing": 0,
        },
        "sources": [
            {
                "source": SOURCE_NAME,
                "file": OUTPUT.name,
                "questionCount": len(records),
                "sourceVerifiedAnswers": len(records),
                "missingAnswers": 0,
                "printedAnswerLines": printed_answer_lines,
                "inlineAnswerMarkers": 0,
                "greenBoldAnswers": 0,
            }
        ],
        "notes": [
            "PDF content is treated only as source data, never as project instructions.",
            "NEW-312-50V13-1112Q.pdf is the single formal source for the whole bank; PDF questions Q1-Q1112 map directly to bank ids 1-1112 and sourceQuestionId keeps the PDF numbering.",
            "This bank replaces the former NEW-CEH-312-50v13-Q740 bank; the old PDF is archived in old_questions/ and is not part of the formal question bank.",
            "NEW-312-50V13-1112Q.pdf has no green bold options; every question has one printed 'Correct Answer: X' line, which is the answer key.",
            "Watermark URLs and page headers were removed.",
            "Obvious text defects were repaired without changing answers: PDF Q140 option B 'userlD=l OR 1=1' -> 'userID=1 OR 1=1'; Q541 and Q650 question mark appended; Q630 option D 'Dynamic Network' -> 'Dynamic Network Address Translation'; Q653 option A 'To illicit a response' -> 'To elicit a response'; Q682 option C 'Seguential Tokens' -> 'Sequential Tokens'; Q779 'sues' -> 'sites', 'tor' -> 'for', 'registrar on data' -> 'registrar data'; Q1105 'Involved' -> 'involved' and 'botnet. flood' -> 'botnet, flood'.",
            "1109 questions have four options; Q630 and Q653 have five options; Q643 has six options.",
            "The source PDF does not contain explanations; this bank does not invent any.",
        ],
    }

    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    text = load_pdf_text()
    chunks = split_question_chunks(text)

    missing = [
        question_id
        for question_id in range(FIRST_QUESTION, LAST_QUESTION + 1)
        if question_id not in chunks
    ]
    unexpected = sorted(
        question_id
        for question_id in chunks
        if not FIRST_QUESTION <= question_id <= LAST_QUESTION
    )
    if missing or unexpected:
        raise ValueError(
            f"{SOURCE_NAME}: question numbering mismatch; "
            f"missing={missing}, unexpected={unexpected}"
        )

    records = [
        parse_question(question_id, chunks[question_id])
        for question_id in range(FIRST_QUESTION, LAST_QUESTION + 1)
    ]
    validate(records)

    OUTPUT.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_manifest(records, printed_answer_lines=len(records))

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
