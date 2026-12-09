import { describe, expect, it } from "vitest";
import { askedChanges, askedSymptoms } from "./askedSymptoms";

const talk = (...pairs: string[]) => pairs.map((text, i) => ({ speaker: i % 2 ? "patient" as const : "doctor" as const, text }));
const statusOf = (lines: ReturnType<typeof talk>) => Object.fromEntries(askedSymptoms(lines).map((s) => [s.name, [s.status, s.how]]));

describe("askedSymptoms", () => {
  it("reads one denial for every symptom asked together", () => {
    expect(statusOf(talk("두통이나 발열, 기침은 없으세요?", "네, 그런 건 전혀 없어요."))).toEqual({
      두통: ["absent", "grouped_denial"], 발열: ["absent", "grouped_denial"], 기침: ["absent", "grouped_denial"],
    });
  });

  it("takes a how-many question as the symptom being there", () => {
    expect(statusOf(talk("구토는 몇 번 하셨어요?", "어제 두 번 했어요."))).toEqual({ 구토: ["present", "presupposed"] });
  });

  it("reads each symptom the answer names", () => {
    expect(statusOf(talk("설사나 열은 없으세요?", "설사는 오늘 두 번 했는데 열은 없었어요."))).toEqual({
      설사: ["present", "named"], 발열: ["absent", "named"],
    });
  });

  it("leaves a bare yes unresolved and does not take advice for a question", () => {
    expect(statusOf(talk("기침은 언제부터 하셨어요?", "네."))).toEqual({ 기침: ["unresolved", undefined] });
    expect(askedSymptoms(talk("열이 39도 넘으면 다시 오세요.", "네."))).toEqual([]);
  });

  it("reads a short answer to a yes-no question about one symptom (2026-12-10)", () => {
    expect(statusOf(talk("열은 없으셨어요?", "있었어요."))).toEqual({ 발열: ["present", "short_answer"] });
    expect(statusOf(talk("구토는 하셨어요?", "아니요 안 했어요."))).toEqual({ 구토: ["absent", "short_answer"] });
    expect(statusOf(talk("설사는 없으세요?", "네."))).toEqual({ 설사: ["absent", "short_answer"] });
    expect(askedSymptoms(talk("설사는 없으세요?", "네."))[0].confirm).toBe(true);
    expect(askedSymptoms(talk("구토는 하셨어요?", "아니요 안 했어요."))[0].confirm).toBeUndefined();
    expect(statusOf(talk("설사는 없으세요?", "아니요."))).toEqual({ 설사: ["unresolved", undefined] });
    expect(statusOf(talk("콧물은 나세요?", "네."))).toEqual({ 콧물: ["present", "short_answer"] });
    expect(statusOf(talk("기침은 지금도 있으세요?", "있었어요."))).toEqual({ 기침: ["unresolved", undefined] });
    expect(statusOf(talk("숨이 차지는 않으세요?", "그건 잘 모르겠어요."))).toEqual({ 호흡곤란: ["uncertain", "short_answer"] });
    expect(statusOf(talk("열은 있었나요?", "어제 저녁에는 38.5도였어요."))).toEqual({ 발열: ["present", "short_answer"] });
    expect(statusOf(talk("구토도 하셨나요?", "어제 두 번 했어요."))).toEqual({ 구토: ["present", "short_answer"] });
  });

  it("reads a symptom word STT bent in the question when the answer names it (2026-12-10)", () => {
    expect(statusOf(talk("코토나 복통은 없으세요?", "속이 조금 메스껍긴 한데 토하거나 배가 아프진 않아요.")))
      .toMatchObject({ 구토: ["absent", "named"], 복통: ["absent", "named"] });
    expect(statusOf(talk("배침은 어떠세요?", "어제부터 기침이 더 심해졌어요."))).toMatchObject({ 기침: ["present", "named"] });
    // the answer must name it: a bent word alone could be either of two symptoms
    expect(askedSymptoms(talk("두토는 지금도 있으세요?", "지금은 괜찮아요."))).toEqual([]);
    // and the question must sound like it
    expect(statusOf(talk("잠은 잘 주무세요?", "기침 때문에 잘 못 자요."))).not.toHaveProperty("기침");
  });

  it("takes 둘 다 없어요 for both when STT spoiled one of the two", () => {
    expect(statusOf(talk("두통이나 부통은 없으세요?", "네 둘 다 없어요."))).toEqual({ 두통: ["absent", "grouped_denial"] });
  });
});

describe("askedChanges", () => {
  const visit = { createdAt: "2026-12-01T09:00:00.000Z", lines: talk("숨이 차거나 기침은 없으세요?", "둘 다 없어요.") };
  const now = new Date("2026-12-03T09:00:00.000Z");

  it("finds a symptom said to be absent at the visit and recorded later", () => {
    expect(askedChanges([visit], [{ name: "호흡곤란", status: "present" }], now).map((change) => change.name)).toEqual(["호흡곤란"]);
  });

  it("follows the patient's correction and ignores old visits and unread answers", () => {
    const edited = { ...visit, askedEdits: [{ name: "호흡곤란", question: "숨이 차거나 기침은 없으세요?", status: "present" as const }] };
    expect(askedChanges([edited], [{ name: "호흡곤란", status: "present" }], now)).toEqual([]);
    expect(askedChanges([visit], [{ name: "기침", status: "present" }], new Date("2027-01-20T09:00:00.000Z"))).toEqual([]);
    const unread = { ...visit, lines: talk("숨이 차세요?", "네.") };
    expect(askedChanges([unread], [{ name: "호흡곤란", status: "present" }], now)).toEqual([]);
  });
});
