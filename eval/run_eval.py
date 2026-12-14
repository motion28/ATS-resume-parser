"""Run hand-labeled embedding matching evaluation against eval/eval-cases.json.

Usage (from repo root, with backend/.venv activated and GEMINI_API_KEY in backend/.env):
    backend/.venv/bin/python eval/run_eval.py
    backend/.venv/bin/python eval/run_eval.py --threshold 0.62
    backend/.venv/bin/python eval/run_eval.py --pdf /path/to/resume.pdf
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
EVAL_DIR = ROOT / "eval"
sys.path.insert(0, str(BACKEND_DIR))

import matching  # noqa: E402
from models import ParsedResume  # noqa: E402

HARD_NEGATIVE_KEYWORDS = (
    "kubernetes",
    "aws",
    "terraform",
    "rag",
    ".net",
    "angular",
    "power platform",
    "copilot studio",
    "iam",
    "swift",
    "ios",
)


def load_resume(resume_path: Path, pdf_path: Optional[Path]) -> ParsedResume:
    if pdf_path is not None:
        import pymupdf
        import extraction

        with pymupdf.open(pdf_path) as doc:
            text = "\n".join(page.get_text() for page in doc)
        return extraction.extract_resume(text)
    data = json.loads(resume_path.read_text(encoding="utf-8"))
    return ParsedResume.model_validate(data)


def validate_cases(cases: list[dict]) -> None:
    for case in cases:
        reqs = set(case["requirements"])
        exp_m = set(case["expected_matched"])
        exp_x = set(case["expected_missing"])
        if exp_m & exp_x:
            raise ValueError(f"{case['id']}: overlap between expected_matched and expected_missing")
        if (exp_m | exp_x) != reqs:
            raise ValueError(f"{case['id']}: expected_matched + expected_missing != requirements")


def evaluate_at_threshold(
    cases: list[dict],
    req_scores: dict[str, tuple[float, str]],
    threshold: float,
) -> dict:
    tp = fp = tn = fn = 0
    hard_neg_violations: list[tuple[str, str, float]] = []
    case_results: list[dict] = []

    for case in cases:
        exp_matched = set(case["expected_matched"])
        matched = []
        missing = []
        false_positives = []
        false_negatives = []

        for req in case["requirements"]:
            score, best_chunk = req_scores[req]
            pred_match = score >= threshold
            true_match = req in exp_matched
            entry = {"requirement": req, "score": score, "best_chunk": best_chunk}

            if pred_match:
                matched.append(entry)
            else:
                missing.append(entry)

            if pred_match and true_match:
                tp += 1
            elif pred_match and not true_match:
                fp += 1
                false_positives.append(entry)
                lower = req.lower()
                if any(kw in lower for kw in HARD_NEGATIVE_KEYWORDS):
                    hard_neg_violations.append((case["id"], req, score))
            elif not pred_match and not true_match:
                tn += 1
            else:
                fn += 1
                false_negatives.append(entry)

        overall_score = round((len(matched) / len(case["requirements"])) * 100)
        case_results.append({
            "id": case["id"],
            "role": case["role"],
            "expected_band": case["expected_band"],
            "expected_score_pct": case["expected_score_pct"],
            "actual_score_pct": overall_score,
            "matched_count": len(matched),
            "total_count": len(case["requirements"]),
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "matched": sorted(matched, key=lambda x: x["score"], reverse=True),
            "missing": sorted(missing, key=lambda x: x["score"], reverse=True),
        })

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    accuracy = (tp + tn) / (tp + fp + tn + fn) if (tp + fp + tn + fn) else 0.0

    ranked = sorted(case_results, key=lambda c: c["actual_score_pct"], reverse=True)
    scores_by_id = {c["id"]: c["actual_score_pct"] for c in case_results}

    # Check explicit pass criteria
    high_above_mid_low = (
        min(scores_by_id["zotec-swe1"], scores_by_id["franklin-ai-solutions"])
        > max(
            scores_by_id["otis-solution-integration"],
            scores_by_id["infisical-solutions"],
            scores_by_id["senior-k8s-aws-sre"],
            scores_by_id["ios-mobile-engineer"],
        )
    )
    lows_under_40 = (
        scores_by_id["senior-k8s-aws-sre"] < 40
        and scores_by_id["ios-mobile-engineer"] < 40
    )
    bottom_two = {ranked[-1]["id"], ranked[-2]["id"]} == {
        "senior-k8s-aws-sre",
        "ios-mobile-engineer",
    }
    no_hard_neg_hits = len(hard_neg_violations) == 0

    return {
        "threshold": threshold,
        "metrics": {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
            "accuracy": round(accuracy, 3),
        },
        "checks": {
            "zotec_and_franklin_above_otis_infisical_and_lows": high_above_mid_low,
            "low_controls_under_40": lows_under_40,
            "low_controls_at_bottom": bottom_two,
            "zero_hard_negative_false_positives": no_hard_neg_hits,
        },
        "hard_negative_violations": hard_neg_violations,
        "actual_ranking": [c["id"] for c in ranked],
        "cases": case_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run embedding matching evaluation.")
    parser.add_argument("--cases", type=Path, default=EVAL_DIR / "eval-cases.json")
    parser.add_argument("--resume", type=Path, default=EVAL_DIR / "resume.json")
    parser.add_argument("--pdf", type=Path, default=None, help="Optional PDF to parse via Groq instead of resume.json")
    parser.add_argument("--threshold", type=float, default=None, help="Threshold to report in detail (defaults to backend MATCH_THRESHOLD)")
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "eval-results.json")
    args = parser.parse_args()

    spec = json.loads(args.cases.read_text(encoding="utf-8"))
    cases = spec["cases"]
    validate_cases(cases)

    resume = load_resume(args.resume, args.pdf)
    threshold = round(args.threshold, 2) if args.threshold is not None else matching._get_threshold()

    resume_chunks = matching.build_resume_chunks(resume)
    unique_reqs: list[str] = []
    seen: set[str] = set()
    for case in cases:
        for req in case["requirements"]:
            if req not in seen:
                seen.add(req)
                unique_reqs.append(req)

    print(f"Embedding {len(resume_chunks)} resume chunks (RETRIEVAL_DOCUMENT) + {len(unique_reqs)} unique requirements (RETRIEVAL_QUERY)...")
    task_types = ["RETRIEVAL_DOCUMENT"] * len(resume_chunks) + ["RETRIEVAL_QUERY"] * len(unique_reqs)
    vectors = matching.embed_texts([*resume_chunks, *unique_reqs], task_types=task_types)
    normalized = [matching._normalize(v) for v in vectors]
    resume_vecs = normalized[: len(resume_chunks)]
    req_vecs = normalized[len(resume_chunks) :]

    # Precompute each requirement's best cosine similarity (rounded to 2 decimals, matching production).
    req_scores: dict[str, tuple[float, str]] = {}
    for req, rvec in zip(unique_reqs, req_vecs):
        best_val = -1.0
        best_chunk = ""
        for chunk, cvec in zip(resume_chunks, resume_vecs):
            val = max(-1.0, min(1.0, sum(a * b for a, b in zip(rvec, cvec))))
            if val > best_val:
                best_val = val
                best_chunk = chunk
        req_scores[req] = (round(best_val, 2), best_chunk)

    primary = evaluate_at_threshold(cases, req_scores, threshold)

    print(f"\n=== EVALUATION AT THRESHOLD {threshold:.2f} ===")
    m = primary["metrics"]
    print(
        f"Accuracy: {m['accuracy']:.1%} | Precision: {m['precision']:.1%} | "
        f"Recall: {m['recall']:.1%} | F1: {m['f1']:.3f} "
        f"(TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']})"
    )

    print("\n--- Pass Criteria ---")
    for name, passed in primary["checks"].items():
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    if primary["hard_negative_violations"]:
        print("  Hard negative violations:")
        for cid, req, sc in primary["hard_negative_violations"]:
            print(f"    - {cid}: {sc:.2f} | {req}")

    print("\n--- Case Scores (High -> Low) ---")
    print(f"{'Case':<28} {'Actual':>8} {'Expected':>10} {'Band':<12} {'FP':>3} {'FN':>3}")
    for c in sorted(primary["cases"], key=lambda x: x["actual_score_pct"], reverse=True):
        print(
            f"{c['id']:<28} {c['actual_score_pct']:>7}% {c['expected_score_pct']:>9}% "
            f"{c['expected_band']:<12} {len(c['false_positives']):>3} {len(c['false_negatives']):>3}"
        )

    print("\n--- Disagreements (False Positives & False Negatives) ---")
    any_err = False
    for c in primary["cases"]:
        for fp_item in c["false_positives"]:
            any_err = True
            print(f"  [FP] {c['id']} ({fp_item['score']:.2f}): {fp_item['requirement']}")
            print(f"       matched chunk: {fp_item['best_chunk'][:110]}")
        for fn_item in c["false_negatives"]:
            any_err = True
            print(f"  [FN] {c['id']} ({fn_item['score']:.2f}): {fn_item['requirement']}")
            print(f"       closest chunk: {fn_item['best_chunk'][:110]}")
    if not any_err:
        print("  None! 100% agreement with hand labels.")

    # Threshold sweep (zero extra API calls)
    print("\n=== THRESHOLD SWEEP (0.50 -> 0.90) ===")
    print(f"{'Thresh':>6} {'Acc':>6} {'Prec':>6} {'Rec':>6} {'F1':>6} {'FP':>3} {'FN':>3} {'HardNeg':>7} {'AllChecks':>9}")
    sweep = []
    for step in range(50, 91, 2):
        t = round(step / 100, 2)
        res = evaluate_at_threshold(cases, req_scores, t)
        rm = res["metrics"]
        all_ok = all(res["checks"].values())
        sweep.append({
            "threshold": t,
            "metrics": rm,
            "checks": res["checks"],
            "all_checks_pass": all_ok,
            "actual_ranking": res["actual_ranking"],
        })
        print(
            f"{t:>6.2f} {rm['accuracy']:>5.0%} {rm['precision']:>5.0%} {rm['recall']:>5.0%} "
            f"{rm['f1']:>6.3f} {rm['fp']:>3} {rm['fn']:>3} "
            f"{len(res['hard_negative_violations']):>7} {'PASS' if all_ok else 'fail':>9}"
        )

    report = {
        "primary": primary,
        "expected_ranking_high_to_low": spec["expected_ranking_high_to_low"],
        "threshold_sweep": sweep,
    }
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved detailed results to {args.out}")


if __name__ == "__main__":
    main()
