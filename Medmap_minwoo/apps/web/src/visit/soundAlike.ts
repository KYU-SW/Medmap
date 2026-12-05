// Fixes words the recognizer heard a letter or two off from a symptom or medicine the app knows
// ("암옥시실린" → "아목시실린", "야레르기" → "알레르기"), 2026-12-06 user request. Word lists given to the recognizer
// itself broke other sentences (HANDOFF 2026-10-07, 10-09), so this works on the written text afterwards.
import { KNOWN_MEDICATION_SOURCE } from "../intake/extractor";

const HANGUL = /^[가-힣]+$/;
// Medicine and allergy names only, three syllables at least. Symptom words are said bent ("어지러운", "올라와요") and
// were turned into their names ("어지러움", "올라왔요") in 27 of the 983 golden sentences, so they are left alone;
// a two-syllable name is a letter away from too many everyday words.
const TERMS = [...new Set([...KNOWN_MEDICATION_SOURCE.split("|"), "알레르기", "페니실린", "아목시실린", "세팔로스포린"])]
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
const letters = (text: string) => [...text].flatMap((syllable) => {
  const code = syllable.charCodeAt(0) - 0xac00;
  if (code < 0 || code > 11171) return [syllable];
  const first = FIRST[Math.floor(code / 588)];
  return [...(first === "ㅇ" ? "" : first), VOWEL[Math.floor(code / 28) % 21], ...FINAL[code % 28]];
});
const TERM_LETTERS = TERMS.map((term) => ({ term, letters: letters(term) }));

function distance(a: string[], b: string[]): number {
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

/** One spoken word (no spaces): its start replaced by the nearest known name, or as it was. */
function fixWord(word: string): string {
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

export function fixSoundAlike(text: string): string {
  return text.split(/(\s+)/).map((part) => (/\s/.test(part) ? part : fixWord(part))).join("");
}
