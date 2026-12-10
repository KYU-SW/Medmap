#!/usr/bin/env python3
"""DEV10 fixed-information replay; no model is loaded in --prepare-only."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
PRED = PROJECT / 'exp/base16_eval/outputs/b16/pred_DEV_P1.jsonl'
CASES = PROJECT / 'exp/base16_eval/outputs/b16/set_DEV.csv'
EVIDENCE = Path.home() / 'medmap_b11_external/data/release_evidences.json'
CLASSES = Path.home() / 'medmap/exp/step16b_next_information_validation/ig_table_step16b_train.npz'
MODEL = Path.home() / 'medmap_b17_external/models/DiagAgent-7B'
OUT = ROOT / 'smoke'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def inputs():
    return {str(p): digest(p) for p in (PRED, CASES, EVIDENCE, CLASSES)}


def model_identity():
    names = ('config.json', 'generation_config.json', 'model.safetensors.index.json',
             'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', 'added_tokens.json', 'vocab.json')
    files = {n: digest(MODEL / n) for n in names if (MODEL / n).is_file()}
    shards = {p.name: {'size': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns}
              for p in sorted(MODEL.glob('*.safetensors'))}
    if not shards or 'config.json' not in files or 'tokenizer.json' not in files:
        raise ValueError('Incomplete local model metadata or shards')
    return {'metadata_sha256': files, 'shards_stat_only': shards,
            'note': 'Shard bytes are not hashed; size and mtime do not prove contents.'}


def prepare():
    import numpy as np
    with np.load(CLASSES, allow_pickle=True) as data:
        classes = [str(x) for x in data['__classes__']]
    if len(classes) != 49 or len(set(classes)) != 49:
        raise ValueError('Expected exactly 49 unique class labels')
    evidence = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    with CASES.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))[:10]
    pred = {}
    with PRED.open(encoding='utf-8') as f:
        for line in f:
            rec = json.loads(line)
            if rec['i'] < 10:
                if rec['i'] in pred:
                    raise ValueError('Duplicate DEV case index')
                pred[rec['i']] = rec
    if len(rows) != 10 or set(pred) != set(range(10)):
        raise ValueError('Expected exactly the first 10 DEV cases and predictions')
    jobs = []
    for i, row in enumerate(rows):
        rec = pred[i]
        if row['PATHOLOGY'] != rec['truth'] or classes[rec['Hi']] != rec['H'] or classes[rec['ti']] != rec['truth']:
            raise ValueError(f'DEV alignment/class mismatch for case {i}')
        init = row['INITIAL_EVIDENCE']
        if evidence[init]['data_type'] != 'B':
            raise ValueError(f'Initial evidence is not binary for case {i}')
        initial_question = evidence[init]['question_en']
        steps = rec['MEDMAP']
        if len(steps) < 4:
            raise ValueError(f'Insufficient saved questions for case {i}')
        questions = []
        for step in steps[:3]:
            code, answer = step['e'], step['y']
            meta = evidence[code]
            if meta['data_type'] != 'B' or answer not in (0, 1):
                raise ValueError(f'Unsupported question for case {i}: {code}')
            questions.append({'code': code, 'question': meta['question_en'], 'answer': 'Yes' if answer else 'No'})
        codes = [init] + [q['code'] for q in questions]
        if len(set(codes)) != len(codes):
            raise ValueError(f'Duplicate question for case {i}')
        medmap_index = steps[3]['top5'][0]
        jobs.append({'i': i, 'age': int(row['AGE']), 'sex': row['SEX'],
                     'initial': {'code': init, 'question': initial_question, 'answer': 'Yes'},
                     'questions': questions, 'H': rec['H'], 'truth': rec['truth'],
                     'medmap_top1': classes[medmap_index], 'medmap_top1_index': medmap_index})
    return classes, jobs


def prompt_for(job, classes):
    # Explicit allowlist: H and truth never enter model messages.
    facts = [f"Age: {job['age']}; sex: {job['sex']}.",
             f"Initial symptom question: {job['initial']['question']} Answer: Yes."]
    facts += [f"Question: {q['question']} Answer: {q['answer']}." for q in job['questions']]
    options = '\n'.join(f'{i + 1:02d}: {name}' for i, name in enumerate(classes))
    return [{'role': 'system', 'content': 'Select the single most likely diagnosis using only the supplied patient information. Reply with exactly one two-digit option number and nothing else.'},
            {'role': 'user', 'content': '\n'.join(facts) + '\n\nCandidate diagnoses:\n' + options}]


def write_json(path, obj):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare-only', action='store_true')
    mode.add_argument('--run-gpu', action='store_true')
    args = ap.parse_args()
    for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        os.environ[name] = '1'
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['HF_HOME'] = str(ROOT / 'hf_cache')
    os.environ['XDG_CACHE_HOME'] = str(ROOT / 'cache')
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    OUT.mkdir(parents=True, exist_ok=True)
    classes, jobs = prepare()
    identity = {'inputs_sha256': inputs(), 'model': model_identity(), 'policy': 'MEDMAP', 'q': 3,
                'protocol': 'fixed-information replay; H withheld; no question-selection comparison',
                'basd': 'matched-information replay not run or verified'}
    prepared = {'identity': identity, 'classes': classes, 'cases': jobs}
    prepared_path = OUT / 'prepared.json'
    if prepared_path.exists():
        if json.loads(prepared_path.read_text(encoding='utf-8')) != prepared:
            raise ValueError('Prepared data or provenance changed; use a fresh output directory after review')
    else:
        write_json(prepared_path, prepared)
    if args.prepare_only:
        print(json.dumps({'status': 'PREPARED', 'cases': len(jobs), 'classes': len(classes), 'output': str(prepared_path)}))
        return
    runtime_identity = {'identity': identity, 'code_sha256': digest(Path(__file__)),
                        'decoding': {'prompt_version': 'dev10_q3_v1', 'max_new_tokens': 512,
                                     'do_sample': False, 'batch_size': 1, 'output_format': 'exact_01_to_49'}}
    runtime_hash = hashlib.sha256(json.dumps(runtime_identity, sort_keys=True).encode()).hexdigest()
    records_path = OUT / 'records.jsonl'
    done = {}
    if records_path.exists():
        for line in records_path.read_text(encoding='utf-8').splitlines():
            item = json.loads(line)
            if item['i'] in done or item.get('runtime_identity_sha256') != runtime_hash:
                raise ValueError('Resume record duplicate or provenance mismatch')
            done[item['i']] = item
    if not set(done).issubset(set(range(10))):
        raise ValueError('Unexpected record index')
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.cuda.set_per_process_memory_fraction(0.78, 0)
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True),
        device_map={'': 0}, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True)
    model.eval()
    with records_path.open('a', encoding='utf-8') as out:
        for job in jobs:
            if job['i'] in done:
                continue
            start = time.monotonic()
            record = {'i': job['i'], 'H': job['H'], 'truth': job['truth'], 'medmap_top1': job['medmap_top1'], 'runtime_identity_sha256': runtime_hash}
            try:
                messages = prompt_for(job, classes)
                prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                record['prompt_sha256'] = hashlib.sha256(prompt.encode('utf-8')).hexdigest()
                enc = tok(prompt, return_tensors='pt').to('cuda:0')
                record['input_tokens'] = int(enc.input_ids.shape[1])
                torch.cuda.reset_peak_memory_stats(0)
                with torch.no_grad():
                    result = model.generate(**enc, max_new_tokens=512, do_sample=False, pad_token_id=tok.eos_token_id)
                ids = result[0, enc.input_ids.shape[1]:]
                raw = tok.decode(ids, skip_special_tokens=True).strip()
                truncated = len(ids) >= 512 and int(ids[-1]) != tok.eos_token_id
                valid = bool(re.fullmatch(r'(?:0[1-9]|[1-3][0-9]|4[0-9])', raw)) and not truncated
                label = classes[int(raw) - 1] if valid else None
                record.update(raw=raw, tokens=len(ids), truncated=truncated, diagnosis=label,
                              status='ok' if valid else ('truncated' if truncated else 'invalid_format'),
                              correct=(label == job['truth']) if valid else False)
            except Exception as exc:
                record.update(status='error', error=f'{type(exc).__name__}: {exc}', diagnosis=None, correct=False)
            record['peak_gpu_bytes'] = int(torch.cuda.max_memory_allocated(0))
            record['seconds'] = round(time.monotonic() - start, 3)
            out.write(json.dumps(record, ensure_ascii=False) + '\n')
            out.flush()
            os.fsync(out.fileno())
            done[job['i']] = record
    valid = sum(x['status'] == 'ok' for x in done.values())
    summary = {'status': 'done10' if set(done) == set(range(10)) else 'incomplete', 'n_expected': 10,
               'n_records': len(done), 'n_valid': valid, 'n_failures': len(done) - valid,
               'diagagent_correct_failure_inclusive': sum(x['correct'] for x in done.values()),
               'medmap_correct': sum(j['medmap_top1'] == j['truth'] for j in jobs),
               'basd': identity['basd'], 'identity': identity, 'runtime_identity': runtime_identity,
               'runtime_identity_sha256': runtime_hash}
    write_json(OUT / 'summary.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'identity'}))


if __name__ == '__main__':
    main()
