export const SUPPORTED_SYMPTOMS = [
  "두통", "발열", "기침", "호흡곤란", "가슴 답답함", "흉통", "복통", "구토",
  "인후통", "콧물", "코막힘", "가래", "오한", "근육통", "요통", "어지러움",
  "메스꺼움", "설사", "변비", "발진", "피로",
  "두근거림", "저림", "소화불량", "속쓰림", "식욕부진", "불면", "부종",
  "귀 통증", "눈 통증", "치통", "식은땀",
  "가려움", "시야 이상", "떨림", "이명", "코피", "객혈", "토혈", "혈변", "혈뇨",
  "배뇨통", "빈뇨", "기절", "마비", "말 어눌함", "쉰 목소리", "체중 감소", "경련", "관절 통증",
  "입안 통증", "재채기", "쌕쌕거림", "배뇨 곤란", "눈 충혈", "생리통", "청력 저하", "입마름",
  "복부 팽만", "목 이물감", "눈 분비물", "목 결림", "손발 차가움", "우울감", "불안감",
  "삼킴 곤란", "혼란", "림프절 부음", "황달", "체중 증가", "땀 과다", "근육 경련", "후각 상실", "미각 이상",
  "멍", "잇몸 출혈", "코골이", "수면 무호흡", "딸꾹질", "입냄새", "탈모",
  "창백함", "안면 홍조", "질 분비물", "월경 이상", "기억력 저하", "항문 통증", "질 출혈", "청색증",
];

