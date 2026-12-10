// Fixes words the recognizer heard a letter or two off from a symptom or medicine the app knows
// ("암옥시실린" → "아목시실린", "야레르기" → "알레르기"), 2026-12-06 user request. Word lists given to the recognizer
// itself broke other sentences (HANDOFF 2026-10-07, 10-09), so this works on the written text afterwards.
import { KNOWN_MEDICATION_SOURCE } from "../intake/extractor.ts";

const HANGUL = /^[가-힣]+$/;
// Medicine and allergy names only, three syllables at least. Symptom words are said bent ("어지러운", "올라와요") and
// were turned into their names ("어지러움", "올라왔요") in 27 of the 983 golden sentences, so they are left alone;
// a two-syllable name is a letter away from too many everyday words.
// Also the doctor's diagnosis and test words the quick captions bent ("편도통", "하우생제", 2026-12-10), nouns that are
// not said bent; not 호흡기 ("호흡이") or 전해질 ("전해 줄게요"), a letter from everyday words.
const MEDICAL = ["편두통", "위장염", "장염", "항생제", "심전도", "엑스레이", "산소포화도", "과민반응", "이상반응", "응급실", "소염제", "해열제", "진통제"];
const TERMS = [...new Set([...KNOWN_MEDICATION_SOURCE.split("|"), "알레르기", "페니실린", "아목시실린", "세팔로스포린", ...MEDICAL])]
  .filter((term) => HANGUL.test(term) && term.length >= 3);

// The particle after a replaced name follows its last syllable: 타이레노를 → 타이레놀을.
const PARTICLES: Array<[string, string]> = [["을", "를"], ["이", "가"], ["은", "는"], ["과", "와"], ["으로", "로"], ["이랑", "랑"]];
function withParticle(term: string, rest: string): string {
  const closed = (term.charCodeAt(term.length - 1) - 0xac00) % 28 !== 0;
  for (const [after, open] of PARTICLES) {
    if (rest.startsWith(after) || rest.startsWith(open)) {
      const said = rest.startsWith(after) ? after : open;
      return term + (closed ? after : open) + rest.slice(said.length);
    }
  }
  return term + rest;
}

// Letters as heard: a final consonant is the same letter as a first one (암옥 and 아목 sound alike), a silent first ㅇ
// is dropped, and a double final is its two letters.
const FIRST = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
const VOWEL = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ";
const FINAL = ["", "ㄱ", "ㄲ", "ㄱㅅ", "ㄴ", "ㄴㅈ", "ㄴㅎ", "ㄷ", "ㄹ", "ㄹㄱ", "ㄹㅁ", "ㄹㅂ", "ㄹㅅ", "ㄹㅌ", "ㄹㅍ", "ㄹㅎ",
  "ㅁ", "ㅂ", "ㅂㅅ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"];
export const letters = (text: string) => [...text].flatMap((syllable) => {
  const code = syllable.charCodeAt(0) - 0xac00;
  if (code < 0 || code > 11171) return [syllable];
  const first = FIRST[Math.floor(code / 588)];
  return [...(first === "ㅇ" ? "" : first), VOWEL[Math.floor(code / 28) % 21], ...FINAL[code % 28]];
});
const TERM_LETTERS = TERMS.map((term) => ({ term, letters: letters(term) }));

export function distance(a: string[], b: string[]): number {
  let row = b.map((_, i) => i + 1);
  for (let i = 0; i < a.length; i++) {
    const next = [i + 1];
    for (let j = 0; j < b.length; j++) {
      next.push(Math.min(row[j] + 1, next[j] + 1, (j ? row[j - 1] : i) + (a[i] === b[j] ? 0 : 1)));
    }
    row = next.slice(1);
  }
  return row[b.length - 1] ?? a.length;
}

