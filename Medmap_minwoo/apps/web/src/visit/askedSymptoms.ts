// The symptoms the doctor asked about in the visit and what the patient answered (2026-12-06 spec
// `MedMap_진료질문_사후경과_구현명세.md`, step 1-2). Only three kinds of answer are read; anything else, a bare "네" or
// "아니요" above all, stays "unresolved", and the screen shows the words themselves next to it.
import { extractIntake } from "../intake/extractor.ts";
import { sentencesOf, type Speaker } from "./conversation.ts";
import { distance, letters } from "./soundAlike.ts";

export type AskedStatus = "present" | "absent" | "uncertain" | "unresolved";
export type AskedSymptom = {
  name: string;
  question: string; // the doctor's question sentence
  answer: string | null; // the patient's next line, when the question was the last thing the doctor said
  status: AskedStatus;
  how?: "named" | "grouped_denial" | "presupposed" | "short_answer";
  // Read from a bare 네·예·아니요 alone (2026-12-10, Codex review): it may be only "I'm listening", so the screen asks the
  // patient to check it.
  confirm?: true;
};

// Asked, not told: "?" (lost in the transcript), a question ending, or a question word. Told: "…면 다시 오세요".
const QUESTION = /\?\s*$|(?:나요|까요|가요|습니까|죠|세요|셨어요|었어요|았어요|있어요|없어요)\s*$|언제|몇|어느|얼마나|어떠|어떻게/;
const TOLD = /(?:드세요|오세요|가세요|받으세요|주세요|보세요|쉬세요|마세요|두세요|바르세요|하십시오|십시오)\s*$|면\s/;
// "구토는 몇 번 하셨어요?": the symptom is taken as there, the answer says how much or since when.
const PRESUPPOSED = /몇\s*(?:번|점|도|일|시간|회)|언제부터|언제\s*(?:시작|처음)|어느\s*정도|얼마나/;
const AMOUNT = /\d|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:번|시|점|개|차례|시간|일|주)|어제|오늘|그제|아침|저녁|점심|밤|부터|전에/;
const DENIAL = /없어요|없었어요|없습니다|안\s*(?:했|해|나|났|아파|아팠)|않았|않아요|아니요|아뇨/;
// "네, 둘 다 없어요", "그런 건 전혀 없어요": all of what was asked
const GROUPED = /(?:둘|셋|세\s*개|두\s*개)\s*다|모두|전부|다\s*(?:없|안)|그런\s*(?:건|거|것|증상)(?:은|는|도)?/;

const namesIn = (text: string) => [...new Set(extractIntake(text).symptoms.map((symptom) => symptom.name))];

// Short symptom words the PC's Qwen3-ASR wrote a letter or two off in the doctor's questions (2026-12-10, 7 role-play
// talks): 구토 → 토토·쿠토·코토, 기침 → 배침, 두통 → 두토, 숨이 → 솜이. Alone they could be either of two symptoms
// (두토: 두통 or 구토), so one counts as asked only when the patient's answer names that symptom.
const HEARD: Record<string, string> = {
  구토: "구토", 두통: "두통", 기침: "기침", 복통: "복통", 호흡곤란: "숨이", 설사: "설사", 가래: "가래", 콧물: "콧물",
};
function heardIn(question: string, name: string): boolean {
  const word = HEARD[name];
  if (!word) return false;
  const target = letters(word);
  return (question.match(/[가-힣]+/g) ?? []).some((token) => {
    const start = token.slice(0, word.length);
    return start.length === word.length && start !== word && [...start].some((syllable, at) => syllable === word[at])
      && distance(letters(start), target) <= 2;
  });
}

function judge(name: string, asked: string[], question: string, answer: string): Pick<AskedSymptom, "status" | "how" | "confirm"> {
  const read = extractIntake(answer).symptoms.find((symptom) => symptom.name === name);
  if (read && ["present", "absent", "uncertain"].includes(read.status)) {
    return { status: read.status as AskedStatus, how: "named" };
  }
  // Two or more asked, also when STT spoiled one of them ("두통이나 부통은 없으세요?" → "둘 다 없어요", 2026-12-10).
  const listed = asked.length >= 2 || /[가-힣](?:이나|거나|나|랑|이랑|하고|와|과)\s+[가-힣]/.test(question);
  if (listed && GROUPED.test(answer) && DENIAL.test(answer)) return { status: "absent", how: "grouped_denial" };
  if (asked.length === 1 && PRESUPPOSED.test(question)) {
    if (DENIAL.test(answer)) return { status: "absent", how: "presupposed" };
    if (AMOUNT.test(answer)) return { status: "present", how: "presupposed" };
  }
  if (asked.length === 1 && namesIn(answer).length === 0) return shortAnswer(name, question, answer);
  return { status: "unresolved" };
}

// A short answer that names nothing (2026-12-10, held-out phrasings and Codex review, after Du et al. 2019 reading a
// symptom's status from the question and its answer together): only the whole answer in one of these forms counts.
const SHORT_YES = /^(?:네\s*)?(?:(?:조금|약간|좀|가끔|자주|많이|계속)\s*)?(?:있어요|있었어요|있긴\s*해요|났어요|나요|나와요|했어요|해요|조금요|약간요|좀요|가끔요|자주요|많이요|그래요)$/;
const SHORT_NO = /^(?:(?:아니요|아뇨|네)\s*)?(?:(?:전혀|별로|딱히)\s*)?(?:없어요|없었어요|없습니다|안\s*(?:했어요|해요|나요|났어요|나와요)|않아요|안\s*그래요)$/;
const SHORT_UNSURE = /^(?:(?:글쎄요|음)\s*)?(?:(?:그건|잘)\s*)*모르겠어요$/;
// "없으세요?", "않으세요?", "안 나세요?": a bare 네 agrees with the "not there" (Korean answers the question's own
// claim), so it is read as absent; the screen keeps the words next to it. A bare 아니요 there stays unread.
const NEGATIVE_QUESTION = /(?:없|않|안\s*\S+)(?:으)?(?:세요|셨어요|으셨어요|나요|어요|았어요|었어요)\??$/;
const COUNT = /\d+\s*(?:번|회)|(?:한|두|세|네|다섯|여섯)\s*(?:번|차례)/;

