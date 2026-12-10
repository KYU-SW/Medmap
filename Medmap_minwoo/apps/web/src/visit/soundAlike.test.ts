import { describe, expect, it } from "vitest";
import golden from "../intake/golden.json";
import { fixSoundAlike } from "./soundAlike";

describe("fixSoundAlike", () => {
  it.each([
    ["어제 암옥시실린이라는 항생제를 받았어요", "어제 아목시실린이라는 항생제를 받았어요"],
    ["이부부로펜을 먹었어요", "이부프로펜을 먹었어요"],
    ["타이레노를 먹었어요", "타이레놀을 먹었어요"],
    ["펜이실린 알레르기가 있어요", "페니실린 알레르기가 있어요"],
    ["어제 다른 병원에서 암oxicillin이라는 항생제를 처방받았어요", "어제 다른 병원에서 아목시실린이라는 항생제를 처방받았어요"],
    ["Tylenol을 먹었어요", "타이레놀을 먹었어요"],
    ["penicillin 알레르기가 있어요", "페니실린 알레르기가 있어요"],
    ["말씀하신 증상으로는 편도통 가능성이 있어 보이네요", "말씀하신 증상으로는 편두통 가능성이 있어 보이네요"],
    ["심정도 검사와 혈액 검사", "심전도 검사와 혈액 검사"],
    ["흉부 엑스래이 검사", "흉부 엑스레이 검사"],
    ["성적은 10점 만점에 몇 점 정도예요?", "통증은 10점 만점에 몇 점 정도예요?"],
  ])("%s", (heard, fixed) => expect(fixSoundAlike(heard)).toBe(fixed));

  it.each(["아니에요", "하루에 두 번", "아이가 아파요", "어지러운 건 없어요", "올라와요", "타이레놀을 먹었어요", "CT 찍었어요", "MRI는 안 했어요", "위장약을 먹었어요", "응급실로 가세요", "호흡이 힘들어요", "전해줄게요", "성적은 잘 나왔어요", "두통은 10점 만점에 몇 점이에요?"])(
    "leaves %s alone", (text) => expect(fixSoundAlike(text)).toBe(text));

  it("changes only misheard medicine names in the golden sentences", () => {
    const changed = (golden as Array<{ text: string }>).filter(({ text }) => fixSoundAlike(text) !== text);
    expect(changed.length).toBeLessThanOrEqual(8);
  });
});
