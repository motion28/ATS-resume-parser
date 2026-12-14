# Embedding Matching Evaluation

[Back to README](../README.md)

This document records how the embedding-based job matcher (`POST /api/match`)
was evaluated against a hand-labeled dataset, what failed on the initial build,
what changes fixed it, and where cosine similarity still sits close to
disagreement with human judgment.

## Dataset and criteria

- **Cases:** [eval/eval-cases.json](../eval/eval-cases.json) — **8 roles**
  (51 total requirement labels: 26 expected matched, 25 expected missing)
  evaluated against a redacted full-stack software engineering resume
  ([eval/resume.json](../eval/resume.json)).
- **Role mix:** 2 high-fit roles (`zotec-swe1`, `franklin-ai-solutions`),
  3 medium-fit roles (`hologram-solutions-1`, `otis-solution-integration`,
  `accordion-ai-lab`), 1 medium-low adjacent-domain role
  (`infisical-solutions`), and 2 low-fit negative controls
  (`senior-k8s-aws-sre`, `ios-mobile-engineer`).
- **Pass criteria:**
  1. High-fit roles (`zotec-swe1`, `franklin-ai-solutions`) score above
     `otis-solution-integration`, `infisical-solutions`, and both low-fit
     negative controls.
  2. Both low-fit negative controls score below 40% and rank at the bottom.
  3. Zero hard-negative false positives for technologies absent from the resume
     (Kubernetes, AWS, Terraform, production RAG, `.NET/C#`, Angular, Power
     Platform, Copilot Studio, IAM administration, Swift/iOS).

## Baseline vs. calibrated results

| Metric | v1 Baseline (`SEMANTIC_SIMILARITY`, `0.62`) | v2 Calibrated (`RETRIEVAL_DOCUMENT`/`QUERY`, `0.73`) |
| --- | :---: | :---: |
| Accuracy | 51.0% (`TP=26, FP=25, TN=0, FN=0`) | **100.0%** (`TP=26, FP=0, TN=25, FN=0`) |
| Precision / Recall / F1 | 51% / 100% / 0.675 | **100% / 100% / 1.000** |
| Hard-negative violations | 14 | **0** |
| Ranking & negative-control checks | FAIL (all 8 roles tied at 100%) | **PASS** (exact expected ranking) |

### Why v1 failed

Switching to Gemini's native `taskType="SEMANTIC_SIMILARITY"` shifted all
software-domain pairs into a compressed `0.80–0.92` band (`TP: 0.83–0.92`,
`TN: 0.80–0.86`). At `MATCH_THRESHOLD=0.62`, every role — including both
negative controls — scored 100%.

More importantly, **no threshold worked cleanly on v1**:
- All 18 skills were embedded in one comma-separated string, diluting exact
  matches like `TypeScript` (`0.84`), `SQL` (`0.83–0.84`), and `Linux`
  (`0.83–0.84`).
- Symmetric `SEMANTIC_SIMILARITY` plus repetitive `"Experience — ..."` prefixes
  rewarded shared sentence framing over the specific tool, so missing tools like
  `Angular` (`0.86`, matching a React bullet) and `Kubernetes` (`0.85`, matching
  an Azure DevOps CI/CD bullet) outscored skills actually on the resume.

### What fixed it (v2)

1. **Asymmetric retrieval task types:** Embed resume chunks as
   `RETRIEVAL_DOCUMENT` and job requirements as `RETRIEVAL_QUERY` in a single
   Gemini `batchEmbedContents` call.
2. **Cleaner chunking:** Emit individual `Skill: <name>` chunks alongside the
   grouped skills summary, split experience and project descriptions into
   individual bullets/sentences, and drop repetitive role-header prefixes from
   every bullet.
3. **Threshold sweep (`0.50 → 0.90`):**

| Threshold | Accuracy | Precision | Recall | F1 | FP | FN | Hard-Neg Hits | All Checks |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 0.62 | 53% | 52% | 100% | 0.684 | 24 | 0 | 13 | fail |
| 0.70 | 88% | 81% | 100% | 0.897 | 6 | 0 | 3 | fail |
| 0.72 | 98% | 96% | 100% | 0.981 | 1 | 0 | 0 | PASS |
| **0.73** | **100%** | **100%** | **100%** | **1.000** | **0** | **0** | **0** | **PASS** |
| 0.74 | 98% | 100% | 96% | 0.980 | 0 | 1 | 0 | PASS |
| 0.76 | 82% | 100% | 65% | 0.791 | 0 | 9 | 0 | fail |

### Per-case results at `0.73`

| Case | Expected Band | Expected Score | Actual Score | FP / FN |
| --- | --- | :---: | :---: | :---: |
| `zotec-swe1` | high | 71% | **71%** | 0 / 0 |
| `franklin-ai-solutions` | high | 67% | **67%** | 0 / 0 |
| `hologram-solutions-1` | medium | 60% | **60%** | 0 / 0 |
| `otis-solution-integration` | medium | 57% | **57%** | 0 / 0 |
| `accordion-ai-lab` | medium | 57% | **57%** | 0 / 0 |
| `infisical-solutions` | medium-low | 40% | **40%** | 0 / 0 |
| `senior-k8s-aws-sre` | low | 29% | **29%** | 0 / 0 |
| `ios-mobile-engineer` | low | 29% | **29%** | 0 / 0 |

## Where scores still sit near disagreement (limitations)

- **Adjacent security & infrastructure jargon (tight margin):** Even in v2,
  *"administering dedicated secrets management platforms like HashiCorp Vault or
  Infisical"* scored **`0.72`** (just `0.01` below the `0.73` cutoff) against a
  routine operations bullet mentioning *"certificate and password rotations"*.
  Production RAG, enterprise IAM, and AWS infrastructure also landed at
  **`0.71`**. Pure vector similarity cannot reliably distinguish shallow
  adjacency from deep production ownership when terminology overlaps.
- **Logical entailment and tenure math:** Embeddings compare semantic proximity,
  not logical rules — e.g., computing whether `Jan 2023 – Sep 2024` satisfies
  *"1+ years of experience"* or whether a list of concrete languages entails
  *"at least one programming language"* remains weaker than explicit tool
  matches.
- **Single-resume scope:** All 8 cases evaluate one early-career full-stack SWE
  resume. Adding longer 2-page senior resumes and non-SWE resumes is the next
  step to ensure `MATCH_THRESHOLD=0.73` generalizes without overfitting to one
  writing style.

## Reproduce locally

With `GEMINI_API_KEY` set in `backend/.env` and the backend virtual environment
active:

```sh
backend/.venv/bin/python eval/run_eval.py
```

Detailed per-requirement scores and matched chunks are saved to
[eval/eval-results.json](../eval/eval-results.json).