function shortAnswer(name: string, question: string, answer: string): Pick<AskedSymptom, "status" | "how" | "confirm"> {
  const words = answer.replace(/[.,!?~…]/g, " ").replace(/\s+/g, " ").trim();
  const now = /지금|현재|요즘/.test(question);
  if (SHORT_UNSURE.test(words)) return { status: "uncertain", how: "short_answer" };
  // "언제부터 하셨어요?" → "네.": a yes or no answers only a yes-no question.
  if (/언제|몇|어느|얼마나|어떠|어떻게|어떤|뭐|무슨|왜/.test(question)) return { status: "unresolved" };
  if (/^(?:아니요|아뇨)$/.test(words) && !NEGATIVE_QUESTION.test(question)) return { status: "absent", how: "short_answer", confirm: true };
  if (SHORT_NO.test(words)) return { status: "absent", how: "short_answer" };
  if (/^(?:네|예)$/.test(words)) return { status: NEGATIVE_QUESTION.test(question) ? "absent" : "present", how: "short_answer", confirm: true };
  // "지금도 있으세요?" → "있었어요": had it, not said it is there now.
  if (SHORT_YES.test(words) && !(now && /었어요|났어요|했어요/.test(words))) return { status: "present", how: "short_answer" };
  // "구토도 하셨나요?" → "어제 두 번 했어요", "열은 있었나요?" → "38.5도였어요"
  if (!DENIAL.test(answer) && COUNT.test(answer) && /했|나왔|봤|토했/.test(answer)) return { status: "present", how: "short_answer" };
  const degrees = answer.match(/(3[5-9]|4[0-2])(?:\.(\d))?\s*도/);
  if (name === "발열" && degrees && !DENIAL.test(answer)) {
    return { status: Number(`${degrees[1]}.${degrees[2] ?? 0}`) >= 37.5 ? "present" : "unresolved", how: "short_answer" };
  }
  return { status: "unresolved" };
}

/** One entry per symptom the doctor asked about, the latest read answer kept when it was asked more than once. */
export function askedSymptoms(lines: Array<{ speaker: Speaker; text: string }>): AskedSymptom[] {
  const found = new Map<string, AskedSymptom>();
  lines.forEach((line, index) => {
    if (line.speaker !== "doctor") return;
    const sentences = sentencesOf(line.text);
    const next = lines[index + 1];
    sentences.forEach((sentence, place) => {
      if (!QUESTION.test(sentence) || TOLD.test(sentence)) return;
      // only the doctor's last sentence is answered by the patient's next line
      const answer = place === sentences.length - 1 && next?.speaker === "patient" ? next.text : null;
      const named = namesIn(sentence);
      const asked = [...named, ...(answer ? namesIn(answer).filter((name) => !named.includes(name) && heardIn(sentence, name)) : [])];
      for (const name of asked) {
        const entry: AskedSymptom = { name, question: sentence, answer,
          ...(answer ? judge(name, asked, sentence, answer) : { status: "unresolved" as const }) };
        const before = found.get(name);
        if (!before || before.status === "unresolved" || entry.status !== "unresolved") found.set(name, entry);
      }
    });
  });
  return [...found.values()];
}

// A reading the patient corrected (spec: 환자는 틀린 연결만 수정), kept only while the same question is still there.
export type AskedEdit = { name: string; question: string; status: Exclude<AskedStatus, "unresolved"> };

export function withEdits(asked: AskedSymptom[], edits: AskedEdit[] = []): Array<AskedSymptom & { edited?: true }> {
  return asked.map((item) => {
    const edit = edits.find((one) => one.name === item.name && one.question === item.question);
    return edit ? { ...item, status: edit.status, edited: true as const } : item;
  });
}

export type AskedChange = { name: string; visitedAt: string; question: string; answer: string | null };

/** Symptoms the patient said were not there at a visit in the last 30 days that a new record now has (spec step 3).
 * Unread or never-asked symptoms make no card: a new symptom is just a new record. */
export function askedChanges(
  visits: Array<{ createdAt: string; lines: Array<{ speaker: Speaker; text: string }>; askedEdits?: AskedEdit[] }>,
  symptoms: Array<{ name: string; status: string }>,
  now: Date,
): AskedChange[] {
  const present = new Set(symptoms.filter((symptom) => symptom.status === "present").map((symptom) => symptom.name));
  const changes: AskedChange[] = [];
  const seen = new Set<string>();
  for (const visit of [...visits].sort((a, b) => b.createdAt.localeCompare(a.createdAt))) {
    const age = (now.getTime() - new Date(visit.createdAt).getTime()) / 86_400_000;
    if (age < 0 || age > 30) continue;
    for (const item of withEdits(askedSymptoms(visit.lines), visit.askedEdits)) {
      // the latest visit that read an answer speaks for a symptom asked at two
      if (item.status === "unresolved" || seen.has(item.name)) continue;
      seen.add(item.name);
      if (item.status === "absent" && present.has(item.name)) {
        changes.push({ name: item.name, visitedAt: visit.createdAt, question: item.question, answer: item.answer });
      }
    }
  }
  return changes;
}
