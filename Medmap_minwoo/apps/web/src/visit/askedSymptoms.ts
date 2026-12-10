// The symptoms the doctor asked about in the visit and what the patient answered (2026-12-06 spec
// `MedMap_진료질문_사후경과_구현명세.md`, step 1-2). Only three kinds of answer are read; anything else, a bare "네" or
// "아니요" above all, stays "unresolved", and the screen shows the words themselves next to it.
import { extractIntake, type NotHadSymptom, type SymptomObservation } from "../intake/extractor.ts";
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
  // "코피도 났어요?" → "어젯밤에 조금 났는데 지금은 완전히 멎었습니다.": none now, had before (2026-12-10).
  was_present?: true;
};

// Asked, not told: "?" (lost in the transcript), a question ending, or a question word. Told: "…면 다시 오세요".
const QUESTION = /\?\s*$|(?:나요|까요|가요|습니까|죠|세요|셨어요|었어요|았어요|있어요|없어요)\s*$|언제|몇|어느|얼마나|어떠|어떻게/;
const TOLD = /(?:드세요|오세요|가세요|받으세요|주세요|보세요|쉬세요|마세요|두세요|바르세요|하십시오|십시오)\s*$|면\s/;
// "구토는 몇 번 하셨어요?": the symptom is taken as there, the answer says how much or since when.
const PRESUPPOSED = /몇\s*(?:번|점|도|일|시간|회)|언제부터|언제\s*(?:시작|처음)|어느\s*정도|얼마나/;
const AMOUNT = /\d|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:번|시|점|개|차례|시간|일|주)|어제|오늘|그제|아침|저녁|점심|밤|부터|전에/;
// also the plain endings "없어", "없었어" (2026-12-10, second Codex set)
const DENIAL = /없어요|없었어요|없습니다|없었?어(?=$|[\s.,!?])|안\s*(?:했|해|나|났|아파|아팠)|않았|않아요|아니요|아뇨/;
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

function judge(name: string, asked: string[], question: string, answer: string): Pick<AskedSymptom, "status" | "how" | "confirm" | "was_present"> {
  const read = extractIntake(answer).symptoms.find((symptom) => symptom.name === name);
  if (read && ["present", "absent", "uncertain"].includes(read.status)) {
    return { status: read.status as AskedStatus, how: "named" };
  }
  // Two or more asked, also when STT spoiled one of them ("두통이나 부통은 없으세요?" → "둘 다 없어요", 2026-12-10).
  const listed = asked.length >= 2 || /[가-힣](?:이나|거나|나|랑|이랑|하고|와|과)\s+[가-힣]/.test(question);
  if (listed && GROUPED.test(answer) && DENIAL.test(answer)) {
    // "어제는 둘 다 있었는데 지금은 없어요"
    return { status: "absent", how: "grouped_denial", ...(GONE_NOW.test(answer) ? { was_present: true as const } : {}) };
  }
  // "시야가 흐려지거나 어지럽지는 않으세요?" → "시야는 괜찮고 어지러운 건 잘 모르겠어요.": each part of the answer
  // starts with a word of its part of the question (2026-12-10, second Codex set: two asked at once in 9 of 15 talks).
  if (listed) {
    const part = answerPartFor(name, question, answer);
    if (part) return partStatus(part);
    if (namesIn(answer).length === 0 && QUESTION_PARTS.test(question)) return shortAnswer(name, question, answer);
  }
  if (asked.length === 1 && PRESUPPOSED.test(question)) {
    if (DENIAL.test(answer)) return { status: "absent", how: "presupposed" };
    if (AMOUNT.test(answer)) return { status: "present", how: "presupposed" };
  }
  // "조금요. 앉아 있으니 많이 줄었습니다.", "없습니다. 입술이 파래지는 …": the first sentence answers (2026-12-10).
  const first = answer.split(/(?<=[.?!])\s+/)[0];
  if (asked.length === 1 && namesIn(answer).length === 0) {
    const whole = shortAnswer(name, question, answer);
    return whole.status === "unresolved" && first !== answer ? shortAnswer(name, question, first) : whole;
  }
  if (asked.length === 1 && first !== answer && namesIn(first).length === 0) return shortAnswer(name, question, first);
  return { status: "unresolved" };
}

