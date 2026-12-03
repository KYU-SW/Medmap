// What the patient recorded before the visit, checked against the visit's conversation (2026-12-03): which of it
// came up, which never did, and which the patient now said is not there. Only MedMap has both, so this is what the
// conversation record adds beyond a transcript: a symptom noted at home and forgotten in the room is caught.
import { extractIntake } from "../intake/extractor";
import { episodePeriod, wasUrgent, type VisitSummary } from "../visitSummary";

export type CheckKind = "위험 신호" | "증상" | "복용약" | "알레르기";
export type CheckState = "talked" | "unsaid" | "denied";
export type CheckItem = { kind: CheckKind; name: string; note: string; important: boolean; state: CheckState };

const squash = (text: string) => text.replace(/\s+/g, "");
const mentions = (said: string[], name: string) =>
  said.some((word) => squash(word).includes(squash(name)) || squash(name).includes(squash(word)));

/** Each item from before the visit and whether the conversation covered it. A symptom counts as covered when either
 * speaker named it: the doctor asking "가슴 답답한 건요?" and the patient saying "네" covers it too. */
export function checkAgainstPrevisit(
  summary: VisitSummary | null,
  patientText: string,
  doctorText: string,
  prescribed: boolean,
): CheckItem[] {
  if (!summary) return [];
  const patient = extractIntake(patientText);
  const doctor = extractIntake(doctorText);
  const named = new Set([...patient.symptoms, ...doctor.symptoms].map((symptom) => symptom.name));
  const denied = new Set(patient.symptoms.filter((symptom) => symptom.status === "absent").map((symptom) => symptom.name));
  const stateOf = (name: string): CheckState => (denied.has(name) ? "denied" : named.has(name) ? "talked" : "unsaid");
  const items: CheckItem[] = [];
  for (const episode of summary.symptoms.filter((item) => item.status === "active")) {
    const urgent = wasUrgent(episode);
    const note = [episodePeriod(episode), episode.peakSeverity, ...episode.details.slice(0, 2)].filter(Boolean).join(" · ");
    items.push({ kind: urgent ? "위험 신호" : "증상", name: episode.name, note, important: urgent, state: stateOf(episode.name) });
  }
  for (const name of summary.unsureUrgentSymptoms) {
    items.push({ kind: "위험 신호", name, note: "있는지 확실하지 않다고 기록함", important: true, state: stateOf(name) });
  }
  const saidWords = [patientText, doctorText].join(" ");
  const said = [...patient.medications, ...doctor.medications, ...patient.allergies, ...doctor.allergies];
  for (const name of summary.medications) {
    items.push({ kind: "복용약", name, note: "먹고 있다고 기록함", important: false,
      state: mentions(said, name) || squash(saidWords).includes(squash(name)) ? "talked" : "unsaid" });
  }
  for (const name of summary.allergies) {
    // An allergy left unsaid matters most when a medicine was just prescribed.
    items.push({ kind: "알레르기", name, note: "알레르기가 있다고 기록함", important: prescribed,
      state: mentions(said, name) || squash(saidWords).includes(squash(name)) ? "talked" : "unsaid" });
  }
  return items;
}
