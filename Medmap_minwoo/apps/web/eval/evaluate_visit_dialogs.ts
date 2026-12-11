// Scores the 진료 대화 reading on dialogs Codex wrote without seeing the rules (2026-12-10, 15 per set; the labels are
// Codex's too, not checked by a person). Both sets were then used to fix the rules, so today's numbers are on seen
// data; the first scores (README 정확도) are the unseen ones.  Run from apps/web:
//   node eval/evaluate_visit_dialogs.ts [visit_dialogs_v1.json | visit_dialogs_v2.json] [-v]
import { readFileSync } from "node:fs";
import { askedSymptoms, talkSymptoms } from "../src/visit/askedSymptoms.ts";

type Line = { speaker: "doctor" | "patient"; text: string };
type Dialog = {
  id: string;
  lines: Line[];
  patient?: Record<string, { status: string; was_present?: boolean }>;
  asked?: Record<string, string>;
  not_had?: Array<{ name: string; kind: string }>;
};

const file = process.argv.slice(2).find((arg) => !arg.startsWith("-")) ?? "visit_dialogs_v1.json";
const verbose = process.argv.includes("-v");
const dialogs: Dialog[] = JSON.parse(readFileSync(new URL(file, import.meta.url), "utf-8")).dialogs;
const total = { 환자_맞음: 0, 환자_정답: 0, 환자_더함: 0, 전에있었음_맞음: 0, 전에있었음_정답: 0,
  물은_맞음: 0, 물은_정답: 0, 물은_더함: 0, 세지않음_맞음: 0, 세지않음_정답: 0 };
const say = (...parts: unknown[]) => verbose && console.log(...parts);

for (const dialog of dialogs) {
  const asked = askedSymptoms(dialog.lines);
  const talk = talkSymptoms(dialog.lines, asked);
  const got = new Map(talk.symptoms.map((symptom) => [symptom.name, symptom]));
  for (const [name, want] of Object.entries(dialog.patient ?? {})) {
    total.환자_정답++;
    const symptom = got.get(name);
    if (symptom?.status === want.status) total.환자_맞음++;
    else say(dialog.id, "환자", name, "정답", want.status, "얻음", symptom?.status);
    if (want.was_present) {
      total.전에있었음_정답++;
      if (symptom?.was_present) total.전에있었음_맞음++;
      else say(dialog.id, "전에 있었음 놓침", name);
    }
  }
  for (const [name, symptom] of got) {
    if (!(name in (dialog.patient ?? {}))) {
      total.환자_더함++;
      say(dialog.id, "환자 더함", name, symptom.status);
    }
  }
  const gotAsked = new Map(asked.map((item) => [item.name, item]));
  for (const [name, want] of Object.entries(dialog.asked ?? {})) {
    total.물은_정답++;
    const item = gotAsked.get(name);
    if (item?.status === want) total.물은_맞음++;
    else say(dialog.id, "물은", name, "정답", want, "얻음", item?.status, "|", item?.question);
  }
  for (const name of gotAsked.keys()) {
    if (!(name in (dialog.asked ?? {}))) {
      total.물은_더함++;
      say(dialog.id, "물은 더함", name);
    }
  }
  const notHad = new Set(talk.notHad.map((item) => `${item.name}|${item.kind}`));
  for (const item of dialog.not_had ?? []) {
    total.세지않음_정답++;
    if (notHad.has(`${item.name}|${item.kind}`)) total.세지않음_맞음++;
    else say(dialog.id, "세지 않음 놓침", item);
  }
}
console.log(JSON.stringify(total));
