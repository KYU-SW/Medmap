# DiagAgent / BASE16 matched comparison: approved smoke scope

## Authorization and preservation

User approved new comparison code and a DEV-only 10-case smoke test, with other sessions' resources protected. Full DEV/EVAL inference is not authorized by this checkpoint. Existing BASE15–19 files, product files, environments, running jobs and results must remain unchanged. No training, network inference, package installation, sealed evaluation access or Research Guardian invocation.

## Stage 1: fixed-information replay, not active questioning

- Use the first 10 existing BASE16 DEV records, their saved MEDMAP trajectory through three additional questions, and their original initial information.
- Render the same observed evidence in English using existing public evidence metadata. Never include unasked evidence, the full patient evidence list, the reference diagnosis or the simulated physician judgment in the model prompt.
- Candidate labels come from the existing 49-class model metadata, not patient reference labels.
- DiagAgent uses the existing local checkpoint, 4-bit inference and deterministic generation, batch size 1. Record these adaptations; this is not an unchanged official benchmark reproduction.
- Save input hashes, prompt hashes, the candidate list, sampling/decoding settings, output, parsing failures, truncation and runtime. Failures remain in the denominator. No fuzzy diagnosis matching adjusted after seeing answers.
- Compare saved MedMap output and DiagAgent output at the same information point only. This replay is selected by MEDMAP and cannot establish question-selection superiority or independent clinical performance.
- BASD has not yet been replayed on these exact trajectories; historical active BASD results must not be labeled identical-information results.

## Stage 2: requirements before full comparison

Full comparison needs separate approval after smoke findings and runtime estimation. Freeze a common patient environment, answer representation, allowed actions, stop accounting, diagnosis labels and scoring. Evaluate fixed-information replay separately from active question selection. Physician-hypothesis access is a separate factor. Calibrate thresholds on DEV only; report actual false alerts and fixed alert budgets on EVAL. DiagAgent does not natively emit comparable disease probabilities; do not invent them. A proposed common confidence score requires documented validation before using it for threshold-based claims.

## Resource limits

- Offline existing local environment; BLAS/OpenMP/PyTorch CPU threads 1; one GPU process; batch 1.
- Wait for zero GPU compute processes, GPU utilization <=30%, GPU memory <=60%, system RAM <=55%, and default load threshold, for two checks 60 seconds apart.
- Shared existing launch lock and 85% system RAM guard; lower-priority scheduling. GPU allocator fraction <=0.78 on the 8GB GPU. This allocator limit is not a guarantee of total process VRAM; inspect runtime peak and failures.
- Background execution with separate launch/wait/job logs. Never stop or reprioritize another session's processes.

## Acceptance

Ten unique DEV cases; no reference-label or future-evidence prompt leakage; valid question/answer alignment; deterministic strict output mapping; complete failure accounting; observed runtime and memory. Passing smoke is an engineering check, not a performance result suitable for a poster.
