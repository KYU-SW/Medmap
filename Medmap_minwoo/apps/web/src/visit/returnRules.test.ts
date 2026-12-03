import { describe, expect, it } from "vitest";
import { followUpAlerts, medicineDaysOf, returnRulesOf, type VisitFollowUp } from "./returnRules";

describe("returnRulesOf", () => {
  it("reads a temperature, symptoms and days from the doctor's return conditions", () => {
    expect(returnRulesOf([
      "열이 39도 넘거나 숨이 차면 바로 다시 오세요.",
      "사흘 뒤에도 안 나으면 다시 오시고요.",
      "다음 주에 검사 결과 보러 오세요.",
    ])).toEqual([
      { sentence: "열이 39도 넘거나 숨이 차면 바로 다시 오세요.", symptoms: ["호흡곤란"], feverAt: 39, days: null },
      { sentence: "사흘 뒤에도 안 나으면 다시 오시고요.", symptoms: [], feverAt: null, days: 3 },
    ]);
  });

  it("reads how many days of medicine were given", () => {
    expect(medicineDaysOf(["해열제랑 소염제 사흘 치 드릴게요."])).toBe(3);
    expect(medicineDaysOf(["5일분 처방해 드릴게요."])).toBe(5);
    expect(medicineDaysOf(["하루 세 번 식후에 드세요."])).toBeNull();
  });
});

describe("followUpAlerts", () => {
  const visit: VisitFollowUp = {
    visitedAt: "2026-12-03T09:00:00.000Z",
    rules: returnRulesOf(["열이 39도 넘거나 숨이 차면 바로 다시 오세요.", "사흘 뒤에도 안 나으면 다시 오시고요."]),
    medicineDays: 3,
    symptoms: ["발열", "기침"],
  };
  const day = (n: number) => new Date(Date.parse(visit.visitedAt) + n * 86_400_000);

  it("meets a high temperature and a named symptom the next day", () => {
    expect(followUpAlerts([visit], [{ name: "발열", status: "present", severity: "39.5℃" }], day(1)))
      .toEqual([{ sentence: "열이 39도 넘거나 숨이 차면 바로 다시 오세요.", reason: "지금 기록한 체온 39.5℃" }]);
    expect(followUpAlerts([visit], [{ name: "호흡곤란", status: "present" }], day(1))).toHaveLength(1);
    expect(followUpAlerts([visit], [{ name: "발열", status: "present", severity: "38.2℃" }], day(1))).toEqual([]);
    expect(followUpAlerts([visit], [{ name: "호흡곤란", status: "absent" }], day(1))).toEqual([]);
  });

  it("after the days and the medicine run out, minds a symptom from the visit that is still there", () => {
    const alerts = followUpAlerts([visit], [{ name: "기침", status: "present" }], day(4));
    expect(alerts.map((alert) => alert.reason)).toEqual(["진료 4일 뒤에도 기침", "약을 다 먹을 때가 지났는데 지금도 기침"]);
    expect(followUpAlerts([visit], [{ name: "기침", status: "present" }], day(2))).toEqual([]);
    expect(followUpAlerts([visit], [{ name: "기침", status: "present" }], day(40))).toEqual([]);
  });
});
