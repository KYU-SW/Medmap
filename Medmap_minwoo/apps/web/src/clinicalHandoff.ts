// MM2 structured handoff (2026-12-10 user request): the confirmed records of one record group as data, so the team's
// doctor screen (KYU-SW/Medmap MedMap/code, which opens MM2 only) can feed them to the engine. MM1 is a summary text it
// will not read. Format "medmap.clinical-handoff" v2 and its compact wire "mmh" follow the team's checker
// (MedMap/code/integration/medmap_integration/mm2_schema.py: check_handoff, from_wire); the wire is the exact inverse
// of from_wire, and contentDigest is the SHA-256 of the same sorted-key JSON.
import type { StoredIntakeRecord } from "./recordStorage";
import type { PatientProfile } from "./recordGroups";

type Intake = StoredIntakeRecord["intake"];
type Symptom = Intake["symptoms"][number];
type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

export type ClinicalHandoffV2 = {
  format: "medmap.clinical-handoff";
  version: 2;
  handoffId: string;
  createdAt: string;
  transport: "qr" | "encrypted_file";
  transcriptIncluded: boolean;
  recordGroup: { id: string; firstRecordedAt: string; lastRecordedAt: string; recordCount: number; patientConfirmed: true };
  profile: { [key: string]: Json };
  provenance: { [key: string]: Json };
  records: Array<{ [key: string]: Json }>;
  counts: { [key: string]: number };
  contentDigest: string;
};

const COUNT_KEYS = ["records", "symptomObservations", "present", "absent", "uncertain", "othersReports", "medications",
  "allergies", "medicalHistory", "unrecognizedFragments"] as const;
const STATUS_INDEX = { absent: 0, present: 1, uncertain: 2 } as const;
const TREND_LETTER = { improving: "i", worsening: "w", unchanged: "u" } as const;
const WIRE_INTAKE_KEYS = new Set(["symptoms", "medications", "allergies", "medical_history", "others_symptoms",
  "unrecognized_fragments", "needs_user_confirmation"]);
const PROFILE_OK: Record<string, (value: unknown) => boolean> = {
  age: (v) => typeof v === "number" && v >= 0 && v < 150,
  sex: (v) => v === "female" || v === "male",
  pregnancy: (v) => v === "yes" || v === "no" || v === "unknown",
  smoking: (v) => v === "current" || v === "former" || v === "never",
  drinking: (v) => v === "yes" || v === "no",
};

/** Sorted-key JSON, the same text the team's canonical() makes. */
export function canonical(value: Json): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

