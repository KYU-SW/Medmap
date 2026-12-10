// 출처: 팀원 김민우(minu2246/MedMap, apps/web/src/visit, 커밋 ee7e236, 2026-12-09) — 진료 대화 PC판 화자 분리. 내용 수정 없이 가져옴(경로 한 줄만 이 폴더 깊이에 맞춤).
// A visit's conversation, recorded on the patient's phone (2026-12-03 user decision): cut the audio into utterances at
// pauses, tell the patient's voice from the doctor's, and sort what the doctor said. While recording each utterance
// is judged on its own against a sample of the patient's voice (a rough live view); after the visit all of them are
// judged together for the result the patient keeps.

export type Speaker = "patient" | "doctor";
export type LiveSpeaker = Speaker | "unsure";

const SAMPLE_RATE = 16_000;
const FRAME = SAMPLE_RATE / 10; // 100 ms
const END_PAUSE = 6; // 0.6 s of quiet ends an utterance
const LONGEST = 150; // cut at 15 s even without a pause, so captions keep coming
const PRE_ROLL = 3;

/** Cuts a live 16 kHz stream into utterances at pauses. Loudness against the quieter recent frames, as in
 * speechAudio.ts. */
export class UtteranceSplitter {
  private pending = new Float32Array(0);
  private recent: number[] = [];
  private frames: Float32Array[] = [];
  private speaking = false;
  private quietRun = 0;
  private spoken = 0;
  private framesSeen = 0;
  private startFrame = 0;

  /** Utterances completed by this chunk, each with when it started (seconds from the first chunk). */
  push(chunk: Float32Array): Array<{ start: number; samples: Float32Array }> {
    const joined = new Float32Array(this.pending.length + chunk.length);
    joined.set(this.pending);
    joined.set(chunk, this.pending.length);
    const done: Array<{ start: number; samples: Float32Array }> = [];
    let offset = 0;
    for (; offset + FRAME <= joined.length; offset += FRAME) {
      const frame = joined.slice(offset, offset + FRAME);
      const finished = this.frame(frame);
      if (finished) done.push(finished);
    }
    this.pending = joined.slice(offset);
    return done;
  }

  /** The utterance still being said, for its caption on the PC (2026-12-09); null between utterances. */
  current(): Float32Array | null {
    return this.speaking && this.spoken >= 3 ? this.cut(this.frames.length).samples : null;
  }

  /** The utterance still open when recording stops. */
  flush(): Array<{ start: number; samples: Float32Array }> {
    const last = this.speaking && this.spoken >= 3 ? [this.cut(this.frames.length)] : [];
    this.reset();
    return last;
  }

  private frame(frame: Float32Array) {
    let sum = 0;
    for (const sample of frame) sum += sample * sample;
    const level = Math.sqrt(sum / FRAME);
    this.recent.push(level);
    if (this.recent.length > 300) this.recent.shift();
    const quiet = [...this.recent].sort((a, b) => a - b)[Math.floor(this.recent.length * 0.2)] ?? 0;
    // 1.3 times the room, not 2.5 (2026-12-09): at 2.5 a quiet doctor fell under the bar and the live captions lost
    // 34% of the speech, whole questions included ("약 알레르기는 없으세요?"). Live captions on the 7 role-play
    // recordings (PC, Qwen, local-cache/visit-scenarios/live_split_eval.py): 25.3% -> 7.0% character errors, with
    // crowd noise 51.0% -> 10.8%, pink noise 48.4% -> 10.3%.
    const loud = level >= Math.max(0.01, quiet * 1.3);
    this.framesSeen += 1;
    this.frames.push(frame);
    if (!this.speaking) {
      // Keep 0.3 s before the first loud frame.
      if (this.frames.length > PRE_ROLL + 1) this.frames.shift();
      if (!loud) return null;
      this.speaking = true;
      this.startFrame = this.framesSeen - this.frames.length;
      this.spoken = 0;
    }
    if (loud) {
      this.spoken += 1;
      this.quietRun = 0;
    } else {
      this.quietRun += 1;
    }
    if (this.quietRun >= END_PAUSE) {
      // A click or a cough shorter than 0.3 s is not an utterance.
      const finished = this.spoken >= 3 ? this.cut(this.frames.length - this.quietRun + 3) : null;
      this.reset();
      return finished;
    }
    if (this.frames.length >= LONGEST) {
      const finished = this.cut(this.frames.length);
      this.reset();
      this.speaking = true;
      this.startFrame = this.framesSeen;
      return finished;
    }
    return null;
  }

