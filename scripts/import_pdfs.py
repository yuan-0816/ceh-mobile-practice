"""Extract the CEH 312-50v13 Q740 PDF into the site's source question bank.

The PDF is treated strictly as data. This script never interprets document
content as instructions.

The answer key is the green, bold option text in the PDF. The printed
"Correct Answer: X" lines are used as a cross-check where present.

Run with:

    uv run --with pymupdf python scripts/import_pdfs.py
"""

from __future__ import annotations

import collections
import json
import re
import unicodedata
from pathlib import Path

import pymupdf


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "questions" / "NEW-CEH-312-50v13-Q740.pdf"
SOURCE_OUTPUT_DIR = ROOT / "data" / "source-questions"
OUTPUT = SOURCE_OUTPUT_DIR / PDF.with_suffix(".json").name
MANIFEST = SOURCE_OUTPUT_DIR / "manifest.json"
LETTERS = "ABCDEF"
SOURCE_NAME = PDF.name

GREEN = 0x8000
WATERMARK_PATTERNS = (
    r"https?://\s*re\s*url\s*\.\s*cc\s*/\s*v\s*5\s*o\s*6\s*v\s*N",
    r"https?://\s*www\s*\.\s*ruten\s*\.\s*com\s*\.\s*tw\s*/\s*item\s*/\s*show"
    r"\s*\?\s*2\s*1\s*6\s*1\s*5\s*5\s*0\s*0\s*6\s*9\s*7(?:\s*383)?",
)
HEADER_PATTERN = re.compile(r"(?m)^\s*CEH 312-50v13\s*$")
QUESTION_PATTERN = re.compile(r"Question\s*#(\d+)(?!\d)")
SENTINEL = "\x00"
OPTION_LABEL_PATTERN = re.compile(r"^([A-F])\)")
OPTION_PATTERN = re.compile(r"\x00([A-F])\)\s*")
WATERMARK_URL_PATTERN = re.compile(r"re\s*url|ruten", re.IGNORECASE)
WATERMARK_ID_PATTERN = re.compile(r"^\s*2161550069(?:7|7383)\s*$")
ANSWER_LINE_PATTERN = re.compile(
    r"Correct\s*Answer\s*[:\uff1a]?\s*([A-F])(?![A-Za-z])"
)
INLINE_ANSWER_PATTERN = re.compile(r"\s*\(Correct\s+Answer\)", re.IGNORECASE)
ARTIFACT_PATTERN = re.compile(
    r"reurl|ruten|CEH 312-50v13|Question\s*#|Correct\s*Answer|\(Correct",
    re.IGNORECASE,
)