// Medicine names the PC's Qwen3-ASR wrote in English letters, whole or after a Korean start ("암oxicillin", 2026-12-10
// 진료 대화 v6), so the medicine rules (Korean names) missed them. Only names the app knows in Korean.
const ENGLISH: Record<string, string> = {
  tylenol: "타이레놀", acetaminophen: "아세트아미노펜", ibuprofen: "이부프로펜", advil: "애드빌", aspirin: "아스피린",
  amoxicillin: "아목시실린", augmentin: "오구멘틴", cefaclor: "세파클러", clarithromycin: "클래리스로마이신",
  penicillin: "페니실린", cephalosporin: "세팔로스포린", zyrtec: "지르텍", allegra: "알레그라", loperamide: "로페라마이드",
  nexium: "넥시움", metformin: "메트포르민", lipitor: "리피토", norvasc: "노바스크", warfarin: "와파린", eliquis: "엘리퀴스",
  synthroid: "씬지로이드", prednisolone: "프레드니솔론", insulin: "인슐린", ventolin: "벤토린", symbicort: "심비코트",
  naproxen: "나프록센", celebrex: "쎄레브렉스", ultracet: "울트라셋", tramadol: "트라마돌", tamiflu: "타미플루",
  claritin: "클라리틴", dulcolax: "둘코락스", januvia: "자누비아", janumet: "자누메트", diabex: "다이아벡스", amaryl: "아마릴",
  trajenta: "트라젠타", forxiga: "포시가", jardiance: "자디앙", crestor: "크레스토", plavix: "플라빅스", xarelto: "자렐토",
  zolpidem: "졸피뎀", stilnox: "스틸녹스", xanax: "자낙스", lexapro: "렉사프로",
};

function fromEnglish(word: string): string | null {
  const found = word.match(/^([가-힣]{0,3})([A-Za-z]{4,})(.*)$/);
  if (!found) return null;
  const latin = found[2].toLowerCase();
  // The whole name, or its end once the Korean start took its first letters ("암" + "oxicillin").
  const name = Object.keys(ENGLISH).find((english) => english === latin || (found[1] && latin.length >= 5 && english.endsWith(latin)));
  return name ? withParticle(ENGLISH[name], found[3]) : null;
}

/** One spoken word (no spaces): its start replaced by the nearest known name, or as it was. */
function fixWord(word: string): string {
  const english = fromEnglish(word);
  if (english) return english;
  const syllables = word.match(/^[가-힣]+/)?.[0] ?? "";
  if (syllables.length < 3 || TERMS.some((term) => syllables.startsWith(term))) return word;
  let best: { term: string; cut: number; d: number } | null = null;
  let tie = false;
  for (const { term, letters: target } of TERM_LETTERS) {
    // Short names only at the same length and one letter off: "아니에요" is two letters from 아스피린 once the silent
    // ㅇ goes (golden sentences, 2026-12-06).
    const long = term.length >= 5;
    const limit = long ? 2 : 1;
    for (const cut of long ? [term.length - 1, term.length, term.length + 1] : [term.length]) {
      if (cut < 3 || cut > syllables.length) continue;
      const d = distance(letters(syllables.slice(0, cut)), target);
      if (d > limit) continue;
      if (!best || d < best.d) { best = { term, cut, d }; tie = false; }
      else if (d === best.d && term !== best.term) tie = true;
    }
  }
  return best && !tie ? withParticle(best.term, word.slice(best.cut)) : word;
}

// "통증은 10점 만점에 몇 점이에요?" written "성적은 10점 만점에" by Qwen3-ASR on 4 of 8 role-play results (2026-12-10).
// Only these heard forms and only before "N점 만점": "두통은 10점 만점에" is right as it is.
const PAIN_SCALE = /(?<![가-힣])(?:성적|성증|통정|동증|통쯩)(?=(?:은|이|는)\s*(?:10|십)\s*점\s*만점)/g;

export function fixSoundAlike(text: string): string {
  return text.replace(PAIN_SCALE, "통증").split(/(\s+)/).map((part) => (/\s/.test(part) ? part : fixWord(part))).join("");
}