  private cut(frameCount: number) {
    const kept = this.frames.slice(0, frameCount);
    const samples = new Float32Array(kept.length * FRAME);
    kept.forEach((frame, index) => samples.set(frame, index * FRAME));
    return { start: this.startFrame / 10, samples };
  }

  private reset() {
    this.frames = [];
    this.speaking = false;
    this.quietRun = 0;
    this.spoken = 0;
  }
}

export function cosine(a: Float32Array, b: Float32Array): number {
  let dot = 0, na = 0, nb = 0;
  for (let i = 0; i < a.length; i++) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  return dot / (Math.sqrt(na * nb) || 1);
}

// ponytail: one fixed bar from a single PC check (patient 0.54-0.78, doctor 0.14, 2026-12-03); retune with real visit
// recordings.
const SAME_VOICE = 0.4;
// Under a second there is too little voice to judge ("네", "아니요").
const SHORTEST_JUDGED = 1.0;

const seconds = (samples: Float32Array) => samples.length / SAMPLE_RATE;

/** Live, one utterance at a time: like the patient's sample or not; too short to say. */
export function liveSpeaker(voice: Float32Array | null, samples: Float32Array, patientSample: Float32Array): LiveSpeaker {
  if (!voice || seconds(samples) < SHORTEST_JUDGED) return "unsure";
  return cosine(voice, patientSample) >= SAME_VOICE ? "patient" : "doctor";
}

const mean = (vectors: Float32Array[]) => {
  const sum = new Float32Array(vectors[0].length);
  for (const vector of vectors) vector.forEach((value, index) => { sum[index] += value; });
  return sum;
};

/** After the visit, all together: the patient's voice is the sample plus every long utterance like it, the
 * doctor's every other long one; each utterance goes to the nearer. A short one too unclear to place answers the
 * one before it, so it is the other speaker ("어디가 아프세요?" "배요."). */
export function finalSpeakers(
  utterances: Array<{ voice: Float32Array | null; samples: Float32Array }>,
  patientSample: Float32Array,
): Speaker[] {
  const judged = utterances.map(({ voice, samples }) => voice !== null && seconds(samples) >= SHORTEST_JUDGED);
  const first = utterances.map(({ voice }, index) =>
    judged[index] && cosine(voice!, patientSample) >= SAME_VOICE ? "patient" : "doctor");
  const patientVoices = [patientSample, ...utterances.filter((_, i) => judged[i] && first[i] === "patient").map((u) => u.voice!)];
  const doctorVoices = utterances.filter((_, i) => judged[i] && first[i] === "doctor").map((u) => u.voice!);
  const patientCenter = mean(patientVoices);
  const doctorCenter = doctorVoices.length > 0 ? mean(doctorVoices) : null;
  const speakers: Speaker[] = [];
  utterances.forEach(({ voice }, index) => {
    if (voice && doctorCenter) {
      const [p, d] = [cosine(voice, patientCenter), cosine(voice, doctorCenter)];
      if (judged[index] || Math.abs(p - d) > 0.15) {
        speakers.push(p >= d ? "patient" : "doctor");
        return;
      }
    } else if (judged[index]) {
      speakers.push(first[index]);
      return;
    }
    const before = speakers[index - 1];
    speakers.push(before === "patient" ? "doctor" : before === "doctor" ? "patient" : "doctor");
  });
  return speakers;
}

// Final pass (2026-12-04): on 7 role-play recordings the live utterances (loudness, then one speaker per
// utterance with the next short one taken as the other person) put 75.9% of speech under the right speaker and
// left 29.5% of characters wrong; Silero speech + two voice groups + a speaker check every 0.5 s inside each piece
// put 97.0% under the right speaker and 7.8% wrong. Nothing assumes the two take turns: a doctor may speak twice.

const VAD_ON = 0.5;
const VAD_PAUSE = 0.3; // seconds of no speech that end a piece; turns in a visit are often closer than 0.6 s
const VAD_SHORTEST = 0.25;
const VAD_LONGEST = 15;
const VAD_PAD = 0.1; // kept before and after, so first and last sounds are not cut

