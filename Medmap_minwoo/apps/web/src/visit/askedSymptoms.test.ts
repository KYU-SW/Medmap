import { describe, expect, it } from "vitest";
import { askedChanges, askedSymptoms, talkSymptoms } from "./askedSymptoms";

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

  it("reads a bent symptom word in a how-many question when it sounds like one symptom only (2026-12-10)", () => {
    expect(statusOf(talk("토토는 몇 번 정도 하셨어요?", "밤에 두 번 했어요."))).toEqual({ 구토: ["present", "presupposed"] });
    expect(askedSymptoms(talk("두토는 몇 번 하셨어요?", "두 번요."))).toEqual([]);
    expect(askedSymptoms(talk("토요일에는 몇 번 오셨어요?", "한 번요."))).toEqual([]);
    expect(statusOf(talk("여든 있었나요?", "어제 저녁에는 38.5도였어요."))).toEqual({ 발열: ["present", "short_answer"] });
    expect(askedSymptoms(talk("여름에는 어디 다녀오셨어요?", "제주도요."))).toEqual([]);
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

describe("answers with more than 네·아니요 (2026-12-10, Codex dialogs)", () => {
  it("reads a 네·아니요 followed by a clause, a gone-now answer and a doubt", () => {
    expect(statusOf(talk("소변 볼 때 아프세요?", "네, 아프지는 않습니다."))).toMatchObject({ 배뇨통: ["absent", "short_answer"] });
    expect(statusOf(talk("청력이 떨어진 느낌도 있나요?", "예, 말소리가 전보다 작게 들려요."))).toMatchObject({ "청력 저하": ["present", "short_answer"] });
    expect(askedSymptoms(talk("코피도 났어요?", "어젯밤에 조금 났는데 지금은 완전히 멎었습니다."))[0]).toMatchObject({ name: "코피", status: "absent", was_present: true });
    expect(statusOf(talk("손이 떨리기도 합니까?", "그건 잘 모르겠어요."))).toMatchObject({ 떨림: ["uncertain", "short_answer"] });
    expect(statusOf(talk("혼란스러운 증상은 없으시죠?", "네."))).toMatchObject({ 혼란: ["absent", "short_answer"] });
    // a 네 to a negative question with more said stays for the doctor to read
    expect(statusOf(talk("두통은 없으세요?", "네 그런데 어지러워요."))).not.toMatchObject({ 두통: ["present", "short_answer"] });
  });

  it("asks about the symptom the answer names when it starts like a word of the question", () => {
    expect(statusOf(talk("잇몸에서 피도 납니까?", "양치할 때마다 잇몸 출혈이 있어요."))).toHaveProperty("잇몸 출혈");
    expect(statusOf(talk("잠은 잘 주무세요?", "기침 때문에 잘 못 자요."))).not.toHaveProperty("기침");
  });
});

describe("talkSymptoms", () => {
  it("reads each patient line on its own and adds what answers settle", () => {
    const { symptoms } = talkSymptoms(talk(
      "코피는요?", "어제 코피가 났어요.",
      "지금은요?", "지금은 코피 안 나요.",
      "다리 붓기는요?", "부종은 없어요.",
      "떨림은요?", "떨림이 있는지는 잘 모르겠어요.",
      "화장실에 자주 가기도 합니까?", "예, 밤에도 서너 번 갑니다.",
    ));
    const byName = Object.fromEntries(symptoms.map((s) => [s.name, [s.status, s.was_present ?? false]]));
    expect(byName).toMatchObject({ 코피: ["absent", true], 부종: ["absent", false] });
  });
});

describe("two asked at once and plain endings (2026-12-10, second Codex set)", () => {
  it("reads each part of the answer for its part of the question", () => {
    expect(statusOf(talk("땀이 많이 나거나 두근거림도 있나요?", "밤에 땀은 많이 나고 두근거림은 가끔요."))).toMatchObject({ "땀 과다": ["present", "short_answer"] });
    expect(statusOf(talk("열이나 오한은 없으세요?", "네."))).toMatchObject({ 발열: ["absent", "short_answer"], 오한: ["absent", "short_answer"] });
    expect(statusOf(talk("배뇨통과 빈뇨가 지금도 있나요?", "네, 둘 다 있어요."))).toMatchObject({ 배뇨통: ["present", "short_answer"], 빈뇨: ["present", "short_answer"] });
  });
  it("reads plain endings", () => {
    expect(statusOf(talk("지금도 관절 통증이 있으세요?", "있지. 조금 있어."))).toMatchObject({ "관절 통증": ["present", "short_answer"] });
    expect(statusOf(talk("소변에 피가 보이나요?", "그런 건 없어."))).toMatchObject({ 혈뇨: ["absent", "short_answer"] });
  });
});

describe("in the order said (2026-12-10, second Codex set)", () => {
  it("reads a later 'fine now' answer as had, gone now", () => {
    const { symptoms } = talkSymptoms(talk("숨쉬기가 언제 불편해요?", "달리기만 하면 숨이 차요.", "지금도 호흡곤란이 있나요?", "지금은 괜찮아요."));
    expect(symptoms.find((s) => s.name === "호흡곤란")).toMatchObject({ status: "absent", was_present: true });
  });
  it("keeps a doubt after a comma with its part", () => {
    expect(askedSymptoms(talk("숨이 차거나 가슴이 답답하지는 않으세요?", "어제는 둘 다 있었는데 지금은 없어요."))[0]).toMatchObject({ status: "absent", was_present: true });
    expect(statusOf(talk("숨이 차거나 가슴이 답답하지는 않으세요?", "숨은 안 차. 가슴은, 음, 잘 모르겠어."))).toMatchObject({ "가슴 답답함": ["uncertain", "short_answer"] });
  });
});

describe("a guardian speaking for the patient (2026-12-10)", () => {
  const names = (...pairs: string[]) => talkSymptoms(talk(...pairs)).symptoms.filter((s) => s.status === "present").map((s) => s.name);
  it("counts what a guardian who says who they are tells of the patient", () => {
    expect(names("요즘 어떠세요?", "엄마인데요. 아이가 얼굴이 창백하고 자꾸 피곤하대요.")).toEqual(expect.arrayContaining(["창백함", "피로"]));
    expect(names("어디가 부으세요?", "딸인데요. 어머니 발목이 아침저녁으로 많이 부어요.")).toContain("부종");
  });
  it("not a family member's own, nor the guardian's", () => {
    expect(names("다른 건요?", "참, 엄마는 며칠째 변비가 심하대요.")).not.toContain("변비");
    expect(names("다른 건요?", "저는 엄마인데 저도 요즘 어지러워요.")).not.toContain("어지러움");
  });
  it("reads an answer in its own words and a plain 응", () => {
    expect(statusOf(talk("시야가 흐려지거나 손발이 저린가요?", "눈은 가끔 흐리고 저림은 없어요."))).toMatchObject({ "시야 이상": ["present", "short_answer"], 저림: ["absent", "named"] });
  });
});
