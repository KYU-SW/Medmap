"""Train the symptom-span model (HANDOFF 7-1-1, step D).

Tags each token: outside, or the beginning/inside of a symptom the patient says is present, absent or uncertain.
Trained on the EXAONE sentences from generate_spans.ts; then tags both eval sets and saves the spans it finds for
eval/evaluate_outside.ts.

Run from the repo root:
  local-cache\\train-venv\\Scripts\\python.exe apps/web/train/train_spans.py [model] [--epochs N]
"""
import argparse
import hashlib
import json
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
os.environ.setdefault("HF_HOME", str(ROOT / "local-cache" / "huggingface"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import torch  # noqa: E402
from transformers import AutoModelForTokenClassification, AutoTokenizer  # noqa: E402

STATUSES = ["present", "absent", "uncertain"]
TAGS = ["O"] + [f"{edge}-{status}" for status in STATUSES for edge in ("B", "I")]
EVAL = ROOT / "apps" / "web" / "eval"
# Labels the generator wrote before a symptom was renamed (vocabulary.json).
RENAMED = {"멍·출혈 경향": "멍", "월경 과다": "월경 이상"}


def what_of(label):
    """What a span says (2026-12-02): a symptom's name, or for a kind at a site ("변색/발가락") the kind; the site is
    read from the words (outsideNames.ts siteOf)."""
    return label.split("/")[0] if "/" in label else RENAMED.get(label, label)


class Tagger(torch.nn.Module):
    """The token tagger plus a second head that says, for each token in a span, what the span is (WHAT)."""

    def __init__(self, tagger, whats):
        super().__init__()
        self.tagger = tagger
        self.what = torch.nn.Linear(tagger.config.hidden_size, len(whats))
        self.drop = torch.nn.Dropout(0.1)

    def forward(self, input_ids, attention_mask, token_type_ids):
        out = self.tagger(input_ids=input_ids, attention_mask=attention_mask, token_type_ids=token_type_ids, output_hidden_states=True)
        return out.logits, self.what(self.drop(out.hidden_states[-1]))


def tag_tokens(offsets, spans, whats=None):
    """Token tags from character spans; special tokens (offset 0,0) get -100 so they are not scored.
    With whats, also each token's WHAT index (-100 outside spans)."""
    tags, what = [], []
    previous = None  # the span the previous token was in
    for start, end in offsets:
        if start == end:
            tags.append(-100)
            what.append(-100)
            continue
        span = next((s for s in spans if s["start"] <= start < s["end"]), None)
        tags.append(0 if span is None else TAGS.index(f"{'I' if span is previous else 'B'}-{span['status']}"))
        what.append(-100 if span is None else whats.index(what_of(span["label"])) if whats else -100)
        previous = span
    return (tags, what) if whats else tags


def what_for(span, offsets, what_logits, whats):
    """A span's WHAT: the largest summed score over its tokens."""
    rows = [row for (start, end), row in zip(offsets, what_logits) if start != end and span["start"] <= start < span["end"]]
    return whats[int(torch.stack(rows).sum(0).argmax())] if rows else None


def spans_from(text, offsets, tags):
    """Character spans from predicted tags: a B starts a span, following I of the same status continue it."""
    found = []
    open_span = False  # whether the previous token was tagged, so an I may continue it
    for (start, end), tag in zip(offsets, tags):
        if start == end:
            continue
        if tag == 0:
            open_span = False
            continue
        edge, status = TAGS[tag].split("-")
        if edge == "I":
            # An I continues the span before it; one with nothing to continue is a stray piece ("어요") and is dropped.
            if open_span and found[-1]["status"] == status:
                found[-1]["end"] = end
            else:
                open_span = False
            continue
        found.append({"start": start, "end": end, "status": status})
        open_span = True
    return [{**span, "text": text[span["start"]:span["end"]]} for span in found]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", nargs="?", default="monologg/koelectra-small-v3-discriminator")
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--data", default=str(ROOT / "local-cache" / "intake-train" / "spans.jsonl"))
    parser.add_argument("--suffix", default="", help="added to the saved model's folder and prediction file names")
    parser.add_argument("--name", help="saved model's base name (default: the model's last path part)")
    parser.add_argument("--what-weight", type=float, default=1.0, help="weight of the WHAT head's loss")
    parser.add_argument("--freeze", action="store_true", help="keep the (already trained) tagger as it is; train only the WHAT head")
    args = parser.parse_args()
    random.seed(0)
    torch.manual_seed(0)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    rows = [json.loads(line) for line in open(args.data, encoding="utf-8") if line.strip()]
    # Sentences written from one plan are near copies: keep each plan on one side of the split.
    plan_of = lambda row: json.dumps([[s["label"], s["status"]] for s in row["spans"]] + [row["other"], row["style"]], ensure_ascii=False)
    plans = sorted({plan_of(row) for row in rows})
    random.shuffle(plans)
    held = set(plans[: len(plans) // 10])
    train = [row for row in rows if plan_of(row) not in held]
    valid = [row for row in rows if plan_of(row) in held]
    print(f"{len(rows)} sentences: train {len(train)}, valid {len(valid)}, device {device}")
    # Saved next to the model so a weight file can be traced to its data, settings and scores.
    log = {"args": vars(args), "data_sha256": hashlib.sha256(Path(args.data).read_bytes()).hexdigest(),
           "sentences": len(rows), "train": len(train), "valid": len(valid), "epochs": []}

    whats = sorted({what_of(s["label"]) for row in rows for s in row["spans"]})
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = Tagger(AutoModelForTokenClassification.from_pretrained(
        args.model, num_labels=len(TAGS), id2label=dict(enumerate(TAGS)), label2id={t: i for i, t in enumerate(TAGS)}), whats).to(device)
    if args.freeze:
        model.tagger.requires_grad_(False)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.01)
    loss_of = torch.nn.CrossEntropyLoss(ignore_index=-100)

    def encode(texts):
        return tokenizer(texts, padding=True, truncation=True, max_length=128, return_offsets_mapping=True, return_tensors="pt")

    def predict(texts):
        model.eval()
        out = []
        with torch.no_grad():
            for start in range(0, len(texts), 64):
                chunk = texts[start:start + 64]
                encoded = encode(chunk)
                offsets = encoded.pop("offset_mapping").tolist()
                logits, what = model(**{k: v.to(device) for k, v in encoded.items()})
                for text, offset, tags, what_logits in zip(chunk, offsets, logits.argmax(-1).tolist(), what.cpu()):
                    out.append([{**span, "what": what_for(span, offset, what_logits, whats)} for span in spans_from(text, offset, tags)])
        return out

    def what_accuracy(data):
        """Valid-set share of labeled spans whose WHAT (read over the labeled span's own tokens) is right."""
        model.eval()
        right = total = 0
        with torch.no_grad():
            for start in range(0, len(data), 64):
                chunk = data[start:start + 64]
                encoded = encode([row["text"] for row in chunk])
                offsets = encoded.pop("offset_mapping").tolist()
                _, what = model(**{k: v.to(device) for k, v in encoded.items()})
                for row, offset, what_logits in zip(chunk, offsets, what.cpu()):
                    for span in row["spans"]:
                        total += 1
                        right += what_for(span, offset, what_logits, whats) == what_of(span["label"])
        return right / total if total else 0

    def span_f1(data):
        """Valid-set F1 of spans with the same status that overlap a labeled span."""
        guesses = predict([row["text"] for row in data])
        tp = fp = fn = 0
        for guess, row in zip(guesses, data):
            gold = row["spans"]
            hit = lambda a, b: a["status"] == b["status"] and a["start"] < b["end"] and b["start"] < a["end"]
            tp += sum(any(hit(g, p) for p in guess) for g in gold)
            fn += sum(not any(hit(g, p) for p in guess) for g in gold)
            fp += sum(not any(hit(g, p) for g in gold) for p in guess)
        p = tp / (tp + fp) if tp + fp else 0
        r = tp / (tp + fn) if tp + fn else 0
        return 2 * p * r / (p + r) if p + r else 0

    for epoch in range(1, args.epochs + 1):
        model.train()
        if args.freeze:
            model.tagger.eval()  # no dropout in the frozen tagger, so the head learns from what it will see
        random.shuffle(train)
        total = 0.0
        for start in range(0, len(train), 32):
            chunk = train[start:start + 32]
            encoded = encode([row["text"] for row in chunk])
            offsets = encoded.pop("offset_mapping").tolist()
            pairs = [tag_tokens(offset, row["spans"], whats) for offset, row in zip(offsets, chunk)]
            logits, what = model(**{k: v.to(device) for k, v in encoded.items()})
            tags = torch.tensor([p[0] for p in pairs], device=device)
            what_labels = torch.tensor([p[1] for p in pairs], device=device)
            loss = loss_of(logits.flatten(0, 1), tags.flatten()) + args.what_weight * loss_of(what.flatten(0, 1), what_labels.flatten())
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += loss.item() * len(chunk)
        scores = {"epoch": epoch, "loss": total / len(train), "valid_span_f1": span_f1(valid), "valid_what": what_accuracy(valid)}
        log["epochs"].append(scores)
        print(f"epoch {epoch}: loss {scores['loss']:.4f}, valid span F1 {scores['valid_span_f1']:.1%}, valid what {scores['valid_what']:.1%}")

    short = args.name or Path(args.model).name
    out = ROOT / "local-cache" / "intake-model" / f"spans-{short}{args.suffix}"
    model.tagger.save_pretrained(out)
    tokenizer.save_pretrained(out)
    torch.save(model.what.state_dict(), out / "what_head.pt")
    (out / "whats.json").write_text(json.dumps(whats, ensure_ascii=False), encoding="utf-8")
    (out / "train_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    predictions = {}
    for file in ("intake_eval_set.jsonl", "outside_eval_set.jsonl", "outside_eval_set_v2.jsonl"):
        items = [json.loads(line) for line in open(EVAL / file, encoding="utf-8") if line.strip()]
        predictions.update(dict(zip([item["id"] for item in items], predict([item["text"] for item in items]))))
    target = EVAL / "predictions" / f"spans-{short}{args.suffix}.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(predictions, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"saved {out} and {target}")


if __name__ == "__main__":
    main()