// The patient's local calendar date, which the server uses to turn "어제부터" into a date.
export function localDateString(now = new Date()): string {
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

// Body sites that only repeat what the symptom name already says (두통 → 머리).
const DEFAULT_SITES = new Set(["머리", "복부", "가슴", "목", "코", "귀", "눈", "허리", "피부", "치아", "관절"]);

export function detailedSite(site: string | null | undefined): string | null {
  return site && !DEFAULT_SITES.has(site) ? site : null;
}

// Words that count from the day the patient spoke ("오늘", "3일 전"): shown later they read as counting from today
// (2026-12-05 user: "오늘 아침 (11월 11일)" seen on 12월 5일), so a known date replaces them.
const RELATIVE_DAY = /오늘|방금|어젯밤|어제|그저께|그제|\d+\s*(?:시간|일|주|달|개월|년)\s*(?:전|째)|(?:지난|저번|이번)\s*주|[월화수목금토일]요일/g;

export function formatOnset(onset: string | null | undefined, onsetDate?: string | null, recordedAt?: string | null): string | null {
  if (!onset) return null;
  const date = onsetDate?.match(/^\d{4}-(\d{2})-(\d{2})$/);
  if (date) {
    const day = `${Number(date[1])}월 ${Number(date[2])}일`;
    if (/\d+\s*월\s*\d+\s*일/.test(onset)) return onset;
    const rest = onset.replace(RELATIVE_DAY, " ").replace(/\s+/g, " ").trim();
    return !rest ? day : /^(?:부터|쯤|경|께)/.test(rest) ? day + rest : `${day} ${rest}`;
  }
  if (!recordedAt || onset.search(RELATIVE_DAY) < 0) return onset;
  const said = new Date(recordedAt);
  return `${onset} (${said.getMonth() + 1}월 ${said.getDate()}일 기록 기준)`;
}

// Whole-body symptoms or ones whose name already says where: no 부위 field on the review card (2026-11-11 user request,
// "식은땀 같은 건 부위가 필요 없지"). A site found anyway (AI, patient) is still shown.
const NO_SITE_SYMPTOMS = new Set([
  "발열", "오한", "식은땀", "땀 과다", "피로", "어지러움", "메스꺼움", "구토", "설사", "변비", "소화불량", "속쓰림",
  "식욕부진", "불면", "체중 감소", "체중 증가", "우울감", "불안감", "혼란", "기절", "말 어눌함", "쉰 목소리",
  "기침", "가래", "콧물", "코막힘", "재채기", "쌕쌕거림", "호흡곤란", "두근거림", "코피", "객혈", "토혈", "혈변", "혈뇨",
  "배뇨통", "빈뇨", "배뇨 곤란", "생리통", "복부 팽만", "입마름", "이명", "청력 저하", "후각 상실", "미각 이상",
  "삼킴 곤란", "황달", "잇몸 출혈", "코골이", "수면 무호흡", "딸꾹질", "입냄새",
  "창백함", "안면 홍조", "질 분비물", "월경 이상", "기억력 저하", "항문 통증", "질 출혈", "청색증",
]);

export function asksSite(name: string, site: string | null | undefined): boolean {
  return Boolean(detailedSite(site)) || !NO_SITE_SYMPTOMS.has(name);
}

// "답답해요" with no part named could be the chest, the stomach, the nose or breathing: the patient picks, nothing is
// guessed (2026-11-11 user decision). 속·코·마음 답답 and "답답해서"(frustrated) are not asked about.
const VAGUE_TIGHTNESS = /(?<![가-힣])(?<!(?:가슴|흉부|속|코|마음|맘|숨|배|목|명치)(?:이|가|은|는|도|만|까지)?\s*(?:[가-힣]+\s+){0,2})답답(?:하|해|한|함)(?!서)[가-힣]*/;
export const TIGHTNESS_CHOICES: Record<string, string> = { 가슴: "가슴 답답함", "속(명치)": "소화불량", 코: "코막힘", 숨: "호흡곤란" };

/** The "답답해요" said with no part, when no symptom was read from it yet: ask where. */
export function vagueTightness(text: string, symptoms: Array<{ source_text: string }>): string | null {
  if (symptoms.some((symptom) => symptom.source_text.includes("답답"))) return null;
  return VAGUE_TIGHTNESS.exec(text)?.[0] ?? null;
}

const FREQUENCY_SYMPTOMS = new Set(["구토", "설사"]);

// Where exactly it hurts, offered when the record only has the default site (복통 → 복부).
export const SITE_CHOICES: Record<string, string[]> = {
  복통: ["윗배", "명치", "아랫배", "오른쪽 아랫배", "왼쪽 아랫배", "오른쪽 옆구리", "왼쪽 옆구리", "배 전체"],
  두통: ["앞머리", "뒷머리", "정수리", "오른쪽 머리", "왼쪽 머리", "머리 전체"],
  흉통: ["가슴 가운데", "왼쪽 가슴", "오른쪽 가슴"],
  요통: ["허리 가운데", "오른쪽 허리", "왼쪽 허리"],
  "관절 통증": ["무릎", "어깨", "발목", "손목", "팔꿈치", "고관절"],
};
const SEVERITY_QUESTION_SYMPTOMS = new Set([
  ...Object.keys(SITE_CHOICES), "인후통", "귀 통증", "눈 통증", "치통", "호흡곤란", "가슴 답답함",
]);

export type FollowUpQuestion = {
  key: string;
  symptom: string;
  field: "onset" | "body_site" | "severity" | "frequency";
  question: string;
  choices?: string[];
};

// Pre-visit questions for what the patient has not said yet: when it started, where exactly, how bad, how often.
export function followUpQuestions(
  symptoms: Array<{
    name: string;
    status: string;
    onset: string | null;
    body_site: string | null;
    severity: string | null;
    frequency?: string | null;
  }>,
): FollowUpQuestion[] {
  return symptoms.filter((symptom) => symptom.status === "present" && symptom.name).flatMap((symptom) => {
    const questions: FollowUpQuestion[] = [];
    const ask = (field: FollowUpQuestion["field"], question: string, choices?: string[]) =>
      questions.push({ key: `${symptom.name}:${field}`, symptom: symptom.name, field, question, choices });
    if (!symptom.onset) ask("onset", `${symptom.name} 증상은 언제부터 있었나요?`);
    if (SITE_CHOICES[symptom.name] && !detailedSite(symptom.body_site)) {
      ask("body_site", `${symptom.name}: 정확히 어디가 아픈가요?`, SITE_CHOICES[symptom.name]);
    }
    if (SEVERITY_QUESTION_SYMPTOMS.has(symptom.name) && !symptom.severity) {
      ask("severity", `${symptom.name}: 얼마나 심한가요?`, ["경미함", "중간", "심함"]);
    }
    if (tracksFrequency(symptom.name) && !symptom.frequency) {
      ask("frequency", `${symptom.name}: 하루에 몇 번 했나요?`, ["하루 1회", "하루 2회", "하루 3회", "하루 4회 이상"]);
    }
    return questions;
  });
}

// Symptoms that should send the patient to care quickly, whatever the cause: the red notice with 119.
// 혈변 left out (user decision, 2026-11-27): red in the stool is often not an emergency, and the rules now read a
// colour alone ("변에 빨간 게 섞여 나와요"), which would raise the red notice too readily.
const URGENT_SYMPTOMS = new Set(["흉통", "객혈", "토혈", "기절", "마비", "말 어눌함", "경련"]);
// Common symptoms worth telling the doctor first when severe. Not an emergency by themselves, so they get a
// calm note instead of the red one: a severe stomach ache read as "call 119" (user feedback, 2026-10-07).
const NOTABLE_WHEN_SEVERE = new Set(["호흡곤란", "두통", "복통"]);

function isSevere(severity: string | null | undefined): boolean {
  if (!severity) return false;
  if (severity === "심함") return true;
  // "4/10점 → 8/10점" (then → now): the latest score counts.
  const score = severity.split("→").pop()!.trim().match(/^(\d+)\/(\d+)점$/);
  return Boolean(score && Number(score[2]) > 0 && Number(score[1]) / Number(score[2]) >= 0.7);
}

type Observed = { name: string; status: string; severity?: string | null };

export function urgentSymptoms(symptoms: Observed[]): string[] {
  return [...new Set(symptoms
    .filter((symptom) => symptom.status === "present" && URGENT_SYMPTOMS.has(symptom.name))
    .map((symptom) => symptom.name))];
}

/** Danger symptoms the patient was unsure of ("가슴이 아픈지 잘 모르겠어요"). Symptom checkers have been seen to drop a
 * red flag when the user said "unsure" (Which?, 2019); here it is kept: no red notice for the patient (user decision,
 * 2026-11-27), but a calm note, and a line in the summary that goes to the doctor. */
export function unsureUrgentSymptoms(symptoms: Observed[]): string[] {
  return [...new Set(symptoms
    .filter((symptom) => symptom.status === "uncertain" && URGENT_SYMPTOMS.has(symptom.name))
    .map((symptom) => symptom.name))];
}

export function unsureUrgentNotice(names: string[]): string {
  return `${names.join(", ")}: 확실하지 않다고 하셨지만 놓치면 안 되는 증상이에요. 진료 때 꼭 말씀해 주세요.`;
}

/** Severe common symptoms ("복통" at 심함 or 7/10 and up): to mention first at the visit, not an emergency. */
export function severeSymptoms(symptoms: Observed[]): string[] {
  return [...new Set(symptoms
    .filter((symptom) => symptom.status === "present" && NOTABLE_WHEN_SEVERE.has(symptom.name) && isSevere(symptom.severity))
    .map((symptom) => symptom.name))];
}

export const URGENT_NOTICE =
  "빨리 진료가 필요할 수 있는 증상입니다. 갑자기 생겼거나 심해지고 있다면 바로 119에 연락하거나 "
  + "응급실을 찾으세요. 이 안내는 진단이 아닙니다.";

export function severeNotice(names: string[]): string {
  const last = names[names.length - 1] ?? "";
  const code = last.charCodeAt(last.length - 1) - 0xac00;
  const particle = code >= 0 && code < 11172 && code % 28 === 0 ? "가" : "이";
  return `${names.join(", ")}${particle} 심하다고 하셨어요. 진료 때 의사에게 먼저 알려 주세요. `
    + "갑자기 더 심해지면 빨리 진료를 받으세요.";
}

export function tracksFrequency(name: string): boolean {
  return FREQUENCY_SYMPTOMS.has(name);
}

// The rules write a pill taken with no name said anywhere as "이름 모르는 약 자기 전 한 알" (2026-10-09).
const UNNAMED_MEDICINE = "이름 모르는 약";

/** Medicine lines whose name the patient still has to give. */
export function unnamedMedicines(list: string): string[] {
  return parseList(list).filter((line) => line.startsWith(UNNAMED_MEDICINE));
}

/** The medicine list with the patient's name in place of "이름 모르는 약" on one line. A line with only that
 * name ("타이레놀") is dropped: "타이레놀 자기 전 한 알" says the same and more. */
export function nameMedicine(list: string, line: string, name: string): string {
  return parseList(list)
    .filter((item) => item !== name)
    .map((item) => (item === line ? `${name}${item.slice(UNNAMED_MEDICINE.length)}` : item))
    .join(", ");
}

const MEDICINE_DETAIL = /\d|(?:반|한|두|세)\s*(?:알|정|포|봉|캡슐)|하루|아침|점심|저녁|자기\s*전|식후|식전|마다|필요할\s*때|아플\s*때/;

/** Medicines said by name only ("타이레놀 먹었어요"): how much and when matter to the doctor. */
export function medicinesWithoutDose(list: string): string[] {
  return parseList(list).filter((line) => !line.startsWith(UNNAMED_MEDICINE) && !MEDICINE_DETAIL.test(line));
}

export function addMedicineDetail(list: string, line: string, detail: string): string {
  return parseList(list).map((item) => (item === line ? `${item} ${detail}` : item)).join(", ");
}

export function parseList(value: string): string[] {
  return [...new Set(value.split(/[,，、\n]/).map((item) => item.trim()).filter(Boolean))];
}
