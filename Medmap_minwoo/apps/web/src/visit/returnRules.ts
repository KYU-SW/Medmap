// The doctor's "come back if…" and how long the medicine lasts, kept from the visit and checked each time the
// patient records symptoms at home (2026-12-03): "열이 39도 넘으면 다시 오세요" meets a later "열이 39.5도".
import { extractIntake } from "../intake/extractor";
import { sentencesOf } from "./conversation";

export type ReturnRule = {
  sentence: string; // the doctor's own words, shown back to the patient
  symptoms: string[]; // any of these said as present
  feverAt: number | null; // a temperature at or above this
  days: number | null; // still not better this many days after the visit
};
export type VisitFollowUp = {
  visitedAt: string;
  rules: ReturnRule[];
  medicineDays: number | null; // "사흘 치"
  symptoms: string[]; // what the patient came with (said as present in the visit)
};
// part: only the bit of the doctor's turn that the record meets, shown first; the whole turn is behind "전체 말 보기".
export type FollowUpAlert = { sentence: string; part: string; reason: string };

// What the doctor says about coming back or getting help.
const RETURN_WORDS = /다시\s*오|오세요|오십시오|응급실|진료\s*받|병원에\s*(?:오|가)|연락|119/;

/** Only the sentences of the doctor's turn about coming back. */
function returnParts(sentence: string): string[] {
  return sentencesOf(sentence).filter((part) => RETURN_WORDS.test(part));
}

/** The return sentences that say what the record meets, or all return sentences, or the whole turn. */
function partOf(sentence: string, says: (part: string) => boolean): string {
  const parts = returnParts(sentence);
  const hit = parts.filter(says);
  return (hit.length ? hit : parts).join(" ") || sentence;
}

const DAY_WORDS: Record<string, number> = {
  하루: 1, 이틀: 2, 사흘: 3, 나흘: 4, 닷새: 5, 엿새: 6, 이레: 7, 일주일: 7, 열흘: 10, 보름: 15,
};
const DAYS = String.raw`(\d+)\s*일|(\d+)\s*주(?:일)?|(하루|이틀|사흘|나흘|닷새|엿새|이레|일주일|열흘|보름)|한\s*주`;

function daysIn(match: RegExpMatchArray): number {
  if (match[1]) return Number(match[1]);
  if (match[2]) return Number(match[2]) * 7;
  if (match[3]) return DAY_WORDS[match[3]];
  return 7;
}

/** "사흘 뒤에도 안 나으면", "일주일 지나도 계속되면" */
function daysOf(sentence: string): number | null {
  const found = sentence.match(new RegExp(String.raw`(?:${DAYS})\s*(?:뒤|후|지나)[가-힣]*\s*(?:에도|도)?\s*(?:안\s*(?:나으|낫|좋아지)|계속|그대로|여전)`));
  return found ? daysIn(found) : null;
}

/** "사흘 치", "5일분", "일주일 동안 드세요" */
export function medicineDaysOf(sentences: string[]): number | null {
  for (const sentence of sentences) {
    const found = sentence.match(new RegExp(String.raw`(?:${DAYS})\s*(?:치|분|동안\s*(?:드|복용|먹))`));
    if (found) return daysIn(found);
  }
  return null;
}

// The symptoms a return sentence names: there, or the condition of what to do ("열이 나면 다시 오세요"), which the
// patient's record keeps apart as not had (2026-12-10).
const namedIn = (text: string) => {
  const read = extractIntake(text);
  return [...new Set([...read.symptoms.filter((symptom) => symptom.status === "present").map((symptom) => symptom.name),
    ...(read.not_had ?? []).filter((item) => item.kind === "conditional").map((item) => item.name)])];
};

/** One rule per "다시 올 때" sentence. The fever counts only from its temperature, so 발열 alone is not a symptom
 * trigger then. */
export function returnRulesOf(sentences: string[]): ReturnRule[] {
  return sentences.map((sentence) => {
    const fever = sentence.match(/(\d{2}(?:\.\d)?)\s*도\s*(?:가|를|이)?\s*(?:넘|이상|를\s*넘|까지)/);
    const feverAt = fever ? Number(fever[1]) : null;
    const symptoms = namedIn(sentence).filter((name) => !(feverAt !== null && name === "발열"));
    return { sentence, symptoms, feverAt, days: daysOf(sentence) };
  }).filter((rule) => rule.symptoms.length > 0 || rule.feverAt !== null || rule.days !== null);
}

const temperature = (severity: string | null | undefined) => {
  const found = severity?.match(/(\d{2}(?:\.\d)?)\s*℃(?!.*→)|→\s*(\d{2}(?:\.\d)?)℃/);
  return found ? Number(found[2] ?? found[1]) : null;
};

/** What a new record meets from visits in the last 30 days, newest visit first. */
export function followUpAlerts(
  visits: VisitFollowUp[],
  symptoms: Array<{ name: string; status: string; severity?: string | null }>,
  now: Date,
): FollowUpAlert[] {
  const present = symptoms.filter((symptom) => symptom.status === "present");
  const has = (name: string) => present.some((symptom) => symptom.name === name);
  const alerts: FollowUpAlert[] = [];
  for (const visit of [...visits].sort((a, b) => b.visitedAt.localeCompare(a.visitedAt))) {
    const age = (now.getTime() - new Date(visit.visitedAt).getTime()) / 86_400_000;
    if (age < 0 || age > 30) continue;
    const lasting = visit.symptoms.filter(has);
    for (const rule of visit.rules) {
      const fever = present.find((symptom) => symptom.name === "발열");
      const hot = temperature(fever?.severity);
      if (rule.feverAt !== null && hot !== null && hot >= rule.feverAt) {
        const part = partOf(rule.sentence, (text) => /\d{2}(?:\.\d)?\s*도/.test(text));
        alerts.push({ sentence: rule.sentence, part, reason: `지금 기록한 체온 ${hot}℃` });
      } else if (rule.symptoms.some(has)) {
        // Only symptoms the return sentences name: the doctor's questions ("속이 메스껍거나 구토한 적은 있으세요")
        // are in the same turn and are not a reason to go back.
        const said = (text: string) => namedIn(text).filter(has);
        const parts = returnParts(rule.sentence);
        const met = parts.length ? [...new Set(parts.flatMap(said))] : rule.symptoms.filter(has);
        if (met.length > 0) {
          alerts.push({ sentence: rule.sentence, part: partOf(rule.sentence, (text) => said(text).length > 0), reason: `지금 기록한 ${met.join(", ")}` });
        }
      } else if (rule.days !== null && age >= rule.days && lasting.length > 0) {
        alerts.push({ sentence: rule.sentence, part: partOf(rule.sentence, (text) => daysOf(text) !== null), reason: `진료 ${Math.floor(age)}일 뒤에도 ${lasting.join(", ")}` });
      }
    }
    if (visit.medicineDays !== null && age >= visit.medicineDays && lasting.length > 0) {
      const sentence = `약 ${visit.medicineDays}일 치를 받았어요.`;
      alerts.push({ sentence, part: sentence, reason: `약을 다 먹을 때가 지났는데 지금도 ${lasting.join(", ")}` });
    }
  }
  // The same advice from two visits (a talk recorded twice) is shown once.
  return alerts.filter((alert, index) => alerts.findIndex((other) => other.part === alert.part && other.reason === alert.reason) === index);
}
