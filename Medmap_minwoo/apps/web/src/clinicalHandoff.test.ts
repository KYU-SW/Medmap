import { describe, expect, it } from "vitest";
import { buildHandoff, canonical, contentDigest, countHandoff, toWire, type ClinicalHandoffV2 } from "./clinicalHandoff";
import { openHandoff, sealHandoff } from "./qrCrypto";
import type { StoredIntakeRecord } from "./recordStorage";
// Synthetic vectors sealed by the team's TypeScript (KYU-SW/Medmap MedMap/code/integration/fixtures, 2026-12-10).
import vectors from "./testdata/mm2_vectors_synthetic.json";

const NUMBER = vectors.number;

describe("MM2 matches the team's vectors", () => {
  for (const [name, prefix] of [["full_qr", "MM2."], ["full_encrypted_file", "MM2F."], ["noage_qr", "MM2."]] as const) {
    it(`${name}: same wire, counts and digest as the team made`, async () => {
      const { sealed, handoff } = vectors.cases[name] as unknown as { sealed: string; handoff: ClinicalHandoffV2 };
      const theirs = JSON.parse(await openHandoff(prefix, sealed, NUMBER));
      expect(canonical(toWire(handoff))).toBe(canonical(theirs));
      expect(countHandoff(handoff.records)).toEqual(handoff.counts);
      expect(await contentDigest(handoff)).toBe(handoff.contentDigest);
    });
  }
});

const record = (id: string, createdAt: string, intake: Partial<StoredIntakeRecord["intake"]>): StoredIntakeRecord => ({
  id, createdAt, transcript: "말한 그대로",
  intake: { symptoms: [], medications: [], allergies: [], unrecognized_fragments: [], needs_user_confirmation: false, ...intake },
});

describe("buildHandoff", () => {
  it("orders records, keeps only known symptom keys, drops empty profile values and seals as MM2", async () => {
    const records = [
      record("b", "2026-12-02T09:00:00.000Z", { symptoms: [{ name: "발열", status: "absent", body_site: null, onset: null,
        severity: null, source_text: "열은 없", was_present: true }] }),
      record("a", "2026-12-01T09:00:00.000Z", { symptoms: [{ name: "기침", status: "present", body_site: null, onset: "어제",
        severity: null, trend: "worsening", source_text: "기침", details: ["밤에 심함"] }], medications: ["타이레놀"] }),
    ];
    const h = await buildHandoff(records, "g1", { age: 40, sex: null, smoking: "never" }, "qr");
    expect(h.records.map((r) => r.id)).toEqual(["a", "b"]);
    expect(h.records.every((r) => r.transcript === null)).toBe(true);
    expect(h.profile).toEqual({ age: 40, smoking: "never" });
    expect(h.recordGroup).toMatchObject({ firstRecordedAt: "2026-12-01T09:00:00.000Z", recordCount: 2 });
    expect(h.counts).toMatchObject({ symptomObservations: 2, present: 1, absent: 1, medications: 1 });
    const fever = (h.records[1].intake as { symptoms: Record<string, unknown>[] }).symptoms[0];
    expect(fever).not.toHaveProperty("was_present");
    expect(fever.details).toEqual(["전에 있었음"]);

    const sealed = await sealHandoff("MM2.", JSON.stringify(toWire(h)), "1234-5678-9012");
    expect(sealed.startsWith("MM2.")).toBe(true);
    expect(JSON.parse(await openHandoff("MM2.", sealed, "123456789012"))).toEqual(toWire(h));
    await expect(openHandoff("MM2F.", "MM2F." + sealed.slice(4), "123456789012")).rejects.toThrow();
  });
});