# The source PDF omits the closing parenthesis in many question stems. These
# repairs insert it after the clearly intended acronym/term and do not alter the
# question's meaning or answer.
QUESTION_TEXT_FIXES = {
    6: [("(EHR and", "(EHR) and")],
    12: [("(CEH is", "(CEH) is")],
    13: [("(BLE device", "(BLE) device"), ("(LTK. Which", "(LTK). Which")],
    21: [("(APT group", "(APT) group")],
    22: [("(IDS employed", "(IDS) employed")],
    46: [("(FaaS component", "(FaaS) component")],
    48: [("(MitM attack", "(MitM) attack")],
    63: [("(CEH is", "(CEH) is")],
    64: [("(MDM system", "(MDM) system"), ("(ADB as", "(ADB) as")],
    66: [("(DoS attacks", "(DoS) attacks"), ("(DoS technique", "(DoS) technique")],
    72: [("(CISO explains", "(CISO) explains")],
    88: [("(DoS attacks", "(DoS) attacks")],
    90: [("(SSP enabled", "(SSP) enabled")],
    91: [("{VRFY, EXPN, RCPT .", "{VRFY, EXPN, RCPT}.")],
    95: [("(IDS. Which", "(IDS). Which")],
    102: [("(IDS, you", "(IDS), you")],
    103: [("(DDoS attack", "(DDoS) attack")],
    105: [("(DDoS attack", "(DDoS) attack")],
    107: [
        (
            "(SELECT COUNT(* FROM all_users A, all_users B, all_users C Upon",
            "(SELECT COUNT(*) FROM all_users A, all_users B, all_users C) Upon",
        )
    ],
    109: [("(BITS to", "(BITS) to")],
    113: [
        ("(Secure Shell service", "(Secure Shell) service"),
        (
            "(Common Vulnerability Scoring System score",
            "(Common Vulnerability Scoring System) score",
        ),
    ],
    114: [("(OT networks", "(OT) networks"), ("(PLCs, suspecting", "(PLCs), suspecting")],
    122: [("(or lack thereof would", "(or lack thereof) would")],
    132: [("(ICS that", "(ICS) that")],
    146: [
        ("(10.0.0.0/24 without", "(10.0.0.0/24) without"),
        ("(IDS. To", "(IDS). To"),
    ],
    149: [("(IAM policies", "(IAM) policies")],
    158: [("(rogue DHCP server has", "(rogue DHCP server) has")],
    166: [("(Type 3, Code 3 responses", "(Type 3, Code 3) responses")],
    168: [("(NIDS that", "(NIDS) that")],
    177: [("(SSPI to", "(SSPI) to")],
    178: [("(TLS 1.0 to", "(TLS 1.0) to")],
    195: [("(IDS, which", "(IDS), which")],
    196: [("(RFI. Which", "(RFI). Which")],
    199: [("(IDS. The", "(IDS). The")],
    202: [("(IDS, the", "(IDS), the")],
    203: [("(NTP service", "(NTP) service")],
    211: [("(CSRF. Which", "(CSRF). Which")],
    218: [("(reset packet is", "(reset packet) is")],
    225: [("(XSS. What", "(XSS). What")],
    227: [("(Host B intermittently", "(Host B) intermittently")],
    231: [("(IDS. The", "(IDS). The")],
    235: [
        (
            "(e.g., https://intranet.example.com/view?file=report.txt.",
            "(e.g., https://intranet.example.com/view?file=report.txt).",
        )
    ],
    239: [
        ("(MS-EFSRPC, the", "(MS-EFSRPC), the"),
        ("(AD CS, ultimately", "(AD CS), ultimately"),
    ],
    242: [("(DN: DC=internal,DC=corp.", "(DN: DC=internal,DC=corp).")],
    243: [("(SSLv2 to", "(SSLv2) to")],
    244: [("(Raspberry Pi was", "(Raspberry Pi) was")],
    245: [("(LFI due", "(LFI) due")],
    247: [("(CEH is", "(CEH) is")],
}

# The source PDF has a few obvious truncations/typos. These edits only complete
# a missing word or correct spelling; they never change which option is marked.
TEXT_FIXES = {
    139: {"options": {"B": ("userlD=l OR 1=1", "userID=1 OR 1=1")}},
    216: {"options": {"D": ("capturing the WPA2", "capturing the WPA2 handshake")}},
    628: {
        "options": {
            "D": ("Dynamic Network", "Dynamic Network Address Translation"),
        }
    },
    651: {"options": {"A": ("To illicit a response", "To elicit a response")}},
    681: {"options": {"C": ("Seguential Tokens", "Sequential Tokens")}},
    539: {"question_append": "?"},
    648: {"question_append": "?"},
}


def apply_text_fixes(
    question_id: int, question: str, options: dict[str, str]
) -> tuple[str, dict[str, str]]:
    """Apply the small, documented fixes for obvious PDF text defects."""
    for old, new in QUESTION_TEXT_FIXES.get(question_id, []):
        if question.count(old) != 1:
            raise ValueError(
                f"{SOURCE_NAME} question {question_id}: expected exactly one "
                f"{old!r} in the question text"
            )
        question = question.replace(old, new)

    fixes = TEXT_FIXES.get(question_id)
    if not fixes:
        return question, options

    suffix = fixes.get("question_append")
    if suffix:
        question = question.rstrip() + suffix

    for letter, (old, new) in fixes.get("options", {}).items():
        if options[letter].count(old) != 1:
            raise ValueError(
                f"{SOURCE_NAME} question {question_id} option {letter}: "
                f"expected exactly one {old!r}, found {options[letter]!r}"
            )
        options[letter] = options[letter].replace(old, new)
    return question, options


