# DEV10 fixed-information replay

Uses the first ten existing BASE16 DEV cases and their saved MEDMAP q3 trajectory. The model sees age, sex, initial evidence and the same three recorded questions/answers, expressed with `release_evidences.json` English question labels. The saved H and truth are excluded from prompts. This is an information replay, not a comparison of question selection. No matched-information BASD replay has been run or verified.

`--prepare-only` checks alignment and writes `smoke/prepared.json`; no model is loaded. `--run-gpu` loads only the local 4-bit model, batch 1, one CPU thread, at most 512 generated tokens, CUDA process fraction 0.78. The user has approved the DEV10 smoke; GPU execution remains subject to resource preflight. Output must be exactly one two-digit code 01–49; invalid or truncated output is recorded as failure. It is not a constrained decoder; no probabilities are manufactured. The summary counts failures in the denominator and includes MedMap top-1 and truth counts. Each completed record is flushed for resumption; changed provenance prevents resumption.

Inputs: BASE16 DEV set and phase 1 predictions, DDXPlus evidence metadata, STEP16B class order NPZ. Model config/index/tokenizer files and all input files are SHA256 hashed; shard size and mtime are recorded but shard contents are not hashed. Outputs stay under this directory. Existing results are not modified.

```bash
cd ~/medmap-worktrees/main-ai
PYTHONDONTWRITEBYTECODE=1 ~/medmap_b17_external/venv_diagagent/bin/python exp/diagagent_b16_matched/smoke_replay.py --prepare-only
# Approved DEV10 only: background launch with shared resource wait and RAM guard:
nohup bash exp/diagagent_b16_matched/launch_smoke.sh > /dev/null 2>&1 &
```

These synthetic DEV10 counts are exploratory and must not be interpreted as clinical performance. Records include prompt SHA256, input tokens, and peak allocated GPU bytes; runtime identity includes the code hash and decoding settings.

The replay questions were selected using MEDMAP's physician-hypothesis-aware policy. Withholding the hypothesis text from DiagAgent does not make question selection hypothesis-independent. This is a selected-trajectory engineering smoke only. Launch logs under `logs/` identify waiting, the actual job PID, RAM-guard intervention, and the final return code; model-loading failures may occur before case records are written.