const GONE_NOW = /(?:었|았|났|했|웠|였|렸|졌|쳤)(?:는데|지만)\s*(?:지금은|이제는?|오늘은)/;
const QUESTION_PARTS = /(?<=[가-힣])(?:이나|거나|나|랑|이랑|하고|와|과)\s+/;
const ANSWER_PARTS = /(?<=[가-힣](?:고|며|데|만))[,\s]+|[.!?]\s*/;
const SAME_THING: Record<string, string[]> = {
  시야: ["눈", "앞이"], 시력: ["눈"], 소변: ["오줌"], 대변: ["변"], 체중: ["몸무게", "살"], 몸무게: ["체중", "살"], 복부: ["배"], 흉부: ["가슴"],
};
const COMMON_WORDS = /^(?:지금|요즘|어제|오늘|밤|낮|아침|저녁|평소|그건|그런|좀|조금|가끔|많이|네|예|아니요|아뇨|음|어)/;

function answerPartFor(name: string, question: string, answer: string): string | null {
  const parts = question.split(QUESTION_PARTS);
  if (parts.length < 2) return null;
  const mine = parts.find((part) => namesIn(part).includes(name));
  if (!mine) return null;
  // "시야가 흐려지거나 …?" → "눈은 가끔 흐리고 …": the answer's own word for the same thing (2026-12-10)
  const words = (mine.match(/[가-힣]+/g) ?? []).filter((word) => !COMMON_WORDS.test(word))
    .flatMap((word) => [word, ...Object.entries(SAME_THING).filter(([key]) => word.startsWith(key)).flatMap(([, others]) => others)]);
  const pieces = answer.split(ANSWER_PARTS).map((piece) => piece.trim()).filter(Boolean);
  if (pieces.length < 2) return null;
  const starts = (piece: string) => {
    const first = (piece.match(/[가-힣]+/g) ?? []).find((word) => !COMMON_WORDS.test(word)) ?? "";
    // "땀이" and "땀은": the word without its particle
    const stem = (word: string) => word.length > 1 ? word.replace(/(?:이|가|은|는|도|을|를|에|의)$/, "") : word;
    return words.some((word) => {
      const head = stem(word).slice(0, 2);
      return head !== "" && stem(first).startsWith(head);
    });
  };
  return pieces.find(starts) ?? null;
}

function partStatus(part: string): Pick<AskedSymptom, "status" | "how" | "was_present"> {
  if (/모르/.test(part)) return { status: "uncertain", how: "short_answer" };
  if (GONE_NOW.test(part)) return { status: "absent", how: "short_answer", was_present: true };
  if (FULL_DENIAL.test(part) || /괜찮|멀쩡|않/.test(part)) return { status: "absent", how: "short_answer" };
  return { status: "present", how: "short_answer" };
}

// A short answer that names nothing (2026-12-10, held-out phrasings and Codex review, after Du et al. 2019 reading a
// symptom's status from the question and its answer together): only the whole answer in one of these forms counts.
const SHORT_YES = /^(?:네\s*)?(?:(?:조금|약간|좀|가끔|자주|많이|계속)\s*)?(?:있어요|있었어요|있어|있지|아파요|아파|있긴\s*해요|났어요|나요|나와요|했어요|해요|조금요|약간요|좀요|가끔요|자주요|많이요|그래요)$/;
const SHORT_NO = /^(?:(?:아니요|아뇨|네)\s*)?(?:그런\s*(?:건|거|적은?)\s*)?(?:(?:전혀|별로|딱히)\s*)?(?:없어요|없었어요|없습니다|없었?어|안\s*(?:했어요|해요|나요|났어요|나와요)|않아요|안\s*그래요|(?:지금은\s*|이제는?\s*)?(?:다\s*)?괜찮아요)$/;
const SHORT_UNSURE = /^(?:(?:글쎄요|음)\s*)?(?:(?:그건|잘)\s*)*모르겠어(?:요)?$/;
// "없으세요?", "않으세요?", "안 나세요?": a bare 네 agrees with the "not there" (Korean answers the question's own
// claim), so it is read as absent; the screen keeps the words next to it. A bare 아니요 there stays unread.
// also "없으시죠?", "않았습니까?" (2026-12-10, Codex dialogs)
const NEGATIVE_QUESTION = /(?:없|않|안\s*\S+)(?:으)?(?:세요|셨어요|으셨어요|나요|어요|았어요|었어요|시죠|죠|지요|습니까|았습니까|었습니까)\??$/;
// DENIAL and the formal endings: "아프지는 않습니다", "피는 없었습니다", "안 나왔어요"
const FULL_DENIAL = new RegExp(String.raw`${DENIAL.source}|않습니다|않았습니다|없었습니다|안\s*(?:나왔|생겼|들려|보여)|지\s*않`);
const WH_WORD = /언제|몇|어느|얼마나|어떠|어떻게|어떤|뭐|무슨|왜|어디/;
const COUNT = /\d+\s*(?:번|회)|(?:한|두|세|네|다섯|여섯)\s*(?:번|차례)/;