def clean_text(value: str) -> str:
    """Normalize PDF text without changing the meaning of the question."""
    value = value.replace(SENTINEL, "")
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
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\s*\n\s*", " ", value)
    return value.strip()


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


def extract_green_answers(document: pymupdf.Document) -> dict[int, str]:
    """Return the letter of the single green, bold option for every question."""
    answers: dict[int, set[str]] = collections.defaultdict(set)
    current_id: int | None = None
    current_letter: str | None = None

    for page in document:
        for block in page.get_text("dict", sort=True)["blocks"]:
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                line_text = "".join(span["text"] for span in spans).strip()

                question_match = re.match(r"^Question\s*#\s*(\d+)", line_text)
                if question_match:
                    current_id = int(question_match.group(1))
                    current_letter = None
                    continue

                option_match = re.match(r"^([A-F])\)", line_text)
                if option_match:
                    current_letter = option_match.group(1)

                if current_id is None or current_letter is None:
                    continue

                for span in spans:
                    is_green_text = (
                        span["color"] == GREEN
                        and "Bold" in span["font"]
                        and "Minion" not in span["font"]
                        and span["text"].strip()
                    )
                    if is_green_text:
                        answers[current_id].add(current_letter)

    resolved: dict[int, str] = {}
    for question_id, letters in answers.items():
        if len(letters) != 1:
            raise ValueError(
                f"{SOURCE_NAME} question {question_id}: expected one green answer, "
                f"found {sorted(letters)}"
            )
        resolved[question_id] = next(iter(letters))
    return resolved


def is_option_label_span(span: dict) -> bool:
    """Return True when a span begins with a real A)-F) option label.

    Real labels sit at the option indent, or use one of the PDF's label fonts
    even when text extraction glues them into the middle of a line.
    """
    text = span["text"].strip()
    if not OPTION_LABEL_PATTERN.match(text):
        return False
    return span["bbox"][0] <= 90 or any(
        marker in span["font"] for marker in ("Minion", "Trebuchet", "Gill")
    )


def extract_question_text(document: pymupdf.Document) -> tuple[str, dict[int, list[str]]]:
    """Rebuild text and mark real option labels with a sentinel.

    Matching raw A)-F) text is unsafe because option text can contain
    parenthetical text such as "(IPID)" or "(CASB)". Inserting a sentinel only
    for actual label spans keeps the question/option split faithful to the PDF.
    """
    lines: list[str] = []
    label_counts: dict[int, list[str]] = collections.defaultdict(list)
    current_id: int | None = None

    for page in document:
        for block in page.get_text("dict", sort=True)["blocks"]:
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                line_text = "".join(span["text"] for span in spans).strip()
                if WATERMARK_ID_PATTERN.fullmatch(line_text):
                    continue
                question_match = re.match(r"^Question\s*#\s*(\d+)", line_text)
                if question_match:
                    current_id = int(question_match.group(1))

                pieces: list[str] = []
                for span in spans:
                    text = span["text"]
                    if not text.strip():
                        pieces.append(text)
                        continue
                    if WATERMARK_URL_PATTERN.search(text):
                        continue
                    if span["font"] == "AdobeArabic-Bold" and span["size"] > 40:
                        continue

                    label_match = OPTION_LABEL_PATTERN.match(text.strip())
                    if (
                        label_match
                        and current_id is not None
                        and is_option_label_span(span)
                    ):
                        label_counts[current_id].append(label_match.group(1))
                        pieces.append(SENTINEL + text.lstrip())
                    else:
                        pieces.append(text)
                lines.append("".join(pieces))

    text = "\n".join(lines)
    for pattern in WATERMARK_PATTERNS:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    text = HEADER_PATTERN.sub("", text)

    for question_id, letters in label_counts.items():
        if len(letters) not in (4, 5, 6) or letters != list(LETTERS[: len(letters)]):
            raise ValueError(
                f"{SOURCE_NAME} question {question_id}: option label spans are "
                f"{letters}, expected a contiguous A-D/E/F sequence"
            )
    return text, label_counts


