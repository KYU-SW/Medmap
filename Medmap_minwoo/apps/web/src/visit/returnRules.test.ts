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
      .toEqual([{ sentence: "열이 39도 넘거나 숨이 차면 바로 다시 오세요.", part: "열이 39도 넘거나 숨이 차면 바로 다시 오세요.", reason: "지금 기록한 체온 39.5℃" }]);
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

  it("shows only the return sentence of a long unpunctuated turn, and not a symptom only asked about", () => {
    const turn = "네 앉으세요 언제부터 배가 아프셨어요 속이 메스껍거나 구토한 적은 있으세요 약 알레르기는 없으세요 " +
      "탈수가 생기지 않도록 물을 조금씩 자주 드세요 구토가 계속되거나 복통이 더 심해지면 다시 오세요 " +
      "피가 섞인 변을 보거나 물도 마시지 못하면 바로 진료 받으셔야 합니다";
    const talk: VisitFollowUp = { visitedAt: visit.visitedAt, rules: returnRulesOf([turn]), medicineDays: null, symptoms: [] };
    const [alert] = followUpAlerts([talk, talk], [{ name: "복통", status: "present" }], day(1));
    expect(followUpAlerts([talk, talk], [{ name: "복통", status: "present" }], day(1))).toHaveLength(1);
    expect(alert).toEqual({ sentence: turn, part: "구토가 계속되거나 복통이 더 심해지면 다시 오세요", reason: "지금 기록한 복통" });
    expect(followUpAlerts([talk], [{ name: "메스꺼움", status: "present" }], day(1))).toEqual([]);
  });
});