function shortAnswer(name: string, question: string, answer: string): Pick<AskedSymptom, "status" | "how" | "confirm" | "was_present"> {
  const words = answer.replace(/[.,!?~…]/g, " ").replace(/\s+/g, " ").trim();
  const now = /지금|현재|요즘/.test(question);
  if (SHORT_UNSURE.test(words)) return { status: "uncertain", how: "short_answer" };
  // "언제부터 하셨어요?" → "네.": a yes or no answers only a yes-no question.
  if (WH_WORD.test(question)) return { status: "unresolved" };
  if (/^(?:아니요|아뇨)$/.test(words) && !NEGATIVE_QUESTION.test(question)) return { status: "absent", how: "short_answer", confirm: true };
  if (SHORT_NO.test(words)) return { status: "absent", how: "short_answer" };
  if (/^(?:네|예)$/.test(words)) return { status: NEGATIVE_QUESTION.test(question) ? "absent" : "present", how: "short_answer", confirm: true };
  // "지금도 있으세요?" → "있었어요": had it, not said it is there now.
  if (SHORT_YES.test(words) && !(now && /었어요|났어요|했어요/.test(words))) return { status: "present", how: "short_answer" };
  // "구토도 하셨나요?" → "어제 두 번 했어요", "열은 있었나요?" → "38.5도였어요"
  if (!DENIAL.test(answer) && COUNT.test(answer) && /했|나왔|봤|토했/.test(answer)) return { status: "present", how: "short_answer" };
  // A 네·아니요 and then more (2026-12-10, 15 dialogs Codex wrote blind to these rules: 31 of 77 asked left unread):
  // "네, 아프지는 않습니다." → none, "예, 말소리가 전보다 작게 들려요." → there, "어젯밤에 조금 났는데 지금은 완전히
  // 멎었습니다." → gone now, "그건 아버지도 잘 모르겠다고 하세요." → not sure.
  if (/모르겠|모르겠다|잘\s*몰라/.test(answer)) return { status: "uncertain", how: "short_answer" };
  if (/(?:었|았|났|했|웠|였|렸|졌|쳤|겼|꼈|왔|갔|봤)(?:는데|지만)\s*(?:지금은|이제는?|오늘은|현재는)/.test(answer)) return { status: "absent", how: "short_answer", was_present: true };
  // "응, 발이 퉁퉁해": the plain 응 is a 네
  const lead = words.replace(/^(?:응|어|그래)(?=\s)/, "네").match(/^(네|예|아니요|아뇨)\s+(.+)$/);
  if (lead) {
    if (FULL_DENIAL.test(lead[2])) return { status: "absent", how: "short_answer" };
    if (!NEGATIVE_QUESTION.test(question)) return { status: /^(?:네|예)$/.test(lead[1]) ? "present" : "absent", how: "short_answer" };
  }
  // "조금 넘어가요", "앉아 있으면 조금 아파", "있지. 조금 있어": how much, said with no denial (2026-12-10).
  if (/(?:^|\s)(?:조금|약간|좀|가끔|자주|많이|계속)\s/.test(` ${words} `) && !FULL_DENIAL.test(answer) && !/괜찮|모르/.test(answer)) {
    return { status: "present", how: "short_answer" };
  }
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
      // "배가 언제부터 아팠어요?": the question word between the part and the pain hid it from the rules (2026-12-10).
      const named = namesIn(sentence.replace(/\s*(?:언제부터|언제|얼마나|어느\s*정도|얼마\s*동안)\s*/g, " "));
      // "열은 있었나요?" written "여든 있었나요?" / "여름 있었나요?" (2026-12-10, v3·v7): only right before "있".
      if (!named.includes("발열") && /(?<![가-힣])(?:여든|여름|여른)\s*(?:은|이)?\s*있/.test(sentence)) named.push("발열");
      const asked = [...named, ...(answer ? namesIn(answer).filter((name) => !named.includes(name) && heardIn(sentence, name)) : [])];
      // "잇몸에서 피도 납니까?" → "양치할 때마다 잇몸 출혈이 있어요." (2026-12-10, Codex dialogs): a yes-no question the
      // rules name nothing in, answered with one symptom by name, asked about that symptom.
      // Also "소변을 볼 때 어떤 불편함이 있습니까?" → "소변이 나올 때 따갑고 아픕니다." The answer's words for it start
      // like a word of the question ("잇몸", "땀", "소변"), so "잠은 잘 주무세요?" → "기침 때문에 잘 못 자요." is not about
      // the cough, nor "어디가 불편해서 오셨어요?" → "배가 아파요." about the belly.
      if (asked.length === 0 && answer) {
        const answered = extractIntake(answer).symptoms;
        const head = answered[0]?.source_text.match(/[가-힣]/)?.[0];
        if (answered.length === 1 && head && (sentence.match(/[가-힣]+/g) ?? []).some((word) => word.startsWith(head))) {
          asked.push(answered[0].name);
        }
      }
      // "토토는 몇 번 정도 하셨어요?" → "두 번요" (2026-12-10, v1): a question that takes the symptom as there, about a word
      // that sounds like one symptom only (토토: 구토; not 두토, which is 두통 or 구토).
      if (asked.length === 0 && PRESUPPOSED.test(sentence)) {
        const heard = Object.keys(HEARD).filter((name) => heardIn(sentence, name));
        if (heard.length === 1) asked.push(heard[0]);
      }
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

// "엄마인데요. 아이가 얼굴이 창백하고 자꾸 피곤하대요.", "딸인데요. 어머니 발목이 많이 부어요.": a guardian who
// says who they are speaks for the patient, so the one they name is the patient (2026-12-10, both Codex sets, 4 lines).
// Not without it: "참, 엄마는 며칠째 변비가 심하대요" is the mother's own. Nor what the guardian says of themself
// ("저는 엄마인데 저도 요즘 어지러워요").
const GUARDIAN = /^(?:네,?\s*)?(?:저는\s*)?(?:(?:아이|환자)\s*)?(?:엄마|아빠|어머니|아버지|딸|아들|아내|남편|며느리|보호자)(?:인데요|인데|예요|이에요|입니다|가\s*말할게요|가\s*대신\s*말할게요)[.,]?\s*/;
const NAMED_PATIENT = /^(?:저희\s*|우리\s*)?(?:아이|애|딸|아들|어머니|아버지|어르신|할머니|할아버지|남편|아내|엄마|아빠)(?:가|는|께서|도)?\s+/;
function forPatient(text: string): string {
  const intro = text.match(GUARDIAN);
  if (!intro) return text;
  // the guardian's own: "저는 엄마인데 저도 요즘 어지러워요"
  if (/저도/.test(text)) return "";
  return text.slice(intro[0].length).replace(NAMED_PATIENT, "");
}

/** The patient's symptoms in a visit: what the patient's own words name, and then what a question and its answer
 * settle that those words do not name (2026-12-10: "화장실에 자주 가기도 합니까?" → "예, 밤에도 서너 번 갑니다." names
 * no symptom; on 15 dialogs Codex wrote blind to these rules the patient's words alone got 48 of 85).
 * Each of the patient's lines is read on its own: they answer different questions, and joined, a "잘 모르겠어요" said
 * to one made the "부종은 없어요" before it doubtful. A later line says how it is now; had first and none later is
 * "gone now, had before". */
export function talkSymptoms(lines: Array<{ speaker: Speaker; text: string }>, asked: AskedSymptom[] = askedSymptoms(lines)):
  { symptoms: SymptomObservation[]; notHad: NotHadSymptom[] } {
  const said = new Map<string, SymptomObservation>();
  const notHad = new Map<string, NotHadSymptom>();
  // In the order said: "달리기만 하면 숨이 차요" and then "지금도 있나요?" → "지금은 괜찮아요" is had, gone now.
  const fromAnswer = (item: AskedSymptom): SymptomObservation => ({
    name: item.name, status: item.status as SymptomObservation["status"], body_site: null, onset: null, onset_date: null,
    severity: null, frequency: null, trend: null, source_text: item.answer ?? "",
    ...(item.was_present ? { was_present: true as const } : {}),
  });
  const answeredHere = (text: string, named: SymptomObservation[]) => asked
    .filter((item) => item.answer === text && item.status !== "unresolved" && !named.some((symptom) => symptom.name === item.name))
    .map(fromAnswer);
  for (const line of lines) {
    if (line.speaker !== "patient") continue;
    const read = extractIntake(forPatient(line.text));
    for (const symptom of [...read.symptoms, ...answeredHere(line.text, read.symptoms)]) {
      const before = said.get(symptom.name);
      if (before && symptom.status === "uncertain" && before.status !== "uncertain") continue;
      const had = before?.status === "present" && symptom.status === "absent";
      said.set(symptom.name, had ? { ...symptom, was_present: true } : symptom);
    }
    for (const item of read.not_had ?? []) notHad.set(item.name, item);
  }
  // an answer whose line is no longer there as it was (edited)
  const answered = asked.filter((item) => item.status !== "unresolved" && !said.has(item.name)).map(fromAnswer);
  const symptoms = [...said.values(), ...answered];
  return { symptoms, notHad: [...notHad.values()].filter((item) => !symptoms.some((symptom) => symptom.name === item.name)) };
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