/** Speech pieces [start, end) in samples from Silero's probability per window. */
export function speechSegments(probs: number[], window: number, total: number): Array<[number, number]> {
  const seconds = (count: number) => (count * window) / SAMPLE_RATE;
  const out: Array<[number, number]> = [];
  const pad = Math.round(VAD_PAD * SAMPLE_RATE);
  const close = (start: number, end: number) => {
    if (seconds(end - start) >= VAD_SHORTEST) out.push([Math.max(0, start * window - pad), Math.min(total, end * window + pad)]);
  };
  let start = -1;
  let lastSpeech = -1;
  probs.forEach((prob, index) => {
    if (prob >= VAD_ON) {
      if (start < 0) start = index;
      lastSpeech = index;
      if (seconds(index + 1 - start) >= VAD_LONGEST) {
        close(start, index + 1);
        start = -1;
      }
    } else if (start >= 0 && seconds(index - lastSpeech) >= VAD_PAUSE) {
      close(start, lastSpeech + 1);
      start = -1;
    }
  });
  if (start >= 0) close(start, lastSpeech + 1);
  return out;
}

/** Two voice groups: start from the two least alike long pieces, then 2-means on cosine. */
export function voiceCenters(voices: Float32Array[], lengths: number[]): [Float32Array, Float32Array] {
  const pool = voices.filter((_, i) => lengths[i] >= SHORTEST_JUDGED);
  const m = pool.length >= 2 ? pool : voices;
  let [a, b] = [0, Math.min(1, m.length - 1)];
  m.forEach((u, i) => m.forEach((v, j) => { if (j > i && cosine(u, v) < cosine(m[a], m[b])) [a, b] = [i, j]; }));
  let centers: [Float32Array, Float32Array] = [m[a], m[b]];
  for (let round = 0; round < 20; round += 1) {
    const groups: Float32Array[][] = [[], []];
    for (const v of m) groups[cosine(v, centers[0]) >= cosine(v, centers[1]) ? 0 : 1].push(v);
    const next = groups.map((group, k) => (group.length ? mean(group) : centers[k])) as [Float32Array, Float32Array];
    if (next.every((c, k) => cosine(c, centers[k]) > 0.99999)) break;
    centers = next;
  }
  return centers;
}

// Which group is the doctor, from how each talks (2026-12-04): the doctor speaks up to the listener (-세요, -셨-) and
// offers (드릴게요, 보겠습니다); the patient speaks plainly about themself (아파요, 했어요, 제가). On the 7 role-play
// recordings the doctor's side scored +1.9 to +5.2 above the patient's, so a clear minus means the roles are swapped
// (for example the doctor spoke during the 6 s voice sample).
const DOCTOR_TALK = /세요|셨|시나요|십니까|시고|드릴|드리|겠습니다|봅시다|볼게요|합시다/g;
const PATIENT_TALK = /했어요|아파요|아프고|같아요|거든요|저는|제가|저도|있어요|없어요|됐어요|났어요|먹었/g;
const talkScore = (text: string) =>
  (((text.match(DOCTOR_TALK) ?? []).length - (text.match(PATIENT_TALK) ?? []).length) / Math.max(1, text.length)) * 100;

/** True when what the "doctor" side said sounds clearly more like a patient than what the "patient" side said. */
export function rolesLookSwapped(doctorText: string, patientText: string): boolean {
  return Boolean(doctorText && patientText) && talkScore(doctorText) - talkScore(patientText) <= -1.5;
}

const WINDOW_SECONDS = 1.5;
const HOP_SECONDS = 0.5;

/** The 1.5 s windows [start, end) of a speech piece, every 0.5 s; none for a piece too short to hold a change. */
export function voiceWindows(start: number, end: number): Array<[number, number]> {
  const win = WINDOW_SECONDS * SAMPLE_RATE;
  const hop = HOP_SECONDS * SAMPLE_RATE;
  const windows: Array<[number, number]> = [];
  if (end - start < win + hop) return windows;
  for (let t = start; t + win <= end; t += hop) windows.push([t, t + win]);
  return windows;
}

/** Who speaks where inside each piece: a 1.5 s window every 0.5 s goes to the nearer group; one odd window between
 * two agreeing ones is ignored; the piece is cut where the speaker changes (around the middle of the first new
 * window). Returns [start, end, group] in samples, group 0 or 1. */