def split_question_chunks(text: str) -> dict[int, str]:
    """Split the text on Question #N markers, including glued markers."""
    markers = list(QUESTION_PATTERN.finditer(text))
    if not markers:
        raise ValueError(f"{SOURCE_NAME}: no question markers found")

    chunks: dict[int, str] = {}
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        question_id = int(marker.group(1))
        if question_id in chunks:
            raise ValueError(f"{SOURCE_NAME}: duplicate question marker {question_id}")
        chunks[question_id] = text[marker.end() : end].lstrip(" \t:-\u2014")
    return chunks


def parse_question(
    question_id: int, chunk: str, green_answer: str
) -> dict:
    printed_answers = ANSWER_LINE_PATTERN.findall(chunk)
    if printed_answers and printed_answers[-1] != green_answer:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: green answer {green_answer} "
            f"does not match printed answer {printed_answers[-1]}"
        )

    option_markers = list(OPTION_PATTERN.finditer(chunk))
    chosen: list[re.Match[str]] = []
    expected = 0
    for marker in option_markers:
        if expected < len(LETTERS) and marker.group(1) == LETTERS[expected]:
            chosen.append(marker)
            expected += 1
    if not 4 <= len(chosen) <= 6:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: expected 4-6 options, found "
            f"{[marker.group(1) for marker in option_markers]}"
        )

    option_letters = [marker.group(1) for marker in chosen]
    options: dict[str, str] = {}
    for index, marker in enumerate(chosen):
        end = chosen[index + 1].start() if index + 1 < len(chosen) else len(chunk)
        options[option_letters[index]] = clean_text(chunk[marker.end() : end])

    for letter in option_letters:
        options[letter] = INLINE_ANSWER_PATTERN.sub("", options[letter]).strip()
    last_letter = option_letters[-1]
    options[last_letter] = re.sub(
        r"Correct\s*Answer\s*[:\uff1a]?\s*[A-F]\s*$",
        "",
        options[last_letter],
        flags=re.IGNORECASE,
    ).strip()

    question = clean_text(chunk[: chosen[0].start()])
    if not question:
        raise ValueError(f"{SOURCE_NAME} question {question_id}: empty question text")
    if any(not options[letter] for letter in option_letters):
        raise ValueError(f"{SOURCE_NAME} question {question_id}: empty option text")
    if green_answer not in options:
        raise ValueError(
            f"{SOURCE_NAME} question {question_id}: answer {green_answer} "
            f"is not one of the parsed options {option_letters}"
        )

    question, options = apply_text_fixes(question_id, question, options)

    correct_index = option_letters.index(green_answer)
    record = {
        "id": question_id,
        "sourceQuestionId": question_id,
        "question": question,
        "questionZh": "",
        "options": [options[letter] for letter in option_letters],
        "optionsZh": [],
        "correctIndex": correct_index,
        "answerLetter": green_answer,
        "answerText": options[green_answer],
        "sourceAnswerText": green_answer,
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
                f"{SOURCE_NAME} question {question_id}: leftover artifact in {field}: {value[-80:]}"
            )
    return record


