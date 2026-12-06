import { describe, expect, it } from "vitest";
import { dangerHints } from "./dangerHints";

const none = { symptoms: [], others_symptoms: [] };

describe("dangerHints", () => {
  it.each([
    "말이 자꾸 꼬여요",
    "기침할 때 피가 섞여 나와요",
    "한쪽 팔에 힘이 안 들어가요",
    "어지러워서 그대로 주저앉았어요",
    "변이 까만 색으로 나와요",
  ])("shows %s when the rules read nothing", (said) => {
    expect(dangerHints(said, none)).toEqual([said]);
  });

  it.each([
    "정확히 어디인지 말하기는 어렵지만",
    "정말 힘들어요",
    "다리에 쥐가 나서 근육 경련 같아요",
    "콧물이 나고 목이 칼칼해요",
  ])("leaves %s alone", (said) => {
    expect(dangerHints(said, none)).toEqual([]);
  });

  it("is quiet once the rules read the danger symptom, present or not", () => {
    const read = { symptoms: [{ name: "흉통", source_text: "가슴이 아프" }], others_symptoms: [] };
    expect(dangerHints("가슴이 아프진 않아요", read)).toEqual([]);
  });

  it("still shows a clause read only as another symptom", () => {
    const read = { symptoms: [{ name: "기침", source_text: "기침" }], others_symptoms: [] };
    expect(dangerHints("기침할 때 피가 섞여 나와요", read)).toEqual(["기침할 때 피가 섞여 나와요"]);
  });
});
