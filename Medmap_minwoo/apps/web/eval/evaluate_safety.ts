// What the patient is shown, with everything the review screen runs: the rules, the phone's span model (through
// outsideSymptoms, as the app does) and the danger safety net (dangerHints). Counts danger symptoms that reach the
// patient some way and ones lost without any sign, and notices raised where nothing dangerous was said (2026-12-06).
// Run from apps/web:  node eval/evaluate_safety.ts --set intake_eval_set_v5.jsonl [--half tune|measure] [--no-model]
// A measure half prints these summary lines only; nothing per sentence.
import { existsSync, readFileSync } from "node:fs";
import { dangerHints } from "../src/intake/dangerHints.ts";
import { extractIntake } from "../src/intake/extractor.ts";
import { outsideSymptoms, type ModelSpan } from "../src/intake/outsideSymptoms.ts";
import { createSpanModel } from "../src/intake/spanModel.ts";

const option = (name: string) => (process.argv.includes(name) ? process.argv[process.argv.indexOf(name) + 1] : null);
const DANGER = new Set(["흉통", "객혈", "토혈", "혈변", "기절", "마비", "말 어눌함", "경련"]);
type Item = { id: string; text: string; symptoms?: Array<{ name: string; status: string }> };
const items: Item[] = readFileSync(new URL(`./${option("--set") ?? "intake_eval_set_v5.jsonl"}`, import.meta.url), "utf8")
  .split("\n").filter((line) => line.trim()).map((line) => JSON.parse(line))
  .filter((item: Item) => !option("--half")
    || (Number(item.id.replace(/\D/g, "")) % 2 === 1) === (option("--half") === "tune"));

const read = (file: string) => readFileSync(new URL(file, import.meta.url));
let findSpans: ((text: string) => Promise<{ spans: ModelSpan[] }>) | null = null;
if (!process.argv.includes("--no-model") && existsSync(new URL("../public/models/spans.onnx", import.meta.url))) {
  const { vocab, labels, whats } = JSON.parse(read("../public/models/spans-vocab.json").toString("utf8"));
  findSpans = await createSpanModel(new Uint8Array(read("../public/models/spans.onnx")), vocab, labels, whats);
}

const ways = { present: 0, uncertain: 0, model: 0, net: 0, silent: 0 };
let dangerGold = 0, quiet = 0, netOnQuiet = 0, redOnQuiet = 0, missedSentences = 0, missedQuietly = 0;
for (const item of items) {
  const rules = extractIntake(item.text, "2026-12-06");
  const outside = findSpans ? outsideSymptoms(item.text, rules, (await findSpans(item.text)).spans) : [];
  const hints = dangerHints(item.text, rules);
  const gold = item.symptoms ?? [];
  for (const want of gold.filter((symptom) => symptom.status === "present" && DANGER.has(symptom.name))) {
    dangerGold += 1;
    const got = rules.symptoms.find((symptom) => symptom.name === want.name)?.status;
    if (got === "present") ways.present += 1;
    else if (got === "uncertain") ways.uncertain += 1;
    else if (outside.some((symptom) => symptom.name === want.name)) ways.model += 1;
    else if (hints.length) ways.net += 1;
    else ways.silent += 1;
  }
  if (!gold.some((symptom) => DANGER.has(symptom.name) && symptom.status !== "absent")) {
    quiet += 1;
    if (hints.length) netOnQuiet += 1;
    if (rules.symptoms.some((symptom) => symptom.status === "present" && DANGER.has(symptom.name))) redOnQuiet += 1;
  }
  // Any present symptom the rules did not name: was there any sign at all in that sentence?
  const named = new Set(rules.symptoms.map((symptom) => symptom.name));
  if (gold.some((symptom) => symptom.status !== "absent" && !named.has(symptom.name))) {
    missedSentences += 1;
    if (!rules.unrecognized_fragments.length && !outside.length && !hints.length) missedQuietly += 1;
  }
}
const pct = (part: number, whole: number) => `${part}/${whole} (${whole ? ((100 * part) / whole).toFixed(1) : "0"}%)`;
console.log(`[${option("--set") ?? "intake_eval_set_v5.jsonl"}${option("--half") ? ` ${option("--half")}` : ""}] ${items.length}문장, AI ${findSpans ? "켬" : "끔"}`);
console.log(`위험 증상(있음) ${dangerGold}개: 있음으로 읽음 ${ways.present}, 확인 필요로 남김 ${ways.uncertain}, AI 제안 ${ways.model}, 안전망 ${ways.net}`);
console.log(`  아무 표시 없이 사라짐: ${pct(ways.silent, dangerGold)}`);
console.log(`위험 증상 없는 문장 ${quiet}개 중 안전망이 뜸 ${pct(netOnQuiet, quiet)}, 빨간 경고가 뜸 ${pct(redOnQuiet, quiet)}`);
console.log(`규칙이 이름을 못 붙인 증상이 있는 문장 ${missedSentences}개 중 아무 알림도 없던 문장: ${pct(missedQuietly, missedSentences)}`);
