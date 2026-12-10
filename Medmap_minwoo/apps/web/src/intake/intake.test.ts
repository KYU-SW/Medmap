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

describe("topic then fine, and gone now (2026-12-10, second Codex set)", () => {
  it("reads 'X는 괜찮고' as none and '있었는데 지금은 없어요' as gone", () => {
    const read = extractIntake("불안은 있고 두근거림은 지금은 괜찮아요. 어제 열이 있었는데 지금은 없어요.").symptoms;
    expect(read.find((s) => s.name === "두근거림")?.status).toBe("absent");
    expect(read.find((s) => s.name === "발열")).toMatchObject({ status: "absent", was_present: true });
  });
});

describe("more from the second Codex set (2026-12-10)", () => {
  const status = (text: string, name: string) => extractIntake(text).symptoms.find((s) => s.name === name);
  it("keeps it there when only another part is fine", () => {
    expect(status("손은 부어. 발은 안 붓고.", "부종")?.status).toBe("present");
    expect(status("왼손은 저리고 오른손은 안 저려요.", "저림")?.status).toBe("present");
    expect(status("손이 부었는데 지금은 안 부어요.", "부종")).toMatchObject({ status: "absent", was_present: true });
  });
  it("reads more words and doubts", () => {
    expect(status("제가 코를 너무 크게 곤다고 해서 왔습니다.", "코골이")?.status).toBe("present");
    expect(status("1년에 7킬로그램 늘었습니다.", "체중 증가")?.status).toBe("present");
    expect(status("사흘에 한 번 보고 딱딱해.", "변비")?.status).toBe("present");
    expect(status("배가 부푼 느낌이 있어요.", "복부 팽만")?.status).toBe("present");
    expect(status("복부 팽만인지는 잘 모르겠어요.", "복부 팽만")?.status).toBe("uncertain");
    expect(extractIntake("다시 발작하면 죽을까 봐 걱정돼요.").not_had).toEqual([expect.objectContaining({ name: "경련", kind: "hypothetical" })]);
  });
});

describe("fears a little further on (2026-12-10)", () => {
  it("keeps a feared symptom out, not a real one with a feared cause", () => {
    expect(extractIntake("입술이 파래지는 청색증이 생길까 봐 겁이 나서 왔습니다.").not_had?.[0]).toMatchObject({ name: "청색증", kind: "hypothetical" });
    expect(extractIntake("오래 걸으면 무릎이 부을까 봐 걱정이에요.").not_had?.[0]).toMatchObject({ name: "부종", kind: "hypothetical" });
    expect(extractIntake("기침이 나고 폐렴일까 봐 걱정돼요.").symptoms.map((s) => s.name)).toContain("기침");
    expect(extractIntake("보호자분이 보기에 숨이 멎는 때도 있나요?").symptoms.map((s) => s.name)).toContain("수면 무호흡");
  });
});