async function sha256Hex(text: string): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
  return Array.from(hash, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export const contentDigest = (h: Pick<ClinicalHandoffV2, "recordGroup" | "profile" | "records">) =>
  sha256Hex(canonical({ recordGroup: h.recordGroup, profile: h.profile, records: h.records } as Json));

export function countHandoff(records: ClinicalHandoffV2["records"]): ClinicalHandoffV2["counts"] {
  const intakes = records.map((record) => record.intake as unknown as Intake);
  const symptoms = intakes.flatMap((intake) => intake.symptoms);
  const sum = (list: (unknown[] | undefined)[]) => list.reduce((total, items) => total + (items?.length ?? 0), 0);
  return {
    records: records.length,
    symptomObservations: symptoms.length,
    present: symptoms.filter((s) => s.status === "present").length,
    absent: symptoms.filter((s) => s.status === "absent").length,
    uncertain: symptoms.filter((s) => s.status === "uncertain").length,
    othersReports: sum(intakes.map((i) => i.others_symptoms)),
    medications: sum(intakes.map((i) => i.medications)),
    allergies: sum(intakes.map((i) => i.allergies)),
    medicalHistory: sum(intakes.map((i) => i.medical_history)),
    unrecognizedFragments: sum(intakes.map((i) => i.unrecognized_fragments)),
  };
}

/** Only the keys the checker knows; "없음 · 전에 있었음" (was_present) rides along as a detail. */
function symptomOf(s: Symptom): Json {
  const out: { [key: string]: Json } = {
    name: s.name, status: s.status, body_site: s.body_site ?? null, onset: s.onset ?? null, severity: s.severity ?? null,
    source_text: s.source_text,
  };
  if ("onset_date" in s) out.onset_date = s.onset_date ?? null;
  if ("frequency" in s) out.frequency = s.frequency ?? null;
  if ("trend" in s) out.trend = s.trend ?? null;
  const details = [...(s.details ?? []), ...(s.was_present ? ["전에 있었음"] : [])];
  if (details.length) out.details = details;
  return out;
}

/** The handoff for the records of one group (oldest first). Transcripts stay out unless asked for, to keep the QR small. */
export async function buildHandoff(
  records: StoredIntakeRecord[], groupId: string, profile: PatientProfile | undefined,
  transport: ClinicalHandoffV2["transport"], transcriptIncluded = false,
): Promise<ClinicalHandoffV2> {
  if (records.length === 0) throw new Error("no records");
  const sorted = [...records].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  const handoffRecords = sorted.map((record) => {
    const intake = { ...(record.intake as unknown as { [key: string]: Json }) };
    intake.symptoms = record.intake.symptoms.map(symptomOf);
    // Older saved records may lack these; the checker needs them.
    intake.medications ??= [];
    intake.allergies ??= [];
    intake.unrecognized_fragments ??= [];
    intake.needs_user_confirmation ??= false;
    for (const key of Object.keys(intake)) if (intake[key] === undefined) delete intake[key];
    return {
      id: record.id, recordedAt: record.createdAt, source: "patient_confirmed_entry", patientConfirmed: true,
      transcript: transcriptIncluded ? record.transcript : null, intake,
    } as { [key: string]: Json };
  });
  const cleanProfile = Object.fromEntries(Object.entries(profile ?? {})
    .filter(([key, value]) => PROFILE_OK[key]?.(value))) as { [key: string]: Json };
  const recordGroup = {
    id: groupId, firstRecordedAt: sorted[0].createdAt, lastRecordedAt: sorted[sorted.length - 1].createdAt,
    recordCount: sorted.length, patientConfirmed: true as const,
  };
  return {
    format: "medmap.clinical-handoff", version: 2, handoffId: crypto.randomUUID(), createdAt: new Date().toISOString(),
    transport, transcriptIncluded, recordGroup, profile: cleanProfile,
    provenance: {
      records: "patient_confirmed_entry", transcript: "patient_self_report", medicalHistory: "patient_self_report",
      medications: "patient_self_report", clinicallyVerified: false, notMentioned: "unknown", medicationCurrentUse: "unknown",
    },
    records: handoffRecords, counts: countHandoff(handoffRecords),
    contentDigest: await contentDigest({ recordGroup, profile: cleanProfile, records: handoffRecords }),
  };
}

// In the wire, integer 0 stands for "key not there" (from_wire's _restore), so null and a missing key stay apart.
const maybe = (object: { [key: string]: Json }, key: string): Json => (key in object ? object[key] : 0);

/** Compact wire (f "mmh"): the inverse of the team's from_wire. */
export function toWire(h: ClinicalHandoffV2): Json {
  const records = h.records.map((record) => {
    const intake = record.intake as { [key: string]: Json };
    const symptoms = (intake.symptoms as { [key: string]: Json }[]).map((s) => {
      const trend = "trend" in s ? (s.trend === null ? null : TREND_LETTER[s.trend as keyof typeof TREND_LETTER]) : 0;
      const row: Json[] = [s.name, STATUS_INDEX[s.status as keyof typeof STATUS_INDEX], s.body_site, s.onset,
        maybe(s, "onset_date"), s.severity, maybe(s, "frequency"), trend, s.source_text];
      if ("details" in s) row.push(s.details);
      return row;
    });
    const others = "others_symptoms" in intake
      ? (intake.others_symptoms as { [key: string]: Json }[]).map((o) => [o.person, o.symptom, o.source_text])
      : 0;
    const extra = Object.fromEntries(Object.entries(intake).filter(([key]) => !WIRE_INTAKE_KEYS.has(key)));
    return [record.id, record.recordedAt, record.source, record.patientConfirmed, record.transcript, symptoms,
      intake.medications, intake.allergies, maybe(intake, "medical_history"), others, intake.unrecognized_fragments,
      intake.needs_user_confirmation, Object.keys(extra).length ? extra : 0];
  });
  const g = h.recordGroup;
  return {
    f: "mmh", v: h.version, i: h.handoffId, c: h.createdAt, t: h.transport, x: h.transcriptIncluded,
    g: [g.id, g.firstRecordedAt, g.lastRecordedAt, g.recordCount, g.patientConfirmed], p: h.profile,
    o: h.provenance.clinicallyVerified, r: records, n: COUNT_KEYS.map((key) => h.counts[key]), d: h.contentDigest,
  } as Json;
}
