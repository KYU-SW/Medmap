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
    const loud = level >= Math.max(0.01, quiet * 2.5);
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

/** The doctor's lines sorted by what they are about. */
export function sortDoctorNotes(lines: string[]): DoctorNotes {
  const notes: DoctorNotes = { 진단: [], 검사: [], "약과 먹는 법": [], "다시 올 때": [], "생활 안내": [], "그 밖의 말": [] };
  for (const line of lines) {
    for (const sentence of line.split(/(?<=[.?!])\s+/).map((part) => part.trim()).filter(Boolean)) {
      const kind = NOTE_KINDS.find(([, pattern]) => pattern.test(sentence))?.[0] ?? "그 밖의 말";
      notes[kind].push(sentence);
    }
  }
  return notes;
}
