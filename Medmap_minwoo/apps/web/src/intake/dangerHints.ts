// A safety net under the rules for the red-flag symptoms (흉통, 객혈·토혈·혈변, 기절, 마비, 말 어눌함, 경련): a clause that
// sounds like one but that the rules read as nothing is shown to the patient as "위험할 수 있는 말" instead of being
// lost. Rules fixed one wording at a time missed 3 of 3 danger symptoms in unseen sentences (eval v4, 2026-11-30), so
// these cues follow the warning-sign concepts (body part + what happens to it) of public early-warning lists for stroke
// and heart attack (질병관리청 심뇌혈관질환 조기증상, BE-FAST) and bleeding, not sentences seen in the eval sets.
const CUES: RegExp[] = [
  // chest: 가슴 + any pain or pressure word
  /(?:가슴|흉부|심장)[^,.!?]{0,12}?(?:아프|아파|아팠|통증|조이|조여|조인|짓누|누르|눌리|쥐어|찌르|쑤시|뻐근|타는|화끈|터질|무거|압박|찢어|따끔|불편|이상하|이상해)/,
  // blood out of the mouth, with a cough or in the stool
  /(?:피|혈)[^,.!?]{0,8}?(?:토했|토하|토해|쏟|기침|가래|섞여|섞인|섞이|변에|대변|똥)|(?:기침|가래|토|변|대변|똥)[^,.!?]{0,10}?(?:피가|피를|피도|핏|빨간|시뻘|검붉|새빨)|(?:검은|까만|시커먼|짜장\s*같은)\s*(?:변|똥)|각혈|객혈|토혈|혈변|흑변|(?:입|입으로|입에서|목에서|가슴|삼키|가래|기침)[^,.!?]{0,12}?피가\s*(?:나|섞|묻|비)|(?:변|대변|똥|설사)[^,.!?]{0,16}?(?:붉은|빨간|빨갛|검붉|검은|까만|핏)/,
  // fainting
  /쓰러|정신을\s*(?:잃|놓)|의식(?:을|이)\s*(?:잃|없)|기절|실신|까무러|필름이\s*끊|눈앞이\s*(?:캄캄|깜깜|하얘|새하얘)|(?:어지러|어지럽|핑\s*돌)[^,.!?]{0,12}?(?:넘어|주저앉)/,
  // weakness or numbness of one side, the face or a limb
  /(?:팔|다리|손|발|한쪽|한\s*쪽|얼굴|입|몸|반쪽)[^,.!?]{0,10}?(?:힘이\s*(?:안|없|빠|하나도|덜|약해)|힘이?\s*(?:덜|안)\s*들어|안\s*움직|움직이지|움직여지지|마비|감각이\s*(?:없|둔|이상)|처지|처졌|비뚤|돌아갔|굳어|말을\s*안\s*들)/,
  // speech
  /(?<![가-힣]|정확히\s|정확하게\s|뭐라고\s|딱\s)(?:말|말하는\s*게|말하기(?!는)|발음|혀)(?:이|을|가|도|는)?\s*(?:좀\s*|자꾸\s*|갑자기\s*|잘\s*)?(?:어눌|꼬이|꼬여|꼬였|새|안\s*나|잘\s*안|막히|막혀|이상|느려|더듬|헛나|안\s*되|안\s*돼|어려|어렵|어색|힘들|둔해)/,
  // seizure
  /(?<!근육\s*)경련|발작|경기를|거품을?\s*물|몸이\s*(?:막\s*|갑자기\s*)?(?:뻣뻣|굳어|부들부들)|눈이\s*(?:돌아|뒤집)|사지가/,
];

const DANGER = new Set(["흉통", "객혈", "토혈", "혈변", "기절", "마비", "말 어눌함", "경련"]);
type Read = { name?: string; symptom?: string; source_text?: string | null };

/** Clauses that sound like a danger symptom the rules did not read as one (as present, absent, unsure or someone
 * else's). A clause read as another symptom still counts: "기침할 때 피가 섞여 나와요" read only as 기침 is the case. */
export function dangerHints(text: string, intake: { symptoms: Read[]; others_symptoms: Read[] }): string[] {
  const read = [...intake.symptoms, ...intake.others_symptoms]
    .filter((item) => DANGER.has(item.name ?? item.symptom ?? ""))
    .map((item) => (item.source_text ?? "").replace(/\s+/g, ""))
    .filter((said) => said.length >= 2);
  const clauses = text.split(/(?<=[.!?])\s+|[,，]\s*|(?<=(?:는데|지만|고요|어서|아서|해서))\s+/);
  const hints: string[] = [];
  for (const clause of clauses.map((part) => part.trim()).filter(Boolean)) {
    if (!CUES.some((cue) => cue.test(clause))) continue;
    const plain = clause.replace(/\s+/g, "");
    if (read.some((said) => plain.includes(said) || said.includes(plain))) continue;
    if (!hints.includes(clause)) hints.push(clause);
  }
  return hints;
}
