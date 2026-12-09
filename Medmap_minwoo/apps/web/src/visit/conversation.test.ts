import { describe, expect, it } from "vitest";
import { type LiveSpeaker, captionLines, finalSpeakers, keepAhead, liveSpeaker, rolesLookSwapped, sortDoctorNotes, speakerPieces, speakerRuns, speechSegments, UtteranceSplitter, voiceCenters } from "./conversation";
import { fbank } from "./fbank";

const RATE = 16_000;
const quiet = (seconds: number) => Float32Array.from({ length: seconds * RATE }, (_, i) => 0.001 * Math.sin(i));
const tone = (seconds: number) => Float32Array.from({ length: seconds * RATE }, (_, i) => 0.2 * Math.sin(i / 5));
const join = (...parts: Float32Array[]) => {
  const all = new Float32Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const part of parts) { all.set(part, at); at += part.length; }
  return all;
};
const vector = (...values: number[]) => Float32Array.from({ length: 8 }, (_, i) => values[i] ?? 0);

describe("UtteranceSplitter", () => {
  it("cuts at pauses and keeps when each utterance started", () => {
    const audio = join(quiet(1), tone(1.5), quiet(1), tone(0.8), quiet(1));
    const splitter = new UtteranceSplitter();
    const found = [];
    // Chunks of the size the app's audio processor hands over.
    for (let at = 0; at < audio.length; at += 4096) found.push(...splitter.push(audio.subarray(at, at + 4096)));
    found.push(...splitter.flush());
    expect(found).toHaveLength(2);
    expect(found[0].start).toBeCloseTo(0.7, 1);
    expect(found[1].start).toBeCloseTo(3.2, 1);
    expect(found[0].samples.length / RATE).toBeGreaterThanOrEqual(1.5);
    expect(found[0].samples.length / RATE).toBeLessThan(2.2);
  });

  it("drops a click shorter than 0.3 s and returns the open utterance on flush", () => {
    const splitter = new UtteranceSplitter();
    expect(splitter.push(join(quiet(1), tone(0.1), quiet(1)))).toHaveLength(0);
    expect(splitter.push(tone(1))).toHaveLength(0);
    expect(splitter.flush()).toHaveLength(1);
  });

  it("keeps a quiet speaker under 2.5 times the room's level (2026-12-09)", () => {
    const room = (seconds: number) => Float32Array.from({ length: seconds * RATE }, (_, i) => 0.03 * Math.sin(i));
    const soft = (seconds: number) => Float32Array.from({ length: seconds * RATE }, (_, i) => 0.05 * Math.sin(i / 5));
    const splitter = new UtteranceSplitter();
    const found = splitter.push(join(room(10), soft(1.5), room(1)));
    expect(found).toHaveLength(1);
    expect(found[0].start).toBeCloseTo(9.7, 1);
  });
});

describe("who spoke", () => {
  const patient = vector(1, 0.1);
  const doctor = vector(0, 0, 1);
  const long = new Float32Array(2 * RATE);
  const short = new Float32Array(0.5 * RATE);

  it("judges a long utterance live against the patient's sample and leaves a short one unsure", () => {
    expect(liveSpeaker(vector(0.9, 0.2), long, patient)).toBe("patient");
    expect(liveSpeaker(doctor, long, patient)).toBe("doctor");
    expect(liveSpeaker(vector(0.9, 0.2), short, patient)).toBe("unsure");
  });

  it("after the visit gives an unclear short answer to the other speaker", () => {
    const speakers = finalSpeakers([
      { voice: vector(0.1, 0, 1), samples: long }, // 어디가 아프세요?
      { voice: vector(0.5, 0, 0.5), samples: short }, // 배요. (too short and halfway)
      { voice: vector(1, 0.2), samples: long },
      { voice: null, samples: short },
    ], patient);
    expect(speakers).toEqual(["doctor", "patient", "patient", "doctor"]);
  });
});

describe("sortDoctorNotes", () => {
  it("puts each of the doctor's sentences under what it is about", () => {
    const notes = sortDoctorNotes([
      "목이 약간 부었네요. 인후염으로 보여요. 해열제랑 소염제 사흘 치 드릴게요. 하루 세 번 식후에 드세요.",
      "물 많이 드시고 푹 쉬세요. 열이 39도 넘거나 숨이 차면 바로 다시 오세요. 피검사도 해 볼게요.",
    ]);
    expect(notes.진단).toEqual(["인후염으로 보여요."]);
    expect(notes["약과 먹는 법"]).toEqual(["해열제랑 소염제 사흘 치 드릴게요.", "하루 세 번 식후에 드세요."]);
    expect(notes["다시 올 때"]).toEqual(["열이 39도 넘거나 숨이 차면 바로 다시 오세요."]);
    expect(notes["생활 안내"]).toEqual(["물 많이 드시고 푹 쉬세요."]);
    expect(notes.검사).toEqual(["피검사도 해 볼게요."]);
    expect(notes["그 밖의 말"]).toEqual(["목이 약간 부었네요."]);
  });
});

describe("fbank", () => {
  it("gives 25 ms frames every 10 ms with 80 bins, centered per bin", () => {
    const { data, frames } = fbank(tone(1));
    expect(frames).toBe(98);
    expect(data.length).toBe(98 * 80);
    let sum = 0;
    for (let f = 0; f < frames; f++) sum += data[f * 80 + 10];
    expect(Math.abs(sum / frames)).toBeLessThan(1e-4);
  });
});

