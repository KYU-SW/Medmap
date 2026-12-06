// The symptoms the doctor asked about in the visit and what the patient answered (2026-12-06 spec
// `MedMap_진료질문_사후경과_구현명세.md`, step 1-2). Only three kinds of answer are read; anything else, a bare "네" or
// "아니요" above all, stays "unresolved", and the screen shows the words themselves next to it.
import { extractIntake } from "../intake/extractor.ts";
import { sentencesOf, type Speaker } from "./conversation.ts";

export type AskedStatus = "present" | "absent" | "uncertain" | "unresolved";
export type AskedSymptom = {
  name: string;
  question: string; // the doctor's question sentence
  answer: string | null; // the patient's next line, when the question was the last thing the doctor said
  status: AskedStatus;
  how?: "named" | "grouped_denial" | "presupposed";
};

// Asked, not told: "?" (lost in the transcript), a question ending, or a question word. Told: "…면 다시 오세요".
const QUESTION = /\?\s*$|(?:나요|까요|가요|습니까|죠|세요|셨어요|었어요|았어요|있어요|없어요)\s*$|언제|몇|어느|얼마나|어떠|어떻게/;
const TOLD = /(?:드세요|오세요|가세요|받으세요|주세요|보세요|쉬세요|마세요|두세요|바르세요|하십시오|십시오)\s*$|면\s/;
// "구토는 몇 번 하셨어요?": the symptom is taken as there, the answer says how much or since when.
const PRESUPPOSED = /몇\s*(?:번|점|도|일|시간|회)|언제부터|언제\s*(?:시작|처음)|어느\s*정도|얼마나/;
const AMOUNT = /\d|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:번|시|점|개|차례|시간|일|주)|어제|오늘|그제|아침|저녁|점심|밤|부터|전에/;
const DENIAL = /없어요|없었어요|없습니다|안\s*(?:했|해|나|났|아파|아팠)|않았|않아요|아니요|아뇨/;
// "네, 둘 다 없어요", "그런 건 전혀 없어요": all of what was asked
const GROUPED = /(?:둘|셋|세\s*개|두\s*개)\s*다|모두|전부|다\s*(?:없|안)|그런\s*(?:건|거|것|증상)(?:은|는|도)?/;

const namesIn = (text: string) => [...new Set(extractIntake(text).symptoms.map((symptom) => symptom.name))];

function judge(name: string, asked: string[], question: string, answer: string): Pick<AskedSymptom, "status" | "how"> {
  const read = extractIntake(answer).symptoms.find((symptom) => symptom.name === name);
  if (read && ["present", "absent", "uncertain"].includes(read.status)) {
    return { status: read.status as AskedStatus, how: "named" };
  }
  if (asked.length >= 2 && GROUPED.test(answer) && DENIAL.test(answer)) return { status: "absent", how: "grouped_denial" };
  if (asked.length === 1 && PRESUPPOSED.test(question)) {
    if (DENIAL.test(answer)) return { status: "absent", how: "presupposed" };
    if (AMOUNT.test(answer)) return { status: "present", how: "presupposed" };
  }
  return { status: "unresolved" };
}

/** One entry per symptom the doctor asked about, the latest read answer kept when it was asked more than once. */
export function askedSymptoms(lines: Array<{ speaker: Speaker; text: string }>): AskedSymptom[] {
  const found = new Map<string, AskedSymptom>();
  lines.forEach((line, index) => {
    if (line.speaker !== "doctor") return;
    const sentences = sentencesOf(line.text);
    const next = lines[index + 1];
    sentences.forEach((sentence, place) => {
      if (!QUESTION.test(sentence) || TOLD.test(sentence)) return;
      const asked = namesIn(sentence);
      // only the doctor's last sentence is answered by the patient's next line
      const answer = place === sentences.length - 1 && next?.speaker === "patient" ? next.text : null;
      for (const name of asked) {
        const entry: AskedSymptom = { name, question: sentence, answer,
          ...(answer ? judge(name, asked, sentence, answer) : { status: "unresolved" as const }) };
        const before = found.get(name);
        if (!before || before.status === "unresolved" || entry.status !== "unresolved") found.set(name, entry);
      }
    });
  });
  return [...found.values()];
}

// A reading the patient corrected (spec: 환자는 틀린 연결만 수정), kept only while the same question is still there.
export type AskedEdit = { name: string; question: string; status: Exclude<AskedStatus, "unresolved"> };

export function withEdits(asked: AskedSymptom[], edits: AskedEdit[] = []): Array<AskedSymptom & { edited?: true }> {
  return asked.map((item) => {
    const edit = edits.find((one) => one.name === item.name && one.question === item.question);
    return edit ? { ...item, status: edit.status, edited: true as const } : item;
  });
}

export type AskedChange = { name: string; visitedAt: string; question: string; answer: string | null };

/** Symptoms the patient said were not there at a visit in the last 30 days that a new record now has (spec step 3).
 * Unread or never-asked symptoms make no card: a new symptom is just a new record. */
export function askedChanges(
  visits: Array<{ createdAt: string; lines: Array<{ speaker: Speaker; text: string }>; askedEdits?: AskedEdit[] }>,
  symptoms: Array<{ name: string; status: string }>,
  now: Date,
): AskedChange[] {
  const present = new Set(symptoms.filter((symptom) => symptom.status === "present").map((symptom) => symptom.name));
  const changes: AskedChange[] = [];
  const seen = new Set<string>();
  for (const visit of [...visits].sort((a, b) => b.createdAt.localeCompare(a.createdAt))) {
    const age = (now.getTime() - new Date(visit.createdAt).getTime()) / 86_400_000;
    if (age < 0 || age > 30) continue;
    for (const item of withEdits(askedSymptoms(visit.lines), visit.askedEdits)) {
      // the latest visit that read an answer speaks for a symptom asked at two
      if (item.status === "unresolved" || seen.has(item.name)) continue;
      seen.add(item.name);
      if (item.status === "absent" && present.has(item.name)) {
        changes.push({ name: item.name, visitedAt: visit.createdAt, question: item.question, answer: item.answer });
      }
    }
  }
  return changes;
}
