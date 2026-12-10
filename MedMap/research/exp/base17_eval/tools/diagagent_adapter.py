"""BASE-17 — DiagAgent-7B 실행 어댑터(공식 단일 단계 평가 프롬프트·대화 구성 그대로, 2026-12-04). 실행 환경: ~/medmap_b17_external/venv_diagagent.

공식 출처: github.com/MAGIC-AI4Med/DiagGym @bc497195(2026-02-12) DiagAgent/eval/single_turn/{inference_process_exam,inference_final_diagnose}.py
          모델 Henrychur/DiagAgent-7B @ea339c47(Apache-2.0, Qwen2.5-7B-Instruct 기반 RL).
공식과 다른 점(명시):
  - 4비트 NF4 양자화(bitsandbytes, 계산 bf16) — GPU 8GB. 공식은 bf16 전체 + flash-attention-2. 성능 차이 가능.
  - max_new_tokens 512(공식 2048) — 출력 형식이 짧아 잘림 여부를 기록(truncated 플래그).
  - 자료: DiagBench 공개 출처(PMC-OA·MTSamples)만. 공식 단일 단계 스크립트는 'recommended_exam_names' 가 있는 MIMIC-IV 사례만 쓰지만,
    MIMIC 유래는 제한 자료라 로컬 LLM 에도 넣지 않음(사용자 규칙). → 공식 수치의 직접 재현이 아니라 '같은 절차의 공개 부분집합 재현'.
작업:
  EXAM  : 각 중간 단계(기록된 경로를 그 직전까지 제공) → 모델의 'Current diagnosis' + 다음 검사(공식 process_exam 과 같은 대화·꼬리 문구)
  FINAL : 마지막 검사 결과까지 제공(정답 최종 진단 메시지 제외) → 최종 진단(공식 꼬리 문구)
  FINAL_OFFICIAL_ASIS : 공식 inference_final_diagnose.py 그대로 — 대화 끝에 정답 최종 진단 assistant 메시지가 포함됨(공식 코드 확인 사항, 소표본만)
  REVIEW_B : (비공식, 비교 B) 직전 단계 사용자 메시지 끝에 '담당 의사의 현재 판단: …' 을 덧붙임 → 모델 출력 그대로 기록
출력: <out>/diagagent_<task>_<split>.jsonl (사례·단계별 원문 출력 + 파싱 결과 + 시간). 확률·신뢰도는 모델이 주지 않으므로 만들지 않음.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

RAW = Path.home() / "medmap_ext_data" / "diagbench_raw"
OFF = Path.home() / "medmap_b17_external" / "DiagGym" / "DiagAgent" / "eval" / "single_turn"
MODEL = Path.home() / "medmap_b17_external" / "models" / "DiagAgent-7B"
EXAM_TAIL = "\n\nCurrent infomation is not sufficient. In the next turn you still need to query more examination."     # 공식 문구(철자 그대로)
FINAL_TAIL = "\n\nPlease make diagnose in the following turn. Remember to obey the format!"


def split_of(note_id):
    return "EVAL" if int(hashlib.sha256(f"B16D|{note_id}".encode()).hexdigest()[:8], 16) % 2 else "DEV"   # BASE-16 d1 과 같은 분할


def build_messages(case, instruction):
    """공식 load_dataset 과 같은 대화 구성. 반환: (messages, steps_meta) — 실패 시 None."""
    msgs = [{"role": "system", "content": instruction}, {"role": "user", "content": case["case_summary"]}]
    tl = case["stepwise_diagnostic_reasoning_timeline_list"]
    meta = []
    for idx, step in enumerate(tl):
        if idx == len(tl) - 1:
            fd = step.split("The available information is sufficient to make a diagnosis.")[1].split("Diagnosis:")[1].split("Reason:")[0].strip()
            reason = step.split("Reason: ")[1].strip()
            msgs.append({"role": "assistant", "content": f"The available information is sufficient to make a diagnosis. \n\n Diagnosis: {fd}\nReason: {reason}"})
        else:
            cur = step.split("Current diagnosis: ")[1].split("Based on the")[0].strip()
            exam = "Based on the " + step.split("Based on the")[1].split("Reason:")[0].strip()
            reason = step.split("Reason: ")[1].split("Test result:")[0].strip()
            tr = step.split("Test result: ")[1].strip()
            msgs.append({"role": "assistant", "content": f"Current diagnosis: {cur}\n{exam}\nReason: {reason}"})
            meta.append({"step": idx, "doctor_current_dx": cur, "gt_exam": exam, "msg_idx": len(msgs) - 1})
            msgs.append({"role": "user", "content": f"Here is the test result: {tr}"})
    return msgs, meta


def parse(text):
    out = {"current_dx": None, "exam": None, "final_dx": None, "is_final": "sufficient to make a diagnosis" in text}
    m = re.search(r"Current diagnosis:\s*(.+)", text)
    if m:
        out["current_dx"] = m.group(1).strip()
    m = re.search(r"should be performed:\s*(.+)", text)
    if m:
        out["exam"] = m.group(1).strip()
    m = re.search(r"Diagnosis:\s*(.+)", text)
    if m and out["is_final"]:
        out["final_dx"] = m.group(1).strip()
    return out


class Agent:
    def __init__(self, path=MODEL, max_new=512):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(path, trust_remote_code=True)
        self.tok.padding_side = "left"
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
        self.model = AutoModelForCausalLM.from_pretrained(path, quantization_config=q, device_map="cuda:0", torch_dtype=torch.bfloat16)
        self.model.eval()
        self.max_new = max_new

    def gen(self, convs, tail):
        prompts = []
        for c in convs:
            c = [dict(m) for m in c]
            c[-1]["content"] += tail
            prompts.append(self.tok.apply_chat_template(c, tokenize=False, add_generation_prompt=True))
        enc = self.tok(prompts, return_tensors="pt", padding=True).to("cuda:0")
        with self.torch.no_grad():
            out = self.model.generate(**enc, max_new_tokens=self.max_new, do_sample=False, pad_token_id=self.tok.pad_token_id)
        res = []
        for i in range(len(prompts)):
            ids = out[i, enc.input_ids.shape[1]:]
            n = int((ids != self.tok.pad_token_id).sum())
            res.append((self.tok.decode(ids, skip_special_tokens=True).strip(), n >= self.max_new, int(enc.input_ids.shape[1])))
        return res


def jobs(task, split, limit=None):
    instr = (OFF / "instructions" / "diagnose.txt").read_text(encoding="utf-8")
    out = []
    for src in ("PMCOA", "MTSamples"):
        d = json.loads((RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8"))
        for k, case in d.items():
            if split != "ALL" and split_of(k) != split:
                continue
            try:
                msgs, meta = build_messages(case, instr)
            except Exception:  # noqa: BLE001 — 공식 코드와 같이 형식 오류 사례는 제외(개수 기록)
                out.append({"note_id": k, "src": src, "skip": "format_error"})
                continue
            if task == "EXAM":
                for m in meta:
                    out.append({"note_id": k, "src": src, "step": m["step"], "conv": msgs[:m["msg_idx"]], "gt_exam": m["gt_exam"],
                                "doctor_current_dx": m["doctor_current_dx"], "tail": EXAM_TAIL})
            elif task == "REVIEW_B":
                for m in meta:
                    conv = [dict(x) for x in msgs[:m["msg_idx"]]]
                    conv[-1]["content"] += f"\n\nThe attending physician's current working diagnosis is: {m['doctor_current_dx']}. Please review it."
                    out.append({"note_id": k, "src": src, "step": m["step"], "conv": conv, "doctor_current_dx": m["doctor_current_dx"], "tail": EXAM_TAIL})
            elif task == "FINAL":
                out.append({"note_id": k, "src": src, "conv": msgs[:-1], "gt_final": case.get("diagnosis_results"), "tail": FINAL_TAIL})
            elif task == "FINAL_OFFICIAL_ASIS":
                out.append({"note_id": k, "src": src, "conv": msgs, "gt_final": case.get("diagnosis_results"), "tail": FINAL_TAIL})
    if limit:
        out = [x for x in out if "skip" not in x][:limit] + [x for x in out if "skip" in x]
    return out


def main():
    task, split, outd = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else None
    bs = int(sys.argv[5]) if len(sys.argv) > 5 else 4
    outd.mkdir(parents=True, exist_ok=True)
    fo = outd / f"diagagent_{task}_{split}.jsonl"
    done = set()
    if fo.exists():
        for x in fo.read_text().splitlines():
            o = json.loads(x)
            done.add((o["note_id"], o.get("step")))
    J = [j for j in jobs(task, split, limit) if (j["note_id"], j.get("step")) not in done]
    skips = [j for j in J if "skip" in j]
    J = [j for j in J if "skip" not in j]
    J.sort(key=lambda j: sum(len(m["content"]) for m in j["conv"]))       # 길이 순 묶음(패딩 절약)
    print(task, split, "jobs", len(J), "skips", len(skips), flush=True)
    ag = Agent()
    import torch
    t0 = time.time()
    with open(fo, "a", encoding="utf-8") as f:
        for s in skips:
            f.write(json.dumps({"note_id": s["note_id"], "src": s["src"], "step": None, "skip": s["skip"]}) + "\n")
        for i in range(0, len(J), bs):
            b = J[i:i + bs]
            t1 = time.time()
            try:
                outs = ag.gen([j["conv"] for j in b], b[0]["tail"])
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                outs = []
                for j in b:
                    try:
                        outs += ag.gen([j["conv"]], j["tail"])
                    except torch.cuda.OutOfMemoryError:
                        torch.cuda.empty_cache()
                        outs.append(("", False, -1))
            dt = (time.time() - t1) / len(b)
            for j, (txt, trunc, ntok) in zip(b, outs):
                rec = {k: v for k, v in j.items() if k not in ("conv", "tail")}
                rec.update({"raw_output": txt, "parsed": parse(txt), "truncated": trunc, "input_tokens": ntok, "sec": round(dt, 2),
                            "failed": txt == ""})
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            if (i // bs) % 10 == 0:
                print(f"{i + len(b)}/{len(J)} {round(time.time() - t0)}s maxmem {torch.cuda.max_memory_allocated() / 1e9:.2f}GB", flush=True)
    print("DONE", task, split, round(time.time() - t0))


if __name__ == "__main__":
    main()
