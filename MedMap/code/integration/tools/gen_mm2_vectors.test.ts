import { writeFileSync } from "node:fs";
import { buildClinicalHandoff, sealHandoff } from "~/medmap-team/MedMap/apps/web/src/clinicalHandoff";
import { extractIntake } from "~/medmap-team/MedMap/apps/web/src/intake/extractor";

const NUMBER = "4821-0937-5562";
function saved(id: string, createdAt: string, text: string) {
  const intake = extractIntake(text, createdAt.slice(0, 10));
  return { id, recordGroupId: "group-1", createdAt, transcript: text, intake };
}
it("gen", async () => {
  const cases: Record<string, any> = {};
  const recs = [
    saved("r1", "2026-11-20T09:00:00.000Z", "어제부터 숨이 차고 기침이 나요. 열은 없어요. 가슴이 아픈지는 잘 모르겠어요. 만성 폐쇄성 폐질환이 있어요."),
    saved("r2", "2026-11-21T09:00:00.000Z", "숨찬 게 더 심해졌어요. 다리가 부었어요."),
  ];
  const profiles: Record<string, any> = {
    full: { age: 68, sex: "male", smoking: "former" },
    noage: { sex: "female" },
  };
  for (const [name, profile] of Object.entries(profiles)) {
    for (const transport of ["qr", "encrypted_file"] as const) {
      const h = await buildClinicalHandoff(recs, { id: "group-1", profile }, { transport, handoffId: `hid-${name}-${transport}`, now: new Date("2026-11-21T10:00:00.000Z") });
      cases[`${name}_${transport}`] = { sealed: await sealHandoff(h, NUMBER), handoff: h };
    }
  }
  writeFileSync(process.env.OUT!, JSON.stringify({ number: NUMBER, cases }, null, 1));
}, 60000);
