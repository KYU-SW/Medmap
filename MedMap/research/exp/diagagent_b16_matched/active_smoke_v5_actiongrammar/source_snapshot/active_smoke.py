#!/usr/bin/env python3
"""DEV10-only adapted active policy; never read EVAL or invent test results."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import sys
import time

import common_env as env
import smoke_replay as base

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "active_smoke_v5_actiongrammar"
OFFICIAL = Path.home() / "medmap_b17_external/DiagGym/DiagAgent/eval/single_turn/instructions/diagnose.txt"
MAX_NEW = 512
BUDGET = 3


def canonical_hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def build_messages(observed: dict, classes: list[str], metadata: dict,
                   allowed: set[str], instruction: str, final: bool) -> list[dict]:
    """Accept public observations only; no private case object is accessible here."""
    used = {observed["initial"]["code"]}
    used.update(x["code"] for x in observed["history"] if x["status"] == "ANSWERED")
    registry = "\n".join(f"{q}: {metadata[q]['question_en']}"
                         for q in sorted(allowed, key=lambda q: int(q[2:])) if q not in used)
    contract = (
        "\n\nBenchmark interaction contract (adapted policy): Only request one of the "
        "available binary questions below. In the investigation field write exactly one "
        "question ID such as E_123. Never request an unlisted laboratory test. Failed, "
        "unavailable and duplicate requests consume an attempt. Do not infer an unavailable "
        "result. Use one exact candidate diagnosis name in Diagnosis or Current diagnosis, "
        "or UNKNOWN if you cannot identify one. A provisional diagnosis is not final."
    )
    task = ("No request attempts remain. Do not ask another question. Report your diagnosis "
            "with its appropriate final/provisional status, or UNKNOWN if insufficient.") if final else (
            "Review the observed information and either give a final diagnosis if justified "
            "or request one available question ID using the response format.")
    public = {k: observed[k] for k in ("age", "sex", "initial", "history", "remaining")}
    return [{"role": "system", "content": instruction + contract},
            {"role": "user", "content": "Observed information:\n" + json.dumps(public, ensure_ascii=False)
             + "\nCandidate diagnoses:\n" + "\n".join(classes)
             + "\nAvailable questions:\n" + registry + "\n\n" + task}]


def extract_request(raw: str) -> str:
    fields = re.findall(r"should be performed:[ \t]*([^\r\n]*)", raw, re.I)
    return fields[0].strip() if len(fields) == 1 else ""


def interpret_response(raw: str, classes: list[str], truncated: bool) -> tuple:
    request_present = bool(re.search(r"should be performed:", raw, re.I))
    final_fields = re.findall(r"^[ \t]*Diagnosis:[ \t]*([^\r\n]*)", raw, re.I | re.M)
    parsed = env.parse_diagnosis(raw, classes) if not truncated else {
        "state": "ABSTAIN", "mapping_status": "MISSING", "field_text": None, "diagnosis": None}
    # A simultaneous investigation request is not a completed diagnosis.
    if request_present and parsed["state"] == "FINAL":
        parsed = dict(parsed, state="PROVISIONAL")
    final_only = (not truncated and not request_present and len(final_fields) == 1
                  and bool(final_fields[0].strip()) and parsed["field_text"] is not None)
    return parsed, request_present, extract_request(raw), final_only


def generate_response(model: object, tokenizer: object, torch: object, prompt: str) -> dict:
    """Return CPU-only data; release per-call CUDA tensors before the next prefill."""
    encoded = generated = tokens = None
    start = time.monotonic()
    try:
        encoded = tokenizer(prompt, return_tensors="pt").to("cuda:0")
        torch.cuda.reset_peak_memory_stats(0)
        with torch.no_grad():
            generated = model.generate(**encoded, max_new_tokens=MAX_NEW, do_sample=False,
                                       pad_token_id=tokenizer.eos_token_id)
        tokens = generated[0, encoded.input_ids.shape[1]:]
        return {"raw": tokenizer.decode(tokens, skip_special_tokens=True).strip(),
                "input_tokens": int(encoded.input_ids.shape[1]),
                "truncated": len(tokens) >= MAX_NEW and int(tokens[-1]) != tokenizer.eos_token_id,
                "seconds": time.monotonic() - start,
                "peak_torch_allocated_bytes": int(torch.cuda.max_memory_allocated(0))}
    finally:
        del encoded, generated, tokens
        torch.cuda.empty_cache()


def prepare() -> tuple:
    cases, classes = env.load_dev10()
    metadata, allowed = env.load_evidence()
    instruction = OFFICIAL.read_text(encoding="utf-8")
    sources = (Path(__file__), Path(env.__file__), Path(base.__file__), OFFICIAL,
               env.DEV, env.PRED, env.PREPARED, env.EVIDENCE, env.NPZ, ROOT / "PROTOCOL_V2.md")
    identity = {
        "inputs_and_code_sha256": {str(p): base.digest(p) for p in sources},
        "model": base.model_identity(), "classes": classes,
        "allowed_ids": sorted(allowed, key=lambda q: int(q[2:])),
        "case_indices": [c["i"] for c in cases], "hypothesis_access": "withheld",
        "budget": BUDGET, "budget_unit": "request attempts, including failures",
        "decoding": {"max_new_tokens": MAX_NEW, "do_sample": False, "batch": 1,
                     "quantization": "nf4_double_bfloat16", "gpu_fraction": 0.78},
        "python": sys.version,
        "cuda_allocator_config": os.environ.get("PYTORCH_CUDA_ALLOC_CONF"),
        "packages": {n: importlib.metadata.version(n) for n in
                     ("torch", "transformers", "bitsandbytes", "accelerate", "numpy")},
        "status": "adapted DiagAgent DEV10 engineering check; comparators not run",
    }
    # Guard the prompt boundary structurally, independent of any disease-name occurrence.
    first = env.SyntheticEnvironment(cases[0], metadata, allowed, BUDGET)
    obs = first.observe()
    prompt = build_messages(obs, classes, metadata, allowed, instruction, False)
    poisoned = dict(obs, truth="TRUTH_SENTINEL", H="H_SENTINEL", _evidence_codes=["FUTURE_SENTINEL"])
    if prompt != build_messages(poisoned, classes, metadata, allowed, instruction, False):
        raise ValueError("Private fields crossed the prompt boundary")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "identity.json"
    if target.exists():
        if json.loads(target.read_text()) != identity:
            raise ValueError("Identity changed: do not mix or overwrite existing outputs")
    else:
        base.write_json(target, identity)
    return cases, classes, metadata, allowed, instruction, identity


def summarize(records: dict, identity: dict) -> dict:
    values = list(records.values())
    requests = [turn["environment"] for r in values for turn in r["turns"] if "environment" in turn]
    return {
        "status": "complete_dev10" if set(records) == set(range(10)) else "incomplete",
        "n_expected": 10, "n_records": len(values),
        "case_status": dict(Counter(r["status"] for r in values)),
        "diagnosis_states": dict(Counter(r["diagnosis"]["state"] for r in values)),
        "mapping_states": dict(Counter(r["diagnosis"]["mapping_status"] for r in values)),
        "request_status": dict(Counter(r["status"] for r in requests)),
        "n_request_attempts": len(requests),
        "n_answered_requests": sum(x["status"] == "ANSWERED" for x in requests),
        "n_over_budget_requests_on_final_probe": sum(
            t["final_probe"] and t["request_present"] for r in values for t in r["turns"]),
        "n_truncated_generations": sum(t["truncated"] for r in values for t in r["turns"]),
        "n_final_exact_reference_matches": sum(r["final_exact_reference_match"] for r in values),
        "n_provisional_exact_reference_matches": sum(r["provisional_exact_reference_match"] for r in values),
        "generation_seconds": sum(t["seconds"] for r in values for t in r["turns"]),
        "comparators": "BASD/MedMap common-environment policy adapters not yet run",
        "interpretation": "engineering DEV10 check; not comparative or clinical accuracy",
        "runtime_identity_sha256": canonical_hash(identity), "identity": identity,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare-only", action="store_true")
    group.add_argument("--run-gpu", action="store_true")
    args = parser.parse_args()
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                      HF_HOME=str(OUT / "hf_cache"), XDG_CACHE_HOME=str(OUT / "cache"))
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    cases, classes, metadata, allowed, instruction, identity = prepare()
    identity_hash = canonical_hash(identity)
    if args.prepare_only:
        print(json.dumps({"cases": len(cases), "allowed_questions": len(allowed), "status": "prepared"}), flush=True)
        return
    records_path = OUT / "records.jsonl"
    records = {}
    if records_path.exists():
        for line in records_path.read_text().splitlines():
            r = json.loads(line)
            if r["i"] in records or r["runtime_identity_sha256"] != identity_hash:
                raise ValueError("Duplicate or incompatible resume record")
            records[r["i"]] = r
    if not set(records).issubset(set(range(10))):
        raise ValueError("Unexpected case index")
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.cuda.set_per_process_memory_fraction(0.78, 0)
    tokenizer = AutoTokenizer.from_pretrained(base.MODEL, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        base.MODEL, local_files_only=True, trust_remote_code=False,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                              bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True),
        device_map={"": 0}, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True)
    model.eval()
    torch.cuda.empty_cache()
    with records_path.open("a") as output:
        for case in cases:
            if case["i"] in records:
                continue
            patient = env.SyntheticEnvironment(case, metadata, allowed, BUDGET)
            record = {"i": case["i"], "truth": case["truth"], "turns": [], "status": "ok",
                      "runtime_identity_sha256": identity_hash}
            diagnosis = {"state": "ABSTAIN", "mapping_status": "MISSING", "field_text": None, "diagnosis": None}
            try:
                for generation in range(BUDGET + 1):
                    observed = patient.observe()
                    final = patient.remaining == 0
                    prompt = tokenizer.apply_chat_template(
                        build_messages(observed, classes, metadata, allowed, instruction, final),
                        tokenize=False, add_generation_prompt=True)
                    generated_data = generate_response(model, tokenizer, torch, prompt)
                    raw, truncated = generated_data["raw"], generated_data["truncated"]
                    diagnosis, request_present, requested_action, final_only = interpret_response(raw, classes, truncated)
                    turn = {"generation": generation, "final_probe": final,
                            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                            "observation_sha256": canonical_hash(observed), "input_tokens": generated_data["input_tokens"],
                            "raw": raw, "diagnosis": diagnosis, "truncated": truncated,
                            "request_present": request_present, "requested_action": requested_action,
                            "over_budget_request": final and request_present,
                            "seconds": generated_data["seconds"],
                            "peak_torch_allocated_bytes": generated_data["peak_torch_allocated_bytes"]}
                    record["turns"].append(turn)
                    if final or final_only:
                        break
                    turn["environment"] = patient.request(requested_action if not truncated else "")
                record["diagnosis"] = diagnosis
            except Exception as error:
                record.update(status="error", error=f"{type(error).__name__}: {error}")
                record["fatal_oom"] = isinstance(error, torch.cuda.OutOfMemoryError)
                record["diagnosis"] = {"state": "ABSTAIN", "mapping_status": "MISSING", "field_text": None, "diagnosis": None}
            # Exception tracebacks are out of scope here; do not retain failed allocations.
            torch.cuda.empty_cache()
            record["final_exact_reference_match"] = (
                record["status"] == "ok" and record["diagnosis"]["state"] == "FINAL"
                and record["diagnosis"]["diagnosis"] == case["truth"])
            record["provisional_exact_reference_match"] = (
                record["status"] == "ok" and record["diagnosis"]["state"] == "PROVISIONAL"
                and record["diagnosis"]["diagnosis"] == case["truth"])
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
            output.flush()
            os.fsync(output.fileno())
            records[case["i"]] = record
            print(json.dumps({"case": case["i"], "status": record["status"],
                              "state": record["diagnosis"]["state"], "requests": len(patient.observe()["history"])}), flush=True)
            if record.get("fatal_oom"):
                print("STOP_AFTER_OOM: remaining cases not run; GPU cap unchanged", flush=True)
                break
    summary = summarize(records, identity)
    base.write_json(OUT / "summary.json", summary)
    print(json.dumps({k: v for k, v in summary.items() if k != "identity"}), flush=True)


if __name__ == "__main__":
    main()