describe("speakerRuns", () => {
  it("joins one speaker's consecutive utterances, with a short gap, and starts a new run past 28 s", () => {
    const runs = speakerRuns(["doctor", "patient", "patient", "doctor", "patient", "patient"],
      [tone(1), tone(2), tone(1), tone(1), tone(20), tone(10)]);
    expect(runs.map((run) => [run.speaker, run.items])).toEqual([
      ["doctor", [0]], ["patient", [1, 2]], ["doctor", [3]], ["patient", [4]], ["patient", [5]]]);
    expect(runs[1].samples.length).toBe(3.3 * RATE);
    expect(runs[1].samples[2 * RATE + 0.3 * RATE]).toBe(tone(1)[0]);
  });
});

describe("whole-recording speakers", () => {
  it("speechSegments joins short gaps, splits long pauses, drops blips", () => {
    // 512-sample windows = 32 ms; 0.3 s pause ≈ 10 windows
    const probs = [...Array(20).fill(0.9), ...Array(5).fill(0.1), ...Array(20).fill(0.9), ...Array(15).fill(0.1), ...Array(3).fill(0.9), ...Array(15).fill(0.1)];
    const total = probs.length * 512;
    expect(speechSegments(probs, 512, total)).toEqual([[0, 45 * 512 + 1600]]);
  });

  it("voiceCenters finds two groups and speakerPieces cuts where the voice changes, even twice in a row", async () => {
    const A = vector(1, 0.1), B = vector(0.1, 1);
    const centers = voiceCenters([A, B, vector(0.9, 0.2), vector(0.2, 0.9)], [2, 2, 2, 2]);
    expect(centers[0][0]).toBeGreaterThan(centers[0][1]);
    expect(centers[1][1]).toBeGreaterThan(centers[1][0]);
    // 6 s piece: doctor (A) 0–3 s, patient (B) 3–6 s; the fake voice reads the sign of the audio
    const audio = Float32Array.from({ length: 6 * RATE }, (_, i) => (i < 3 * RATE ? 1 : -1));
    const voiceAt = async (start: number, end: number) => (audio.subarray(start, end).reduce((n, x) => n + x, 0) >= 0 ? A : B);
    const pieces = await speakerPieces([[0, 6 * RATE], [6 * RATE - 100, 6 * RATE]], [A, A], centers, voiceAt);
    expect(pieces.map(([, , g]) => g)).toEqual([0, 1, 0]);
    expect(Math.abs(pieces[0][1] - 3 * RATE)).toBeLessThanOrEqual(RATE);
  });
});

describe("rolesLookSwapped", () => {
  const doctor = "언제부터 아프셨어요? 열은 없으세요? 약 처방해 드릴게요. 사흘 뒤에 다시 보겠습니다.";
  const patient = "어제 저녁부터 배가 아파요. 제가 두 번 토했어요. 열은 없어요.";
  it("keeps the roles when each side talks like its role, flips them when clearly reversed", () => {
    expect(rolesLookSwapped(doctor, patient)).toBe(false);
    expect(rolesLookSwapped(patient, doctor)).toBe(true);
    expect(rolesLookSwapped("", doctor)).toBe(false);
  });
});

describe("captionLines", () => {
  const words = (text: string, from: number) => text.split(" ").map((word, i) => ({ text: word, at: from + i }));
  // doctor speaks before 10, the patient from 10
  const speakerAt = (at: number): LiveSpeaker => (at < 0 ? "unsure" : at < 10 ? "doctor" : "patient");

  it("cuts one recognized sentence where the speaker changes", () => {
    expect(captionLines([words("어디가 아프세요 배가 아파요", 8)], speakerAt)).toEqual([
      { speaker: "doctor", text: "어디가 아프세요" },
      { speaker: "patient", text: "배가 아파요" },
    ]);
  });

  it("gives an unknown word the speaker next to it and ignores one odd word", () => {
    expect(captionLines([words("네 그래요", -5), words("언제부터", 12)], speakerAt)).toEqual([
      { speaker: "patient", text: "네 그래요" },
      { speaker: "patient", text: "언제부터" },
    ]);
    const odd = (at: number): LiveSpeaker => (at === 2 ? "patient" : "doctor");
    expect(captionLines([words("하나 둘 셋 넷", 0)], odd)).toEqual([{ speaker: "doctor", text: "하나 둘 셋 넷" }]);
  });
});

describe("keepAhead", () => {
  const ahead = { segments: [[0, 10], [20, 30]] as Array<[number, number]>,
    built: { speakers: ["doctor", "patient", "patient"] as const, ranges: [[0, 10], [20, 25], [25, 30]] as Array<[number, number]> } };
  it("keeps the pieces the write-ahead had, takes the end's for the new ones", () => {
    const fresh = { speakers: ["patient", "doctor", "doctor"] as const, ranges: [[0, 10], [20, 30], [40, 50]] as Array<[number, number]> };
    expect(keepAhead([[0, 10], [20, 30], [40, 50]], { ...fresh, speakers: [...fresh.speakers] }, { ...ahead, built: { ...ahead.built, speakers: [...ahead.built.speakers] } }))
      .toEqual({ speakers: ["doctor", "patient", "patient", "doctor"], ranges: [[0, 10], [20, 25], [25, 30], [40, 50]] });
  });
  it("takes the end's whole when the first piece changed", () => {
    const fresh = { speakers: ["patient" as const], ranges: [[0, 12]] as Array<[number, number]> };
    expect(keepAhead([[0, 12]], fresh, { ...ahead, built: { ...ahead.built, speakers: [...ahead.built.speakers] } })).toBe(fresh);
  });
});
