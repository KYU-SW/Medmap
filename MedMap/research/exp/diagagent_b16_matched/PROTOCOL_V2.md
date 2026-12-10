# Common patient environment adapter — DEV10 engineering check

## Scope and authorization

User approved completing a common evaluation adapter and checking the same first ten BASE16 DEV cases. No EVAL, full DEV, new training, external API, package changes, existing result overwrite or interference with another job. New files and outputs stay in this experiment directory. The earlier numeric and native replays remain unchanged.

## Frozen environment contract

- Initial age, sex and initial positive binary symptom are observed. Physician H is withheld from DiagAgent in this check. Reference diagnosis and unasked answers are environment/scorer-only.
- Allowed actions: binary DDXPlus evidence questions supported by the existing STEP16B likelihood question table and existing catalog exclusions E_134/E_152. The list is fixed before inference; already answered questions cannot yield another observation.
- Synthetic DDXPlus closed-world binary answers ONLY: an allowed binary evidence present in the saved patient's evidence set yields Yes; absent yields No. This convention is not applicable to missing clinical records. No numeric laboratory values or unavailable test results are fabricated.
- At most three request attempts after the initial symptom. Every request consumes one attempt, including unsupported, ambiguous, malformed or duplicate requests. Report successful answers and attempts separately. A diagnosis-only final response stops questioning without consuming an attempt.
- The model sees the same permitted question IDs/names. Only explicit single IDs or exact normalized question labels can be resolved; no fuzzy mapping of arbitrary test names.
- A single terminal period on an otherwise isolated question ID is treated as sentence punctuation. Mixed text, brackets and multiple IDs remain invalid. This is action-format normalization, not a medical synonym mapping.
- A single ID followed by `: exact question`, `(exact question).`, or `. exact question` is accepted only when the entire accompanying question matches that ID's official English label after whitespace/case normalization. Mismatched ID/label pairs and additional procedures remain invalid. Earlier strict-grammar records are preserved and are not retroactively rescored as if answers had been provided.
- After three attempts, one final diagnostic generation may be requested with the same observed evidence. This generation yields no new patient information and is not counted as a patient question. If the model still requests more information, preserve PROVISIONAL/ABSTAIN instead of forcing a final label.
- A blank/ambiguous diagnosis header is not a valid early stop. A mixed diagnosis-and-investigation response is provisional. Requests emitted during the diagnostic-only probe are recorded as over-budget violations and never answered; report these separately from the three processed attempts.

## Diagnosis and output contract

- Preserve FINAL (`Diagnosis`), PROVISIONAL (`Current diagnosis`) and ABSTAIN/missing diagnosis independently of mapping success.
- Mapping is fixed whitespace/case normalization against the common 49 labels. No gold-guided synonyms, arbitrary substring extraction, external LLM grading or post-hoc prompt tuning.
- Keep UNMAPPED output distinct from a wrong exact candidate label. Save raw output and errors. Report diagnosis coverage and strict failure-inclusive reference matches; do not call unmapped prose a clinical error.
- No disease probabilities or confidence values are invented. Fixed-false-alert or fixed-alert-budget superiority cannot be claimed until a defensible common scoring contract is implemented and checked on DEV.

## Interpretation and future comparators

This is a benchmark-adapted DiagAgent policy, not the official paper protocol. Same patients and budgets do not imply same acquired evidence when policies choose different questions. Active-policy comparisons and fixed-information replays are separate. Historical BASE16 three-successful-question results cannot be substituted for this three-attempt condition.

BASD/MedMap policy adapters must use this same environment/action contract before an active three-way comparison. Restricting BASD to a binary action subset is an explicit adaptation, not its unchanged published behavior. Physician-hypothesis availability must be controlled as a separate factor. Neither comparator is declared tested by the DiagAgent smoke.

## Execution and resources

Entry point: `active_smoke.py --prepare-only` then `--run-gpu`, outputs `active_smoke_v5_actiongrammar/`. The preparation-only pre-review identity in `active_smoke_v2/`, failed runs in `active_smoke_v2_reviewed/` and `active_smoke_v3_memfix/`, and completed strict-grammar run in `active_smoke_v4_allocator/` are preserved. V4 has hash-verified source snapshots. V5 changes the action parser only, not model prompts or decoding. Batch 1, CPU/BLAS threads 1, 4-bit existing local weights, offline, deterministic decoding, max 512 generated tokens. Wait for two resource checks 60 seconds apart (no GPU compute jobs, <=30% GPU utilization, <=60% prelaunch VRAM, <=55% RAM, load <=7.2 on 12 CPUs), shared launch lock, nice 10, RAM guard 85%, GPU allocator fraction 0.78. Per-generation CUDA tensors and unused allocator blocks are released before the next call; stop at the first OOM rather than cascading through remaining cases. Process-local `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` is retained (record the actual inherited/default value); no system configuration or GPU cap is changed. V4 completed all ten cases without OOM after this allocator change, but this alone does not establish the exact cause of the previous OOMs. If OOM recurs, stop GPU retries and report incomplete validation. Model work runs in background with separate logs. A full run requires a separate runtime/condition review after this check.
