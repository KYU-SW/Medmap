// Visit conversations kept on this phone (text only), read by the 진료 대화 screen and by the symptom review
// screen for the doctor's "come back if…" (returnRules.ts).
import type { AskedEdit } from "./askedSymptoms";
import type { Speaker } from "./conversation";
import type { CheckItem } from "./previsitCheck";
import type { VisitFollowUp } from "./returnRules";

export type Line = { speaker: Speaker; text: string };
// check: what was recorded before the visit and whether it came up, as it stood when the visit ended.
// followUp: the doctor's return conditions and medicine days, checked against later records.
// askedEdits: the 의사가 물은 증상 readings the patient corrected.
export type Talk = { id: string; createdAt: string; lines: Line[]; check?: CheckItem[]; followUp?: VisitFollowUp; askedEdits?: AskedEdit[] };

const STORAGE_KEY = "medmap.visitTalks";

export function loadTalks(): Talk[] {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]") as Talk[];
  } catch {
    return [];
  }
}

export function saveTalks(talks: Talk[]): boolean {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(talks));
    return true;
  } catch {
    return false;
  }
}