export async function speakerPieces(
  segments: Array<[number, number]>,
  voices: Float32Array[],
  centers: [Float32Array, Float32Array],
  voiceAt: (start: number, end: number) => Promise<Float32Array | null>,
): Promise<Array<[number, number, 0 | 1]>> {
  const nearer = (v: Float32Array): 0 | 1 => (cosine(v, centers[0]) >= cosine(v, centers[1]) ? 0 : 1);
  const win = WINDOW_SECONDS * SAMPLE_RATE;
  const out: Array<[number, number, 0 | 1]> = [];
  for (const [index, [start, end]] of segments.entries()) {
    const windows = voiceWindows(start, end);
    const starts = windows.map(([t]) => t);
    if (starts.length === 0) {
      out.push([start, end, nearer(voices[index])]);
      continue;
    }
    const labels: Array<0 | 1> = [];
    for (const t of starts) {
      const v = await voiceAt(t, t + win);
      labels.push(v ? nearer(v) : nearer(voices[index]));
    }
    for (let i = 1; i < labels.length - 1; i += 1) if (labels[i - 1] === labels[i + 1]) labels[i] = labels[i - 1];
    let pieceStart = start;
    let current = labels[0];
    starts.forEach((t, i) => {
      if (labels[i] === current) return;
      const cut = t + win / 2;
      out.push([pieceStart, cut, current]);
      [pieceStart, current] = [cut, labels[i]];
    });
    out.push([pieceStart, end, current]);
  }
  return out;
}

const RUN_LONGEST = 28 * SAMPLE_RATE; // stay inside one 30 s whisper window
const RUN_GAP = new Float32Array(0.3 * SAMPLE_RATE);

/** One speaker's consecutive utterances with their audio joined, so the final pass hears whole sentences. 2026-12-04
 * phone test: 1.6-2 s pieces cut at a 0.6 s pause, written alone, lost "타이레놀 한 알" "페니실린 알레르기" "인후염";
 * the same audio written whole kept them all. Returns the indexes of the utterances in each run. */
export function speakerRuns(speakers: Speaker[], samples: Float32Array[]): Array<{ speaker: Speaker; items: number[]; samples: Float32Array }> {
  const runs: Array<{ speaker: Speaker; items: number[]; length: number }> = [];
  speakers.forEach((speaker, index) => {
    const last = runs[runs.length - 1];
    const length = samples[index].length;
    if (last?.speaker === speaker && last.length + RUN_GAP.length + length <= RUN_LONGEST) {
      last.items.push(index);
      last.length += RUN_GAP.length + length;
    } else runs.push({ speaker, items: [index], length });
  });
  return runs.map(({ speaker, items, length }) => {
    const joined = new Float32Array(length);
    let at = 0;
    items.forEach((item, n) => {
      if (n > 0) at += RUN_GAP.length;
      joined.set(samples[item], at);
      at += samples[item].length;
    });
    return { speaker, items, samples: joined };
  });
}

export type DoctorNotes = Record<"진단" | "검사" | "약과 먹는 법" | "다시 올 때" | "생활 안내" | "그 밖의 말", string[]>;

// What a doctor's sentence is about, first match wins. Sentences, not exact fields: the patient rereads the doctor's
// own words under a heading rather than a guessed drug name.
const NOTE_KINDS: Array<[keyof DoctorNotes, RegExp]> = [
  ["다시 올 때", /다시\s*(?:오|와|방문|내원)|재방문|재진|내원하|예약|(?:면|때)\s*(?:바로\s*)?(?:오세요|와요|와\s*주세요|응급실)/],
  ["진단", /(?:으로|로)\s*(?:보여|보이|보입|생각|판단|의심)|진단|(?:염|증|감기|독감|장염|위염)(?:이에요|이네요|입니다|같아요|인\s*것\s*같)/],
  ["검사", /검사|엑스레이|x-?ray|씨티|ct|초음파|피\s*뽑|혈액|소변\s*받|사진\s*찍/i],
  ["약과 먹는 법", /약(?!간)|처방|드릴게요|드세요|복용|하루\s*\S+\s*번|식후|식전|자기\s*전|연고|바르|뿌리|주사|파스/],
  ["생활 안내", /하지\s*마|피하|드시지\s*마|마시지\s*마|쉬세요|쉬시|물\s*(?:을\s*)?많이|운동|금주|금연|술|담배|주의|조심|찜질|안정/],
];

