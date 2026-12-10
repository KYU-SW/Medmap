#!/usr/bin/env python3
"""Native-format DEV10 fixed-information replay, separate from the numeric smoke."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import time
import smoke_replay as base

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'native_smoke'
OFFICIAL = Path.home() / 'medmap_b17_external/DiagGym/DiagAgent/eval/single_turn/instructions/diagnose.txt'
PREPARED = ROOT / 'smoke/prepared.json'
TAIL = '\n\nPlease make diagnose in the following turn. Remember to obey the format!'


def normalize(value):
    return ' '.join(value.split()).casefold()


def messages(job, classes, instruction):
    facts = [f"Age: {job['age']}; sex: {job['sex']}.",
             f"Initial symptom question: {job['initial']['question']} Answer: Yes."]
    facts += [f"Question: {q['question']} Answer: {q['answer']}." for q in job['questions']]
    # Explicit allowlist: never insert H, truth, MedMap output, or future evidence.
    user = '\n'.join(facts) + '\n\nCandidate diagnoses:\n' + '\n'.join(classes) + TAIL
    return [{'role': 'system', 'content': instruction}, {'role': 'user', 'content': user}]


def parse(raw, classes, truncated):
    fields = re.findall(r'^\s*(Diagnosis|Current diagnosis):\s*(.*?)\s*$', raw, re.I | re.M)
    finals = [v for k, v in fields if k.casefold() == 'diagnosis']
    currents = [v for k, v in fields if k.casefold() == 'current diagnosis']
    selected = finals if finals else currents
    text = selected[0] if len(selected) == 1 else None
    mapping = {normalize(c): c for c in classes}
    if len(mapping) != 49:
        raise ValueError('Duplicate diagnosis after normalization')
    label = mapping.get(normalize(text)) if text is not None else None
    status = 'truncated' if truncated else ('ambiguous_or_missing_field' if text is None else ('ok' if label else 'unmatched'))
    return {'field': ('Diagnosis' if finals else 'Current diagnosis') if text is not None else None,
            'field_text': text, 'diagnosis': label if not truncated else None, 'status': status}


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare-only', action='store_true')
    mode.add_argument('--run-gpu', action='store_true')
    args = ap.parse_args()
    for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        os.environ[name] = '1'
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', PYTHONDONTWRITEBYTECODE='1',
                      HF_HOME=str(OUT / 'hf_cache'), XDG_CACHE_HOME=str(OUT / 'cache'))
    classes, jobs = base.prepare()
    prepared = json.loads(PREPARED.read_text(encoding='utf-8'))
    if prepared['classes'] != classes or prepared['cases'] != jobs or prepared['identity']['inputs_sha256'] != base.inputs():
        raise ValueError('Original prepared DEV10 data or input hashes changed')
    instruction = OFFICIAL.read_text(encoding='utf-8')
    model_id = base.model_identity()
    if prepared['identity']['model'] != model_id:
        raise ValueError('Local model identity changed')
    identity = {'source_prepared_sha256': base.digest(PREPARED), 'official_instruction_sha256': base.digest(OFFICIAL),
                'native_code_sha256': base.digest(Path(__file__)), 'base_code_sha256': base.digest(Path(base.__file__)),
                'input_sha256': base.inputs(), 'model': model_id,
                'decoding': {'prompt_version': 'native_final_q3_v1', 'max_new_tokens': 512, 'do_sample': False,
                             'batch_size': 1, 'quantization': 'nf4_double_bfloat16', 'gpu_memory_fraction': 0.78},
                'scope': 'DEV10 fixed-information replay; H withheld; BASD matched replay not run'}
    ident_hash = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    OUT.mkdir(parents=True, exist_ok=True)
    identity_path = OUT / 'identity.json'
    if identity_path.exists():
        if json.loads(identity_path.read_text(encoding='utf-8')) != identity:
            raise ValueError('Runtime identity changed; cannot resume')
    else:
        base.write_json(identity_path, identity)
    for job in jobs:
        msg = messages(job, classes, instruction)
        # Check exact structural allowlist independent of candidate names containing truth/H.
        assert len(job['questions']) == 3 and msg[-1]['content'].endswith(TAIL)
        assert len(msg) == 2 and msg[0]['content'] == instruction
    if args.prepare_only:
        print(json.dumps({'status': 'PREPARED', 'cases': len(jobs), 'classes': len(classes),
                          'identity_sha256': ident_hash, 'output': str(OUT)}))
        return
    record_path = OUT / 'records.jsonl'
    done = {}
    if record_path.exists():
        for line in record_path.read_text(encoding='utf-8').splitlines():
            item = json.loads(line)
            if item['i'] in done or item.get('runtime_identity_sha256') != ident_hash:
                raise ValueError('Duplicate or mismatched resume record')
            done[item['i']] = item
    if not set(done).issubset(set(range(10))):
        raise ValueError('Unexpected record index')
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.cuda.set_per_process_memory_fraction(0.78, 0)
    tok = AutoTokenizer.from_pretrained(base.MODEL, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(base.MODEL, local_files_only=True, trust_remote_code=False,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True),
        device_map={'': 0}, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True)
    model.eval()
    with record_path.open('a', encoding='utf-8') as out:
        for job in jobs:
            if job['i'] in done:
                continue
            started = time.monotonic()
            rec = {'i': job['i'], 'H': job['H'], 'truth': job['truth'], 'medmap_top1': job['medmap_top1'],
                   'runtime_identity_sha256': ident_hash}
            try:
                prompt = tok.apply_chat_template(messages(job, classes, instruction), tokenize=False, add_generation_prompt=True)
                rec['prompt_sha256'] = hashlib.sha256(prompt.encode('utf-8')).hexdigest()
                enc = tok(prompt, return_tensors='pt').to('cuda:0')
                rec['input_tokens'] = int(enc.input_ids.shape[1])
                torch.cuda.reset_peak_memory_stats(0)
                with torch.no_grad():
                    generated = model.generate(**enc, max_new_tokens=512, do_sample=False, pad_token_id=tok.eos_token_id)
                ids = generated[0, enc.input_ids.shape[1]:]
                raw = tok.decode(ids, skip_special_tokens=True).strip()
                truncated = len(ids) >= 512 and int(ids[-1]) != tok.eos_token_id
                rec.update(raw=raw, tokens=len(ids), truncated=truncated)
                rec.update(parse(raw, classes, truncated))
                rec['correct'] = rec['status'] == 'ok' and rec['diagnosis'] == job['truth']
            except Exception as exc:
                rec.update(status='error', error=f'{type(exc).__name__}: {exc}', diagnosis=None, correct=False)
            rec['peak_gpu_bytes'] = int(torch.cuda.max_memory_allocated(0))
            rec['seconds'] = round(time.monotonic() - started, 3)
            out.write(json.dumps(rec, ensure_ascii=False) + '\n')
            out.flush()
            os.fsync(out.fileno())
            done[job['i']] = rec
    summary = {'status': 'done10' if set(done) == set(range(10)) else 'incomplete', 'n_expected': 10,
               'n_records': len(done), 'n_valid': sum(x['status'] == 'ok' for x in done.values()),
               'n_failures': sum(x['status'] != 'ok' for x in done.values()),
               'diagagent_correct_failure_inclusive': sum(x['correct'] for x in done.values()),
               'medmap_correct': sum(x['medmap_top1'] == x['truth'] for x in jobs),
               'basd': 'matched-information replay not run', 'identity': identity, 'runtime_identity_sha256': ident_hash}
    base.write_json(OUT / 'summary.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'identity'}))


if __name__ == '__main__':
    main()
