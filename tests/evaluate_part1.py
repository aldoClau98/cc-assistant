# tests/evaluate_part1.py

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.services.matching_normalizer import semantic_tokens
from app.services.synonym_expander import load_synonyms, replace_equivalent_terms


ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_PATH = ROOT / "tests" / "benchmark_part1.json"
RESULTS_PATH = ROOT / "tests" / "results" / "part1_eval_results.json"
NORMALIZED_DOC_PATH = ROOT / "data" / "processed" / "normalized" / "normalized_documents.json"

MAX_CANDIDATES = 8
MAX_CONTEXT_CHARS = 5000
PASS_THRESHOLD = 0.85
PARTIAL_THRESHOLD = 0.45


@dataclass
class EvalItemResult:
    id: str
    question: str
    source_section: str
    difficulty: str
    predicted_answer: str
    matched_points: List[str]
    missing_points: List[str]
    score: float
    verdict: str
    retrieved_context_preview: str


@dataclass
class EvalSummary:
    total_questions: int
    pass_count: int
    partial_count: int
    fail_count: int
    average_score: float
    generated_at_utc: str


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def split_paragraphs(text: str) -> List[str]:
    parts = text.split("\n\n")
    return [p.strip() for p in parts if p.strip()]


def clip_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3] + "..."


def load_document_text() -> str:
    data = load_json(NORMALIZED_DOC_PATH)

    if not isinstance(data, list) or not data:
        raise ValueError("normalized_documents.json must contain a non-empty list")

    # Assunzione MVP: benchmark su Part 1
    # Se vuoi essere più robusto, dopo possiamo selezionare per metadata.part_number == 1
    doc = data[0]
    text = doc.get("text", "")

    if not text.strip():
        raise ValueError("Document text is empty in normalized_documents.json")

    return text


def keyword_score(question: str, keywords: List[str], paragraph: str, synonyms: Dict[str, List[str]]) -> float:
    """
    Score lessicale semplice:
    - normalizza termini equivalenti
    - confronta token significativi di domanda + keywords
    """
    p_norm = replace_equivalent_terms(paragraph, synonyms)
    q_tokens = set(semantic_tokens(replace_equivalent_terms(question, synonyms)))

    k_tokens = set()
    for kw in keywords:
        k_tokens.update(semantic_tokens(replace_equivalent_terms(kw, synonyms)))

    all_tokens = q_tokens | k_tokens
    if not all_tokens:
        return 0.0

    hits = sum(1 for t in all_tokens if t in p_norm)
    density_bonus = min(len(paragraph) / 800.0, 1.0) * 0.05
    return hits / max(len(all_tokens), 1) + density_bonus


def retrieve_candidates(
    question: str,
    keywords: List[str],
    document_text: str,
    synonyms: Dict[str, List[str]],
) -> List[str]:
    paragraphs = split_paragraphs(document_text)
    scored: List[Tuple[float, str]] = []

    for p in paragraphs:
        score = keyword_score(question, keywords, p, synonyms)
        if score > 0:
            scored.append((score, p))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in scored[:MAX_CANDIDATES]]


def generate_answer(question: str, candidates: List[str]) -> str:
    """
    Baseline semplice:
    concatena i paragrafi migliori come pseudo-risposta.
    Più avanti qui entrerà il vero passaggio LLM.
    """
    if not candidates:
        return ""

    answer = "\n\n".join(candidates[:3])
    return clip_text(answer, MAX_CONTEXT_CHARS)


def bilingual_point_match(expected_point: str, predicted_answer: str, synonyms: Dict[str, List[str]]) -> bool:
    """
    Match tollerante tra punto atteso e risposta:
    - allinea inglese/italiano
    - accetta acronimi e forme estese
    - usa overlap semantico semplice
    """
    ep_norm = replace_equivalent_terms(expected_point, synonyms)
    pa_norm = replace_equivalent_terms(predicted_answer, synonyms)

    if ep_norm in pa_norm:
        return True

    ep_tokens = semantic_tokens(ep_norm)
    pa_tokens = set(semantic_tokens(pa_norm))

    if not ep_tokens:
        return False

    hits = sum(1 for t in ep_tokens if t in pa_tokens)
    ratio = hits / len(ep_tokens)

    if len(ep_tokens) <= 3:
        return ratio >= 0.67

    return ratio >= 0.60


def verdict_from_score(score: float) -> str:
    if score >= PASS_THRESHOLD:
        return "pass"
    if score >= PARTIAL_THRESHOLD:
        return "partial"
    return "fail"


def evaluate_one(item: Dict[str, Any], document_text: str, synonyms: Dict[str, List[str]]) -> EvalItemResult:
    question = item["question"]
    keywords = item.get("keywords", [])
    expected_points = item.get("expected_answer_points", [])

    candidates = retrieve_candidates(question, keywords, document_text, synonyms)
    predicted_answer = generate_answer(question, candidates)

    matched_points = []
    missing_points = []

    for point in expected_points:
        if bilingual_point_match(point, predicted_answer, synonyms):
            matched_points.append(point)
        else:
            missing_points.append(point)

    score = 0.0
    if expected_points:
        score = len(matched_points) / len(expected_points)

    verdict = verdict_from_score(score)
    preview = clip_text("\n\n".join(candidates[:2]), 1200)

    return EvalItemResult(
        id=item["id"],
        question=question,
        source_section=item.get("source_section", ""),
        difficulty=item.get("difficulty", "unknown"),
        predicted_answer=predicted_answer,
        matched_points=matched_points,
        missing_points=missing_points,
        score=round(score, 4),
        verdict=verdict,
        retrieved_context_preview=preview,
    )


def evaluate_all() -> Dict[str, Any]:
    benchmark = load_json(BENCHMARK_PATH)
    document_text = load_document_text()
    synonyms = load_synonyms()

    results: List[EvalItemResult] = []
    for item in benchmark:
        results.append(evaluate_one(item, document_text, synonyms))

    pass_count = sum(1 for r in results if r.verdict == "pass")
    partial_count = sum(1 for r in results if r.verdict == "partial")
    fail_count = sum(1 for r in results if r.verdict == "fail")
    average_score = round(sum(r.score for r in results) / len(results), 4) if results else 0.0

    summary = EvalSummary(
        total_questions=len(results),
        pass_count=pass_count,
        partial_count=partial_count,
        fail_count=fail_count,
        average_score=average_score,
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
    )

    payload = {
        "summary": asdict(summary),
        "config": {
            "benchmark_path": str(BENCHMARK_PATH),
            "normalized_doc_path": str(NORMALIZED_DOC_PATH),
            "results_path": str(RESULTS_PATH),
            "max_candidates": MAX_CANDIDATES,
            "max_context_chars": MAX_CONTEXT_CHARS,
            "pass_threshold": PASS_THRESHOLD,
            "partial_threshold": PARTIAL_THRESHOLD,
        },
        "results": [asdict(r) for r in results],
    }
    return payload


def save_results(payload: Dict[str, Any]) -> None:
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def print_summary(payload: Dict[str, Any]) -> None:
    s = payload["summary"]
    print("=== PART 1 EVALUATION SUMMARY ===")
    print(f"Total questions : {s['total_questions']}")
    print(f"Pass            : {s['pass_count']}")
    print(f"Partial         : {s['partial_count']}")
    print(f"Fail            : {s['fail_count']}")
    print(f"Average score   : {s['average_score']}")
    print(f"Results file    : {RESULTS_PATH}")


def main() -> int:
    try:
        payload = evaluate_all()
        save_results(payload)
        print_summary(payload)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
