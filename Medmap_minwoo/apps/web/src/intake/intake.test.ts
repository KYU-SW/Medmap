import { writeFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { extractIntake } from "./extractor";
import golden from "./golden.json";

type Case = { text: string; reference_date: string | null; result: unknown };
const cases = golden as Case[];

// golden.json holds every sentence the rules were tested and scored with (first made from the Python rules and their
// ~450 tests before they were removed on 2026-10-15; the tests' names and notes are in Git history) and the approved
// result. Every one must read the same way. A rule changed for a reason gets its own named test here as well.
//
// After changing a rule on purpose, or adding a sentence (an entry with "result": null), check the failures, then
// write the new results with: UPDATE_GOLDEN=1 corepack pnpm test  (and review the golden.json diff before committing).
if (process.env.UPDATE_GOLDEN) {
  writeFileSync(
    new URL("./golden.json", import.meta.url),
    `${JSON.stringify(cases.map((item) => ({ ...item, result: extractIntake(item.text, item.reference_date) })), null, 1)}\n`,
  );
}

describe("extractIntake", () => {
  it.each(cases.map((item) => [item.text, item] as const))("%s", (_, item) => {
    expect(extractIntake(item.text, item.reference_date)).toEqual(item.result);
  });
});

describe("symptoms feared, not had (2026-12-10)", () => {
  const names = (text: string) => extractIntake(text).symptoms.map((symptom) => `${symptom.name}:${symptom.status}`);
  it.each([
    ["열이 날까 봐 걱정돼요", []],
    ["두통이 올까 봐 커피를 끊었어요", []],
    ["열이 나서 독감일까 봐 왔어요", ["발열:present"]],
    ["배가 아파서 맹장일까 봐 걱정돼요", ["복통:present"]],
    ["기침이 나올까 봐 말을 못 하겠어요 계속 기침이 나요", ["기침:present"]],
  ])("%s", (text, want) => expect(names(text)).toEqual(want));
});

describe("had before, and said but not had (2026-12-10)", () => {
  const read = (text: string) => extractIntake(text);
  it("keeps that a symptom gone now was there", () => {
    expect(read("어제는 열이 났는데 지금은 열이 없어요").symptoms[0]).toMatchObject({ name: "발열", status: "absent", was_present: true });
    expect(read("열이나 콧물 콧물은 없어요").symptoms.some((symptom) => symptom.was_present)).toBe(false);
    expect(read("배는 원래 안 아파요").symptoms[0].was_present).toBeUndefined();
  });
  it("keeps feared and conditional symptoms apart", () => {
    expect(read("열이 날까 봐 걱정돼요").not_had).toEqual([{ name: "발열", kind: "hypothetical", source_text: expect.any(String) }]);
    expect(read("열이 나면 해열제 먹으라고 하셨어요")).toMatchObject({ symptoms: [], not_had: [{ name: "발열", kind: "conditional" }] });
    expect(read("우유 먹으면 설사해요").symptoms[0]).toMatchObject({ name: "설사", status: "present" });
  });
});