/** A line cut into sentences. The final transcript comes as one run of words with no punctuation (2026-12-06 phone:
 * a doctor's turn of 280-300 letters, questions and all), so a sentence also ends after a word ending 요·다·죠·까
 * ("…오세요 ", "…합니다 "); "둘 다 없어요" stays whole, as 다 alone is a word there. */
export function sentencesOf(line: string): string[] {
  return line.split(/(?<=[.?!]|[가-힣][요다죠까])\s+/).map((part) => part.trim()).filter(Boolean);
}

/** The doctor's lines sorted by what they are about. */
export function sortDoctorNotes(lines: string[]): DoctorNotes {
  const notes: DoctorNotes = { 진단: [], 검사: [], "약과 먹는 법": [], "다시 올 때": [], "생활 안내": [], "그 밖의 말": [] };
  for (const line of lines) {
    for (const sentence of sentencesOf(line)) {
      const kind = NOTE_KINDS.find(([, pattern]) => pattern.test(sentence))?.[0] ?? "그 밖의 말";
      notes[kind].push(sentence);
    }
  }
  return notes;
}

/** The live caption words as lines by speaker (2026-12-05: the whole caption sentence took the speaker of the last
 * finished piece, right 40.5% of the time on the 7 role-play recordings). Each word has the sample where it first
 * showed in the recognizer's guess; who spoke there is asked again on every redraw, so a voice worked out later still
 * moves the word. A word with no speaker yet goes with the word before (or after), one word alone between two of
 * the other speaker goes with them, and a line also ends where the recognizer ended a sentence. */
export function captionLines(
  sentences: Array<Array<{ text: string; at: number }>>,
  speakerAt: (at: number) => LiveSpeaker,
): Array<{ speaker: LiveSpeaker; text: string }> {
  const words = sentences.flatMap((sentence, index) => sentence.map((word, place) => ({ ...word, starts: place === 0 && index > 0 })));
  const who = words.map((word) => speakerAt(word.at));
  for (let i = 1; i < who.length; i += 1) if (who[i] === "unsure") who[i] = who[i - 1];
  for (let i = who.length - 2; i >= 0; i -= 1) if (who[i] === "unsure") who[i] = who[i + 1];
  for (let i = 1; i + 1 < who.length; i += 1) if (who[i - 1] === who[i + 1] && who[i] !== who[i - 1]) who[i] = who[i - 1];
  const lines: Array<{ speaker: LiveSpeaker; text: string }> = [];
  words.forEach((word, i) => {
    const last = lines.at(-1);
    if (last && last.speaker === who[i] && !word.starts) last.text += ` ${word.text}`;
    else lines.push({ speaker: who[i], text: word.text });
  });
  return lines;
}


// A question that honours the one asked ("숨이 차지는 않으세요?", "드셨어요?", "있으십니까?"): the doctor's, in a visit;
// the patient does not honour themselves. Ends in "?" (both recognizers write it).
const HONOURING_QUESTION = /(?:시|세|셨|십)[가-힣]{0,3}\?$/;

/** The doctor's questions that ended up in the patient's lines, given back to the doctor (2026-12-10): a short question
 * between two of the patient's sentences often has no pause before or after it, so it went with them, and the
 * patient's line then read the question as the patient's own word ("…숨이 차지는 않으세요?" → 호흡곤란 absent,
 * 진료 대화 v4 live screen). */
export function doctorQuestionsOut<T extends { speaker: Speaker | "unsure"; text: string }>(lines: T[]): T[] {
  const out: T[] = [];
  const add = (line: T, speaker: T["speaker"], text: string) => {
    const last = out[out.length - 1];
    if (last && last.speaker === speaker) last.text = `${last.text} ${text}`;
    else out.push({ ...line, speaker, text });
  };
  for (const line of lines) {
    if (line.speaker !== "patient") { add(line, line.speaker, line.text); continue; }
    for (const sentence of sentencesOf(line.text)) add(line, HONOURING_QUESTION.test(sentence) ? "doctor" : "patient", sentence);
  }
  return out;
}
