import type { StoredIntakeRecord } from "./recordStorage";
import { detailedSite } from "./symptomOptions";

type StoredSymptom = StoredIntakeRecord["intake"]["symptoms"][number];

export type SymptomEpisode = {
  id: string;
  name: string;
  status: "active" | "resolved";
  startedAt: string;
  lastRecordedAt: string;
  endedAt: string | null;
  statedOnset: string | null;
  statedOnsetDate: string | null;
  // when the onset was said: "2주 전" counts from that day (2026-12-05)
  statedOnsetAt?: string;
  bodySite: string | null;
  peakSeverity: string | null;
  frequencies: string[];
  latestTrend: StoredSymptom["trend"];
  recordCount: number;
  // "누우면 심해짐", "왼팔까지 퍼짐": every one said while it lasted, in the order first said (2026-11-27).
  details: string[];
};

export function severityValue(severity: string | null): number | null {
  if (!severity) return null;
  if (severity === "경미함") return 0.25;
  if (severity === "중간") return 0.5;
  if (severity === "심함") return 0.75;
  // "7/10점 → 4/10점" (then → now): the latest score counts.
  const score = severity.split("→").pop()!.trim().match(/^(\d+)\/(\d+)점$/);
  if (!score) return null;
  const maximum = Number(score[2]);
  return maximum > 0 ? Number(score[1]) / maximum : null;
}

function strongerSeverity(current: string | null, candidate: string | null): string | null {
  if (!current) return candidate;
  if (!candidate) return current;
  const currentValue = severityValue(current);
  const candidateValue = severityValue(candidate);
  if (currentValue === null) return candidate;
  if (candidateValue === null) return current;
  return candidateValue > currentValue ? candidate : current;
}

function startEpisode(
  record: StoredIntakeRecord,
  symptom: StoredSymptom,
  sequence: number,
): SymptomEpisode {
  return {
    id: `${symptom.name}-${record.id}-${sequence}`,
    name: symptom.name,
    status: "active",
    startedAt: record.createdAt,
    lastRecordedAt: record.createdAt,
    endedAt: null,
    statedOnset: symptom.onset,
    statedOnsetDate: symptom.onset_date ?? null,
    statedOnsetAt: record.createdAt,
    bodySite: detailedSite(symptom.body_site),
    peakSeverity: symptom.severity,
    frequencies: symptom.frequency ? [symptom.frequency] : [],
    latestTrend: symptom.trend,
    recordCount: 1,
    details: [...(symptom.details ?? [])],
  };
}

export function buildSymptomEpisodes(records: StoredIntakeRecord[]): SymptomEpisode[] {
  const openEpisodes = new Map<string, SymptomEpisode>();
  const completedEpisodes: SymptomEpisode[] = [];
  let sequence = 0;

  for (const record of [...records].sort((left, right) => left.createdAt.localeCompare(right.createdAt))) {
    for (const symptom of record.intake.symptoms) {
      // "잘 모르겠어요" neither starts nor ends an episode.
      if (symptom.status === "uncertain") continue;
      const open = openEpisodes.get(symptom.name);
      if (symptom.status === "present") {
        if (!open) {
          openEpisodes.set(symptom.name, startEpisode(record, symptom, sequence++));
          continue;
        }
        open.lastRecordedAt = record.createdAt;
        open.recordCount += 1;
        open.peakSeverity = strongerSeverity(open.peakSeverity, symptom.severity);
        if (symptom.frequency && !open.frequencies.includes(symptom.frequency)) {
          open.frequencies.push(symptom.frequency);
        }
        if (symptom.trend) open.latestTrend = symptom.trend;
        for (const detail of symptom.details ?? []) if (!open.details.includes(detail)) open.details.push(detail);
        const site = detailedSite(symptom.body_site);
        if (site && site.length > (open.bodySite?.length ?? 0)) open.bodySite = site;
        if (!open.statedOnset && symptom.onset) {
          open.statedOnset = symptom.onset;
          open.statedOnsetDate = symptom.onset_date ?? null;
          open.statedOnsetAt = record.createdAt;
        }
        continue;
      }

      if (open) {
        open.status = "resolved";
        open.lastRecordedAt = record.createdAt;
        open.endedAt = record.createdAt;
        open.recordCount += 1;
        completedEpisodes.push(open);
        openEpisodes.delete(symptom.name);
      } else if (symptom.was_present) {
        // "어제는 열이 났는데 지금은 없어요" in one record: had and gone, so the doctor sees it among the resolved.
        completedEpisodes.push({ ...startEpisode(record, symptom, sequence++), status: "resolved", endedAt: record.createdAt });
      }
    }
  }

  return [...completedEpisodes, ...openEpisodes.values()].sort((left, right) =>
    right.startedAt.localeCompare(left.startedAt),
  );
}
