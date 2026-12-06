import { describe, expect, it } from "vitest";
import { buildSymptomEpisodes } from "../symptomEpisodes";
import { record, symptom } from "../testRecords";
import { buildVisitSummary } from "../visitSummary";
import { askedSymptoms } from "./askedSymptoms";
import { byRank, checkAgainstPrevisit } from "./previsitCheck";

const records = [
  record("a", "2026-12-01T09:00:00.000Z", [symptom("두통"), symptom("가슴 답답함"), symptom("기침")],
    { medications: ["혈압약"], allergies: ["페니실린"] }),
  record("b", "2026-12-02T09:00:00.000Z", [symptom("흉통", { status: "uncertain" }), symptom("두통")]),
];
const summary = buildVisitSummary(records, buildSymptomEpisodes(records));
const state = (items: ReturnType<typeof checkAgainstPrevisit>) =>
  Object.fromEntries(items.map((item) => [item.name, [item.state, item.important]]));

describe("checkAgainstPrevisit", () => {
  it("finds what was recorded before the visit and never came up", () => {
    const items = checkAgainstPrevisit(summary,
      "사흘 전부터 머리가 아파요. 기침은 이제 안 해요. 혈압약 먹고 있어요.",
      "어떻게 오셨어요? 해열제 사흘 치 드릴게요. 하루 세 번 식후에 드세요.", true);
    expect(state(items)).toEqual({
      두통: ["talked", false],
      "가슴 답답함": ["unsaid", false],
      기침: ["denied", false],
      흉통: ["unsaid", true], // a danger sign recorded as unsure, never asked about
      혈압약: ["talked", false],
      페니실린: ["unsaid", true], // an allergy unsaid while a medicine was prescribed
    });
  });

  it("keeps a symptom the doctor only asked about apart from one the patient answered", () => {
    const items = checkAgainstPrevisit(summary, "네.", "가슴이 답답하지는 않아요? 가슴 통증은요?", false);
    expect(state(items)["가슴 답답함"][0]).toBe("asked");
    expect(state(items)["흉통"][0]).toBe("asked");
    expect(state(items)["페니실린"]).toEqual(["unsaid", false]);
    const lines = [{ speaker: "doctor" as const, text: "두통이나 기침은 없으세요?" }, { speaker: "patient" as const, text: "둘 다 없어요." }];
    const answered = checkAgainstPrevisit(summary, "둘 다 없어요.", lines[0].text, false, askedSymptoms(lines));
    expect(state(answered).두통[0]).toBe("denied");
  });

  it("puts allergies, then danger signs, then severe symptoms, then medicines, then the rest", () => {
    const more = [...records, record("c", "2026-12-03T09:00:00.000Z", [symptom("복통", { severity: "심함", trend: "worsening" })])];
    const items = checkAgainstPrevisit(buildVisitSummary(more, buildSymptomEpisodes(more)), "", "", false);
    const order = [...items].sort(byRank).map((item) => item.name);
    expect(order[0]).toBe("페니실린");
    expect(order.indexOf("흉통")).toBeLessThan(order.indexOf("복통"));
    expect(order.indexOf("복통")).toBeLessThan(order.indexOf("혈압약"));
    expect(order.indexOf("혈압약")).toBeLessThan(order.indexOf("기침"));
  });

  it("has nothing to check without records", () => {
    expect(checkAgainstPrevisit(null, "머리가 아파요", "", false)).toEqual([]);
  });
});
