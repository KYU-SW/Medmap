// The doctor's "come back if…" and how long the medicine lasts, kept from the visit and checked each time the
// patient records symptoms at home (2026-12-03): "열이 39도 넘으면 다시 오세요" meets a later "열이 39.5도".
import { extractIntake } from "../intake/extractor";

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
export type FollowUpAlert = { sentence: string; reason: string };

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

/** One rule per "다시 올 때" sentence. The fever counts only from its temperature, so 발열 alone is not a symptom
 * trigger then. */
export function returnRulesOf(sentences: string[]): ReturnRule[] {
  return sentences.map((sentence) => {
    const fever = sentence.match(/(\d{2}(?:\.\d)?)\s*도\s*(?:가|를|이)?\s*(?:넘|이상|를\s*넘|까지)/);
    const feverAt = fever ? Number(fever[1]) : null;
    const symptoms = extractIntake(sentence).symptoms
      .filter((symptom) => symptom.status === "present" && !(feverAt !== null && symptom.name === "발열"))
      .map((symptom) => symptom.name);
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
        alerts.push({ sentence: rule.sentence, reason: `지금 기록한 체온 ${hot}℃` });
      } else if (rule.symptoms.some(has)) {
        alerts.push({ sentence: rule.sentence, reason: `지금 기록한 ${rule.symptoms.filter(has).join(", ")}` });
      } else if (rule.days !== null && age >= rule.days && lasting.length > 0) {
        alerts.push({ sentence: rule.sentence, reason: `진료 ${Math.floor(age)}일 뒤에도 ${lasting.join(", ")}` });
      }
    }
    if (visit.medicineDays !== null && age >= visit.medicineDays && lasting.length > 0) {
      alerts.push({ sentence: `약 ${visit.medicineDays}일 치를 받았어요.`, reason: `약을 다 먹을 때가 지났는데 지금도 ${lasting.join(", ")}` });
    }
  }
  return alerts;
}