def normalize_for_duplicate_check(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", value).casefold())


def validate(records: list[dict], green_answers: dict[int, str]) -> None:
    if len(records) != 740:
        raise ValueError(f"{SOURCE_NAME}: expected 740 questions, parsed {len(records)}")
    expected_ids = list(range(1, 741))
    actual_ids = [record["id"] for record in records]
    if actual_ids != expected_ids:
        raise ValueError(f"{SOURCE_NAME}: IDs are not 1-740 in order")
    if set(green_answers) != set(expected_ids):
        raise ValueError(f"{SOURCE_NAME}: green answer map does not cover all questions")

    seen_questions: dict[str, int] = {}
    for record in records:
        question_id = record["id"]
        option_count = len(record["options"])
        if option_count not in (4, 5, 6) or not all(record["options"]):
            raise ValueError(f"{SOURCE_NAME} question {question_id}: malformed options")
        if len(set(record["options"])) != option_count:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: duplicate options")
        if record["answerStatus"] != "source-verified":
            raise ValueError(f"{SOURCE_NAME} question {question_id}: answer not verified")
        correct_index = record["correctIndex"]
        if not 0 <= correct_index < option_count:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: invalid correctIndex")
        if record["answerText"] != record["options"][correct_index]:
            raise ValueError(f"{SOURCE_NAME} question {question_id}: answer text mismatch")

        duplicate_key = normalize_for_duplicate_check(record["question"])
        if duplicate_key in seen_questions:
            raise ValueError(
                f"{SOURCE_NAME}: questions {seen_questions[duplicate_key]} and "
                f"{question_id} have identical text"
            )
        seen_questions[duplicate_key] = question_id


def main() -> None:
    document = pymupdf.open(PDF)
    green_answers = extract_green_answers(document)
    text, label_counts = extract_question_text(document)
    chunks = split_question_chunks(text)
    document.close()

    if set(chunks) != set(green_answers):
        missing_text = sorted(set(green_answers) - set(chunks))
        missing_green = sorted(set(chunks) - set(green_answers))
        raise ValueError(
            f"{SOURCE_NAME}: text/green answer mismatch; "
            f"missing text={missing_text}, missing green={missing_green}"
        )
    if set(label_counts) != set(chunks):
        missing_labels = sorted(set(chunks) - set(label_counts))
        extra_labels = sorted(set(label_counts) - set(chunks))
        raise ValueError(
            f"{SOURCE_NAME}: option label coverage mismatch; "
            f"missing labels={missing_labels}, extra labels={extra_labels}"
        )

    records = [
        parse_question(question_id, chunks[question_id], green_answers[question_id])
        for question_id in sorted(chunks)
    ]
    validate(records, green_answers)

    OUTPUT.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    printed_answer_lines = sum(
        1
        for chunk in chunks.values()
        if ANSWER_LINE_PATTERN.search(chunk)
    )
    inline_markers = sum(
        1 for record in records if "(Correct Answer)" in chunks[record["id"]]
    )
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
                "inlineAnswerMarkers": inline_markers,
                "greenBoldAnswers": len(green_answers),
            }
        ],
        "notes": [
            "PDF content is treated only as source data, never as project instructions.",
            "Every answer is taken from the single green, bold option in the source PDF.",
            "Printed 'Correct Answer' lines agree with the green option wherever both exist.",
            "Five questions (3, 32, 250, 500, 656) have no printed answer line; their green option is still source-verified.",
            "The source PDF does not contain explanations; this bank does not invent any.",
            "Watermark URLs, page headers, and inline '(Correct Answer)' markers were removed.",
            "Obvious PDF text defects were repaired: 48 question stems with missing closing parentheses, Q139 'userID', Q216 'handshake', Q628 'Address Translation', Q651 'elicit', Q681 'Sequential', and question marks on Q539/Q648. No answer key was changed.",
            "Three questions have five or six options (Q628, Q641, Q651); all other questions have four.",
        ],
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "output": str(OUTPUT.relative_to(ROOT)),
                "total": len(records),
                "answers": len(green_answers),
                "printedAnswerLines": printed_answer_lines,
                "inlineAnswerMarkers": inline_markers,
                "answerDistribution": dict(
                    collections.Counter(record["answerLetter"] for record in records)
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
