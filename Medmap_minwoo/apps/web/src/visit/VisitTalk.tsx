// "진료 대화" screen (2026-12-03 user decision): record the visit, show roughly who said what while it goes on, and
// after it ends keep an accurate record split into the doctor's words (sorted by topic) and the patient's.
// Audio never leaves the phone and is not kept; only the text is saved, on this phone.
import { useEffect, useRef, useState } from "react";
import { extractIntake } from "../intake/extractor";
import { DeviceStt, deviceSttReady, Whisper, Zipformer, pcm16Base64, usesPhoneStt, within } from "../phoneStt";
import { encodeMonoWav, hasSpeech, joinChunks, tidyCaption, trimSilence } from "../speechAudio";
import { captionLines, cosine, doctorQuestionsOut, finalSpeakers, liveSpeaker, rolesLookSwapped, sortDoctorNotes, speakerPieces, speakerRuns, UtteranceSplitter, voiceCenters, voiceWindows, type LiveSpeaker, type Speaker } from "./conversation";
import { byRank, checkAgainstPrevisit, type CheckItem } from "./previsitCheck";
import { loadTalks, saveTalks, type Line, type Talk } from "./talkStore";
import { medicineDaysOf, returnRulesOf } from "./returnRules";
import { askedSymptoms, withEdits, type AskedEdit, type AskedSymptom } from "./askedSymptoms";
import { loadVad, type VadStream } from "./vad";
import { homeVoice } from "./homeVoice";
import { fixSoundAlike } from "./soundAlike";
import { loadVoiceModel, type VoiceModel } from "./voiceModel";
import { spokenNumbersToDigits } from "../transcriptCheck";
import type { VisitSummary } from "../visitSummary";

type Utterance = { start: number; samples: Float32Array; voice: Float32Array | null; live: LiveSpeaker; caption: string };
type Phase = "intro" | "sample" | "recording" | "finishing" | "result";

const SAMPLE_SECONDS = 6;

// Developer testing only (2026-12-04 user decision): with localStorage "medmap.keepTalkAudio" = "1", set from the
// developer tools (no button), the voice sample and the talk are also kept on this phone (IndexedDB
// "medmap-test-audio") so the same role-play recording can be fed again to compare STT changes. Off for everyone else.
const KEEP_AUDIO = typeof localStorage !== "undefined" && localStorage.getItem("medmap.keepTalkAudio") === "1";

/** The final pass over the whole talk, mostly done while the visit is recorded (2026-12-04, the phone took about
 * 3.5 minutes after a 1.5-minute talk when it all waited for the end): Silero speech pieces as the sound comes in,
 * the voice of every finished piece and of its 1.5 s windows (conversation.ts). At the end only the two voice groups,
 * the speaker of each window and the last piece are left. The group nearer the patient's sample is the patient. */
// 2026-12-05 phone: 2 threads cleanup 26-66 s, 1 thread 31-61 s with live captions no better (21.3% vs 12.0%).
const AHEAD_THREADS = 2;
// About how long after a word is said it shows in the built-in recognizer's guess, in samples.
const WORD_LAG = 8_000;
// PC: the run still going on is written ahead once this much of it (in samples) is finished and not written.
const TAIL_PART = 3 * 16_000; // 6 s left the doctor's last words in quick captions on screen (2026-12-10)
const runKey = (ranges: Array<[number, number]>) => ranges.map(([start, end]) => `${start}:${end}`).join(",");

/** The finished part of the talk as written ahead (PC): its lines and where it ends, in samples. */
type AheadView = { lines: Array<{ speaker: Speaker; text: string }>; end: number };

function wholeTalkTracker(vad: VadStream, voiceOf: VoiceModel, patientSample: Float32Array, onWritten?: (view: AheadView) => void) {
  let audio = new Float32Array(60 * 16_000);
  let length = 0;
  let asked = 0; // finished pieces whose voices are on their way
  const voices = new Map<string, Promise<Float32Array | null>>();
  const voiceAt = (start: number, end: number, urgent = false) => {
    const key = `${start}:${end}`;
    let voice = voices.get(key);
    if (!voice) {
      voice = voiceOf(audio.slice(start, end), urgent).catch(() => null);
      voices.set(key, voice);
    }
    return voice;
  };
  // Voices already worked out, by where they are in the talk, for who said each live caption word (speakerAt).
  type Heard = { start: number; end: number; voice: Float32Array };
  const heardPieces: Heard[] = [];
  const heardWindows: Heard[] = [];
  const ask = (segments: Array<[number, number]>, upTo: number) => {
    for (; asked < upTo; asked += 1) {
      const [start, end] = segments[asked];
      void voiceAt(start, end, true).then((voice) => {
        latest = liveSpeaker(voice, audio.subarray(start, end), patientSample);
        if (voice) heardPieces.push({ start, end, voice });
      });
      for (const [from, to] of voiceWindows(start, end)) {
        void voiceAt(from, to).then((voice) => { if (voice) heardWindows.push({ start: from, end: to, voice }); });
      }
    }
  };
  // The two voice groups from the pieces heard so far (over a second long), worked out again when there are more.
  let groups: { centers: [Float32Array, Float32Array]; patient: 0 | 1 } | null = null;
  let groupedFrom = 0;
  const speakerOf = ({ start, end, voice }: Heard): LiveSpeaker => {
    const long = heardPieces.filter((piece) => piece.end - piece.start >= 16_000);
    if (long.length < 2) return liveSpeaker(voice, audio.subarray(start, end), patientSample);
    if (long.length !== groupedFrom) {
      const centers = voiceCenters(long.map((piece) => piece.voice), long.map((piece) => (piece.end - piece.start) / 16_000));
      groups = { centers, patient: cosine(centers[0], patientSample) >= cosine(centers[1], patientSample) ? 0 : 1 };
      groupedFrom = long.length;
    }
    const group = cosine(voice, groups!.centers[0]) >= cosine(voice, groups!.centers[1]) ? 0 : 1;
    return group === groups!.patient ? "patient" : "doctor";
  };
  let latest: LiveSpeaker = "unsure";
  let pushing: Promise<void> = Promise.resolve();

  /** Speakers and pieces for the given speech pieces (the whole talk at the end, the finished part while going on). */
  async function build(segments: Array<[number, number]>) {
    const found = await Promise.all(segments.map(([start, end]) => voiceAt(start, end)));
    const known = found.flatMap((voice, index) => (voice ? [{ voice, length: (segments[index][1] - segments[index][0]) / 16_000 }] : []));
    if (known.length < 2) return null;
    // A piece too short for a voice takes the voice of the piece before it (or after, at the start).
    const pieceVoices = found.map((voice, index) => voice ?? found.slice(0, index).reverse().find(Boolean) ?? found.find(Boolean)!) as Float32Array[];
    const centers = voiceCenters(known.map((k) => k.voice), known.map((k) => k.length));
    const patientGroup = cosine(centers[0], patientSample) >= cosine(centers[1], patientSample) ? 0 : 1;
    const pieces = await speakerPieces(segments, pieceVoices, centers, voiceAt);
    return {
      speakers: pieces.map(([, , group]): Speaker => (group === patientGroup ? "patient" : "doctor")),
      ranges: pieces.map(([start, end]): [number, number] => [start, end]),
    };
  }

  // The patient's finished runs are written with turbo while the visit goes on (2026-12-05), keyed by their exact
  // audio pieces: at the end a patient run cut the same way takes that text instead of waiting for turbo. On the 7
  // role-play recordings (PC, local-cache/visit-scenarios/ahead_sim.py) 50 of 59 final patient runs were cut the same
  // way when checked every 5 s after the first 20 s. One write at a time on AHEAD_THREADS, so the live captions keep up
  // (2026-12-04: 4 threads and every finished stretch slowed everything and nothing was reused).
  const written = new Map<string, Promise<string>>();
  // PC (2026-12-09): the GPU writes a run in about 0.2 s, so it checks from the start and every 2 s.
  let checkedAt = (usesPhoneStt ? 20 : 2) * 16_000;
  let writing = false;
  let ended = false;
  type Ranges = Array<[number, number]>;
  /** PC: these pieces as texts written ahead (longest first) and the stretches between them not written yet, in order.
   * Any stretch (2026-12-10), not only from the start: a run whose first piece was cut otherwise at the end kept
   * nothing written and was all written again. */
  const partsOf = (ranges: Ranges) => {
    const parts: Array<Promise<string> | Ranges> = [];
    let gap: Ranges = [];
    for (let at = 0; at < ranges.length;) {
      let to = ranges.length;
      while (to > at && !written.has(runKey(ranges.slice(at, to)))) to -= 1;
      if (to === at) { gap.push(ranges[at]); at += 1; continue; }
      if (gap.length) { parts.push(gap); gap = []; }
      parts.push(written.get(runKey(ranges.slice(at, to)))!);
      at = to;
    }
    if (gap.length) parts.push(gap);
    return parts;
  };
  const gapsOf = (ranges: Ranges) => partsOf(ranges).filter((part): part is Ranges => Array.isArray(part));
  /** The pieces as one run: joined as speakerRuns joins them (all of them must fit in one run). */
  const joined = (ranges: Ranges) =>
    speakerRuns(ranges.map((): Speaker => "doctor"), ranges.map(([start, end]) => audio.subarray(start, end)));
  /** PC: the text of these pieces from what is written, the pieces not written yet sent now. */
  const textOf = (ranges: Ranges): Promise<string> => {
    const all = partsOf(ranges).flatMap((part) =>
      (Array.isArray(part) ? joined(part).map((run) => toText(run.samples, false, false)) : [part]));
    return all.length === 1 ? all[0] : Promise.all(all).then((texts) => texts.filter(Boolean).join(" "));
  };
  /** PC: writes the pieces not written yet, as one or more runs. */
  async function writeRest(ranges: Ranges) {
    for (const gap of gapsOf(ranges)) {
      for (const run of joined(gap)) {
        if (ended) return;
        const key = runKey(run.items.map((item) => gap[item]));
        const text = toText(run.samples, false, false);
        written.set(key, text);
        await text.catch(() => written.delete(key));
      }
    }
  }
  async function writeAhead(segments: Array<[number, number]>) {
    writing = true;
    try {
      const built = await build(segments);
      if (!built) return;
      const runs = speakerRuns(built.speakers, built.ranges.map(([start, end]) => audio.subarray(start, end)));
      const rangesOf = (run: { items: number[] }) => run.items.map((item) => built.ranges[item]);
      for (const run of runs.slice(0, -1)) { // the last run may go on
        const key = runKey(rangesOf(run));
        if (written.has(key)) continue;
        if (!usesPhoneStt) {
          await writeRest(rangesOf(run));
          continue;
        }
        // The phone writes the patient's runs only (the doctor's go to the Zipformer at the end).
        if (run.speaker !== "patient") continue;
        const text = Whisper.transcribe({ pcm16: pcm16Base64([run.samples]), threads: AHEAD_THREADS, background: true }).then((result) => tidyCaption(result.transcript));
        written.set(key, text);
        await text.catch(() => written.delete(key));
      }
      // PC (2026-12-09): the run still going on is written in parts of 6 s or more as its pieces finish. The doctor's
      // closing explanation (14-23 s) was written only at the end and took 2.6-3.5 s of the 3.3-8.7 s finish.
      const tail = runs.at(-1);
      if (!usesPhoneStt && tail) {
        const ranges = rangesOf(tail);
        if (gapsOf(ranges).flat().reduce((sum, [start, end]) => sum + end - start, 0) >= TAIL_PART) await writeRest(ranges);
      }
      // PC (2026-12-09): the screen shows these lines, cut and split by speaker as the final pass does, in place of
      // the live pieces (cut by loudness, a question and its answer often in one piece under one speaker).
      if (onWritten) {
        const done = runs.slice(0, -1);
        const texts = await Promise.all(done.map((run) => (gapsOf(rangesOf(run)).length === 0 ? textOf(rangesOf(run)) : Promise.resolve("")).catch(() => "")));
        const lines = done.map((run, index) => ({ speaker: run.speaker, text: texts[index] }));
        let end = done.length > 0 ? built.ranges[done.at(-1)!.items.at(-1)!][1] : 0;
        // PC (2026-12-10): also the part of the run still going on that is written already. The doctor's closing
        // explanation stayed in quick captions until it ended ("편도통", "해렴", "하우생제": 6 of 28 medical terms off
        // on the 7 role-play talks' live screen as they ended, all right in the accurate lines).
        if (!usesPhoneStt && tail) {
          const ranges = rangesOf(tail);
          const parts: Array<Promise<string>> = [];
          let at = 0;
          while (at < ranges.length) { // the written stretches from its start, longest first
            let to = ranges.length;
            while (to > at && !written.has(runKey(ranges.slice(at, to)))) to -= 1;
            if (to === at) break;
            parts.push(written.get(runKey(ranges.slice(at, to)))!);
            at = to;
          }
          const text = at > 0 ? (await Promise.all(parts.map((part) => part.catch(() => "")))).filter(Boolean).join(" ") : "";
          if (text) {
            lines.push({ speaker: tail.speaker, text });
            end = ranges[at - 1][1];
          }
        }
        onWritten({ lines, end });
      }
    } finally {
      writing = false;
    }
  }

  return {
    /** Who spoke in the last finished piece, for the live captions. */
    latest: () => latest,
    /** How much of the talk has come in, in samples. */
    heardLength: () => length,
    /** Who was speaking at this sample, from the nearest 1.5 s window around it, else the piece it is in (or one
     * within 0.5 s, for a word said just before a pause); unsure while nothing there has a voice yet. */
    speakerAt(at: number): LiveSpeaker {
      let best: Heard | undefined;
      for (const window of heardWindows) {
        if (window.start <= at && at < window.end
          && (!best || Math.abs((window.start + window.end) / 2 - at) < Math.abs((best.start + best.end) / 2 - at))) best = window;
      }
      best ??= heardPieces.find((piece) => piece.start <= at && at < piece.end)
        ?? heardPieces.find((piece) => piece.start - 8_000 <= at && at < piece.end + 8_000);
      return best ? speakerOf(best) : "unsure";
    },
    push(chunk: Float32Array) {
      if (length + chunk.length > audio.length) {
        const bigger = new Float32Array(audio.length * 2);
        bigger.set(audio.subarray(0, length));
        audio = bigger;
      }
      audio.set(chunk, length);
      length += chunk.length;
      const total = length;
      pushing = vad.push(chunk).then(() => {
        const segments = vad.segments(total);
        ask(segments, segments.length - 1); // the last piece may still be going on
        // Not once the talk ends (2026-12-09): a run cut otherwise there was written twice and slowed the end.
        if (!writing && !ended && total >= checkedAt) {
          checkedAt = total + (usesPhoneStt ? 5 : 2) * 16_000;
          void writeAhead(segments.slice(0, -1));
        }
      });
    },
    /** Everything heard, for the test copy. */
    heard: () => audio.slice(0, length),
    async finish() {
      ended = true;
      await pushing;
      const segments = vad.segments(length);
      ask(segments, segments.length);
      // The whole talk decided again (2026-12-10): keeping the write-ahead's speakers (keepAhead) cut v4's finish
      // 8.0 -> 6.1 s but froze an early wrong guess ("어떤 느낌으로 아프세요?" as the patient's, speakers 96.4 -> 93.1%).
      const built = segments.length > 0 ? await build(segments) : null;
      if (!built) return null;
      return {
        speakers: built.speakers,
        samples: built.ranges.map(([start, end]) => audio.slice(start, end)),
        /** The text written while recording for a run made of these pieces, if any. */
        written: (items: number[]) => {
          const ranges = items.map((item) => built.ranges[item]);
          // PC: the parts written while recording, and the rest sent now.
          return usesPhoneStt || partsOf(ranges).every((part) => Array.isArray(part)) ? written.get(runKey(ranges)) : textOf(ranges);
        },
      };
    },
  };
}

function keepTestAudio([sample, talk]: Float32Array[]): Promise<void> {
  const int16 = (samples: Float32Array | undefined) =>
    Int16Array.from(samples ?? [], (value) => Math.max(-32768, Math.min(32767, Math.round(value * 32767))));
  return new Promise((resolve, reject) => {
    const open = indexedDB.open("medmap-test-audio", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("talks", { autoIncrement: true });
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const store = open.result.transaction("talks", "readwrite");
      store.objectStore("talks").add({ savedAt: new Date().toISOString(), sample: int16(sample), talk: int16(talk) });
      store.oncomplete = () => resolve();
      store.onerror = () => reject(store.error);
    };
  });
}
const TAP_URL = URL.createObjectURL(new Blob([`registerProcessor("medmap-tap", class extends AudioWorkletProcessor {
  block = new Float32Array(4096); filled = 0;
  process(inputs) {
    const input = inputs[0][0];
    for (let i = 0; input && i < input.length; i += 1) {
      this.block[this.filled++] = input[i];
      if (this.filled === this.block.length) { this.port.postMessage(this.block); this.block = new Float32Array(4096); this.filled = 0; }
    }
    return true;
  }
});`], { type: "text/javascript" }));
const WHO = { patient: "환자", doctor: "의사", unsure: "확인 중" } as const;

// Phone: whisper.cpp on the phone (base for the live caption, turbo after). Browser: the PC server.
async function toText(samples: Float32Array, quick: boolean, trim = true): Promise<string> {
  if (usesPhoneStt) {
    // trim: loudness-based edge cut for the live pieces; the VAD pieces are already cut and a quiet doctor fell under its bar
    const pcm16 = pcm16Base64([trim ? trimSilence(samples) : samples]);
    const result = quick ? await Whisper.preview({ pcm16 }) : await Whisper.transcribe({ pcm16 });
    return tidyCaption(result.transcript);
  }
  const form = new FormData();
  form.append("file", encodeMonoWav([samples], 16_000), "utterance.wav");
  const response = await fetch(`/v1/stt/transcribe${quick ? "?quick=true" : ""}`, { method: "POST", body: form });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail ?? "음성 변환 실패");
  return String(data.transcript ?? "").trim();
}

// The live lines with misheard medicine and diagnosis words fixed as the final lines are (2026-12-10), each text once.
const fixedTexts = new Map<string, string>();
function liveFixed(text: string): string {
  let fixed = fixedTexts.get(text);
  if (fixed === undefined) fixedTexts.set(text, (fixed = fixSoundAlike(text)));
  return fixed;
}

/** Consecutive utterances of one speaker read as one line. */
function joinLines(speakers: Speaker[], texts: string[]): Line[] {
  const lines: Line[] = [];
  speakers.forEach((speaker, index) => {
    const text = texts[index].trim();
    if (!text) return;
    const last = lines[lines.length - 1];
    if (last?.speaker === speaker) last.text = `${last.text} ${text}`;
    else lines.push({ speaker, text });
  });
  return lines;
}

const MIC_ICON = (
  <svg viewBox="0 0 24 24" width={24} height={24} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
    <rect x="9" y="2" width="6" height="12" rx="3" /><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4" />
  </svg>
);

const STATE_MARK = { talked: "✓ 이야기함", unsaid: "이야기하지 않음", denied: "진료 중에 없다고 함", asked: "의사가 물었지만 답은 확인 필요" } as const;

const KIND_LABEL = { 알레르기: "알레르기", "위험 신호": "증상", 증상: "증상", 복용약: "복용약" } as const;
const TOP = 5;

function CheckRow({ item }: { item: CheckItem }) {
  return (
    <li className={`check-item check-item--${item.state}${item.important ? " check-item--important" : ""}`}>
      {/* under an "아직 이야기하지 않은" heading the state goes without saying; only a danger sign gets a tag */}
      {(item.state !== "unsaid" || item.kind === "위험 신호") && (
        <span className="check-item__state">{item.state === "unsaid" ? "위험 신호" : STATE_MARK[item.state]}</span>
      )}
      <strong>{item.name}</strong> <span className="muted">{item.note}</span>
    </li>
  );
}

/** Up to five rows, the rest behind a button (2026-12-05 user: never list everything from top to bottom). */
function TopRows({ items, more }: { items: CheckItem[]; more: string }) {
  const sorted = [...items].sort(byRank);
  const rest = sorted.slice(TOP);
  return (
    <>
      <ul>{sorted.slice(0, TOP).map((item) => <CheckRow key={item.kind + item.name} item={item} />)}</ul>
      {rest.length > 0 && (
        <details className="previsit-check__more">
          <summary>{more} {rest.length}개 더 보기</summary>
          <ul>{rest.map((item) => <CheckRow key={item.kind + item.name} item={item} />)}</ul>
        </details>
      )}
    </>
  );
}

/** Before-the-visit items: what is still unsaid, split into 증상 / 복용약 / 알레르기, most important first; what was
 * already said folded at the bottom (2026-12-05 user request). */
function PrevisitCheck({ items, live }: { items: CheckItem[]; live: boolean }) {
  if (items.length === 0) return null;
  const said = items.filter((item) => item.state !== "unsaid");
  const unsaid = items.filter((item) => item.state === "unsaid");
  const groups = (["알레르기", "증상", "복용약"] as const)
    .map((label) => [label, unsaid.filter((item) => KIND_LABEL[item.kind] === label)] as const)
    .filter(([, group]) => group.length > 0);
  return (
    <section className="previsit-check" aria-label="진료 전 기록 확인">
      <div className="previsit-check__head">
        <h2>{live ? "진료 전에 기록한 것" : "진료 전 기록과 비교"}</h2>
        <span>{items.length}개 중 {said.length}개 이야기함</span>
      </div>
      <div className="previsit-check__bar" aria-hidden="true"><span style={{ width: `${(said.length / items.length) * 100}%` }} /></div>
      {!live && unsaid.some((item) => item.important) && <p className="severe-notice">꼭 말해야 할 것을 이야기하지 않았습니다. 의사에게 다시 물어보세요.</p>}
      {groups.map(([label, group]) => (
        <div key={label} className="previsit-check__group">
          <h3>아직 이야기하지 않은 {label} <span>{group.length}</span></h3>
          <TopRows items={group} more={label} />
        </div>
      ))}
      {said.length > 0 && (
        <details className="previsit-check__more">
          <summary>이야기한 것 {said.length}개 보기</summary>
          <ul>{said.map((item) => <CheckRow key={item.kind + item.name} item={item} />)}</ul>
        </details>
      )}
    </section>
  );
}

/** Shown when the 진료 대화 screen opens: the few things not to leave out, most important first (2026-12-05). */
function RemindSheet({ items, onClose }: { items: CheckItem[]; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (!dialog.current?.open) dialog.current?.showModal(); }, []);
  const top = [...items].sort(byRank).slice(0, TOP);
  return (
    <dialog ref={dialog} className="remind-sheet" aria-labelledby="remind-title" onClose={onClose}>
      <h2 id="remind-title">진료 때 꼭 말하세요</h2>
      <p className="muted">기록한 것 중 의사가 먼저 알아야 할 것부터 골랐어요.</p>
      <ul>
        {top.map((item) => (
          <li key={item.kind + item.name} className={`remind-item remind-item--${item.kind === "알레르기" || item.kind === "위험 신호" ? "alert" : "plain"}`}>
            <span className="remind-item__kind">{item.kind}</span>
            <strong>{item.name}</strong>
            {item.note && <span className="muted">{item.note}</span>}
          </li>
        ))}
      </ul>
      {items.length > TOP && <p className="muted">나머지 {items.length - TOP}개는 녹음 중 화면에서 볼 수 있어요.</p>}
      <form method="dialog"><button className="cta" type="submit">확인했어요</button></form>
    </dialog>
  );
}

/** Everything the result shows, from who said what; run again when the user swaps the two speakers. */
function talkFrom(lines: Line[], summary: VisitSummary | null, id: string, createdAt: string, askedEdits?: AskedEdit[]): Talk {
  const textOf = (speaker: Speaker) => lines.filter((line) => line.speaker === speaker).map((line) => line.text).join(" ");
  const notes = sortDoctorNotes([textOf("doctor")]);
  const asked = withEdits(askedSymptoms(lines), askedEdits);
  const check = checkAgainstPrevisit(summary, textOf("patient"), textOf("doctor"), notes["약과 먹는 법"].length > 0, asked);
  const followUp = {
    visitedAt: createdAt,
    rules: returnRulesOf(notes["다시 올 때"]),
    medicineDays: medicineDaysOf(notes["약과 먹는 법"]),
    symptoms: extractIntake(textOf("patient")).symptoms.filter((symptom) => symptom.status === "present").map((symptom) => symptom.name),
  };
  return { id, createdAt, lines, check, followUp, ...(askedEdits?.length ? { askedEdits } : {}) };
}

const SWAPPED = { patient: "doctor", doctor: "patient" } as const;

const ASKED_LABEL = { present: "있다고 답함", absent: "없다고 답함", uncertain: "확실하지 않음", unresolved: "답을 읽지 못함" } as const;
const ASKED_ORDER = ["present", "uncertain", "unresolved", "absent"] as const;

const EDIT_CHOICES = [["present", "있었음"], ["absent", "없었음"], ["uncertain", "모르겠음"]] as const;
type Asked = AskedSymptom & { edited?: true };

function AskedRow({ item, onEdit }: { item: Asked; onEdit?: (edit: AskedEdit) => void }) {
  return (
    <li className={`asked-row asked-row--${item.status}`}>
      <details>
        <summary>
          <strong>{item.name}</strong> <span className="asked-row__status">{item.edited ? "내가 고침 · " : ""}{ASKED_LABEL[item.status]}</span>
          {item.confirm && !item.edited && <span className="asked-row__confirm"> · “{item.answer?.replace(/[.!?]/g, "").trim()}”로만 답해 확인 필요</span>}
        </summary>
        <p><span className="muted">의사</span> {item.question}</p>
        <p><span className="muted">나</span> {item.answer ?? "바로 이어진 답이 없어요."}</p>
        {onEdit && (
          <div className="asked-row__edit" role="group" aria-label={`${item.name} 진료 때 답 고치기`}>
            <span className="muted">진료 때 내 답은</span>
            {EDIT_CHOICES.map(([status, label]) => (
              <button key={status} type="button" className="chip-button" aria-pressed={item.status === status}
                onClick={() => onEdit({ name: item.name, question: item.question, status })}>{label}</button>
            ))}
          </div>
        )}
      </details>
    </li>
  );
}

/** What the doctor asked about and how it was answered (spec step 1-2): a reading for reference, the words behind each. */
function AskedList({ talk, onEdit }: { talk: Talk; onEdit?: (edit: AskedEdit) => void }) {
  // To check first: a reading from a bare 네·아니요 goes up with the unread ones (2026-12-10).
  const rank = (item: Asked) => (item.confirm && !item.edited ? ASKED_ORDER.indexOf("unresolved") : ASKED_ORDER.indexOf(item.status));
  const items = withEdits(askedSymptoms(talk.lines), talk.askedEdits).sort((a, b) => rank(a) - rank(b));
  if (items.length === 0) return null;
  const rest = items.slice(TOP);
  return (
    <section className="asked-list" aria-label="의사가 물은 증상">
      <h2>의사가 물은 증상</h2>
      <p className="muted">대화에서 읽은 것이라 틀릴 수 있어요. 눌러서 실제 질문과 답을 확인하고, 틀렸으면 고치세요.</p>
      <ul>{items.slice(0, TOP).map((item) => <AskedRow key={item.name} item={item} onEdit={onEdit} />)}</ul>
      {rest.length > 0 && (
        <details className="previsit-check__more">
          <summary>물은 증상 {rest.length}개 더 보기</summary>
          <ul>{rest.map((item) => <AskedRow key={item.name} item={item} onEdit={onEdit} />)}</ul>
        </details>
      )}
    </section>
  );
}

function TalkResult({ talk, onSwap, onEdit }: { talk: Talk; onSwap?: () => void; onEdit?: (edit: AskedEdit) => void }) {
  const notes = sortDoctorNotes(talk.lines.filter((line) => line.speaker === "doctor").map((line) => line.text));
  const patientText = talk.lines.filter((line) => line.speaker === "patient").map((line) => line.text).join(" ");
  const read = patientText ? extractIntake(patientText) : null;
  const symptoms = read?.symptoms ?? [];
  const notHad = read?.not_had ?? [];
  return (
    <div className="talk-result">
      {talk.check && <PrevisitCheck items={talk.check} live={false} />}
      <h2>의사가 한 말</h2>
      {Object.entries(notes).filter(([, sentences]) => sentences.length > 0).map(([kind, sentences]) => (
        <section key={kind} className="talk-notes">
          <h3>{kind}</h3>
          <ul>{sentences.map((sentence, index) => <li key={index}>{sentence}</li>)}</ul>
        </section>
      ))}
      {Object.values(notes).every((sentences) => sentences.length === 0) && <p className="muted">의사가 한 말을 찾지 못했습니다.</p>}
      <h2>내가 말한 증상</h2>
      {symptoms.length + notHad.length > 0 ? (
        <ul className="chips">
          {symptoms.map((symptom, index) => (
            <li key={index}><strong>{symptom.name}</strong> {symptom.status === "present" ? "" : symptom.status === "absent" ? (symptom.was_present ? "있었다가 지금은 없음" : "없음") : "확실하지 않음"}</li>
          ))}
          {notHad.map((item, index) => (
            <li key={`not-${index}`}><strong>{item.name}</strong> {item.kind === "hypothetical" ? "걱정만 함" : "조건으로만 말함"}</li>
          ))}
        </ul>
      ) : <p className="muted">정리된 증상이 없습니다.</p>}
      <AskedList talk={talk} onEdit={onEdit} />
      <details className="talk-transcript">
        <summary>대화 전체 보기</summary>
        <ol>
          {talk.lines.map((line, index) => (
            <li key={index} className={`talk-line talk-line--${line.speaker}`}><strong>{WHO[line.speaker]}</strong> {line.text}</li>
          ))}
        </ol>
      </details>
      {onSwap && <div className="talk-swap">
        <span>누가 말했는지는 목소리로 나눈 것이라 틀릴 수 있어요.</span>
        <button className="text-button" type="button" onClick={onSwap}>의사·환자 바꾸기</button>
      </div>}
    </div>
  );
}

export function VisitTalk({ summary }: { summary: VisitSummary | null }) {
  const [phase, setPhase] = useState<Phase>("intro");
  const [reminded, setReminded] = useState(false);
  const [hasHomeVoice] = useState(() => homeVoice() !== null);
  const [sampleLeft, setSampleLeft] = useState(SAMPLE_SECONDS);
  const [message, setMessage] = useState("");
  const [live, setLive] = useState<Utterance[]>([]);
  // While the accurate pass runs, the result made from the live captions (2026-12-06): read at once, not saved.
  const [draft, setDraft] = useState<Talk | null>(null);
  const [talks, setTalks] = useState<Talk[]>(loadTalks);
  const [shown, setShown] = useState<Talk | null>(null);
  const model = useRef<VoiceModel | null>(null);
  const patientSample = useRef<Float32Array | null>(null);
  const utterances = useRef<Utterance[]>([]);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const waiting = useRef(0);
  const capture = useRef<{ stop: () => void } | null>(null);
  const tracker = useRef<ReturnType<typeof wholeTalkTracker> | null>(null);
  // Live captions from Android's on-device recognizer, as on the symptom screen (2026-12-04: the small whisper model
  // the screen used before was far off what was said). Each finished segment keeps who was speaking when it came.
  const device = useRef<{ remove: () => Promise<void> } | null>(null);
  const [captions, setCaptions] = useState<Array<{ speaker: LiveSpeaker; text: string }>>([]);
  // PC: the sentence still being said (no built-in recognizer there).
  const [partial, setPartial] = useState<{ speaker: LiveSpeaker; text: string } | null>(null);
  const [ahead, setAhead] = useState<AheadView | null>(null);
  const redraw = useRef<number | null>(null);
  // Everything heard, sample then talk, kept in memory until the final pass (and on the phone only with KEEP_AUDIO).
  const rawAudio = useRef<Float32Array[][]>([]);

  useEffect(() => () => capture.current?.stop(), []);

  async function startCapture(onChunk: (chunk: Float32Array) => void) {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const context = new AudioContext({ sampleRate: 16_000 });
    await context.resume();
    const source = context.createMediaStreamSource(stream);
    // The audio thread hands over 4096-sample blocks that queue up while the page is busy. 2026-12-04 phone test: a
    // ScriptProcessor here lost 1-2 s of sound whenever the voice model ran after a long utterance
    // ("페니실린 알레르기가 있어요" never reached the app).
    await context.audioWorklet.addModule(TAP_URL);
    const processor = new AudioWorkletNode(context, "medmap-tap");
    const silent = context.createGain();
    silent.gain.value = 0;
    const kept: Float32Array[] = [];
    rawAudio.current.push(kept);
    processor.port.onmessage = (event: MessageEvent<Float32Array>) => {
      kept.push(event.data);
      onChunk(event.data);
    };
    source.connect(processor);
    processor.connect(silent);
    silent.connect(context.destination);
    capture.current = {
      stop: () => {
        processor.port.onmessage = null;
        processor.disconnect();
        source.disconnect();
        stream.getTracks().forEach((track) => track.stop());
        void context.close();
        capture.current = null;
      },
    };
  }

  async function recordSample() {
    setShown(null);
    rawAudio.current = [];
    setMessage("목소리 판별 모델을 불러오는 중입니다.");
    model.current ??= await loadVoiceModel();
    if (!model.current) {
      setMessage("이 버전에는 목소리 판별 모델이 없어 진료 대화를 나눌 수 없습니다.");
      return;
    }
    // The voice from earlier 증상 기록 recordings: only the patient spoke there, so no 6 s sample is needed here.
    const saved = homeVoice();
    if (saved) {
      patientSample.current = saved;
      setMessage("");
      await startTalk();
      return;
    }
    const chunks: Float32Array[] = [];
    let heard = 0;
    setSampleLeft(SAMPLE_SECONDS);
    try {
      await startCapture((chunk) => {
        chunks.push(chunk);
        heard += chunk.length;
        setSampleLeft(Math.max(0, Math.ceil(SAMPLE_SECONDS - heard / 16_000)));
        if (heard >= SAMPLE_SECONDS * 16_000) void finishSample(chunks);
      });
    } catch {
      setMessage("마이크를 쓸 수 없습니다. 마이크 권한을 확인해 주세요.");
      return;
    }
    setPhase("sample");
    setMessage("");
  }

  async function finishSample(chunks: Float32Array[]) {
    if (!capture.current) return;
    capture.current.stop();
    // Speech is judged on the whole 6 s: trimmed, a sample spoken without a pause had no quiet left to compare with
    // and was taken for silence (2026-12-05, role-play v3).
    const heard = joinChunks(chunks);
    const speech = trimSilence(heard);
    const voice = hasSpeech(heard) && speech.length >= 2 * 16_000 ? await model.current!(speech) : null;
    if (!voice) {
      setPhase("intro");
      setMessage("목소리가 잘 들리지 않았습니다. 조용한 곳에서 다시 말해 주세요.");
      return;
    }
    patientSample.current = voice;
    await startTalk();
  }

  async function startTalk() {
    const splitter = new UtteranceSplitter();
    utterances.current = [];
    setLive([]);
    setCaptions([]);
    const makeVad = await loadVad();
    setAhead(null);
    // An earlier talk's write still under way must not draw over this one.
    const created: ReturnType<typeof wholeTalkTracker> | null = makeVad
      ? wholeTalkTracker(makeVad(), model.current!, patientSample.current!,
        usesPhoneStt ? undefined : (view) => { if (tracker.current === created) setAhead(view); })
      : null;
    tracker.current = created;
    device.current = null;
    if (usesPhoneStt && await deviceSttReady()) {
      try {
        await within(DeviceStt.start());
        const tags: LiveSpeaker[] = [];
        // Each word with where in the talk it first showed in the recognizer's guess (WORD_LAG before, as the guess
        // comes a little after the word is said); its speaker is asked again on every redraw (captionLines).
        const sentences: Array<Array<{ text: string; at: number }>> = [];
        let guess: Array<{ text: string; at: number }> = [];
        (window as unknown as { __liveWords?: unknown }).__liveWords = sentences; // read by the phone test (visit_talk.py)
        const draw = () => {
          const talk = tracker.current;
          if (talk) setCaptions(captionLines([...sentences, guess], (at) => talk.speakerAt(at)));
        };
        device.current = await DeviceStt.addListener("caption", ({ segments = [], current = "" }) => {
          const talk = tracker.current;
          if (!talk) {
            const who = utterances.current.at(-1)?.live ?? "unsure";
            while (tags.length < segments.length) tags.push(who);
            setCaptions([...segments.map((text, i) => ({ speaker: tags[i], text })), ...(current ? [{ speaker: who, text: current }] : [])]);
            return;
          }
          const now = Math.max(0, talk.heardLength() - WORD_LAG);
          let before = guess;
          while (sentences.length < segments.length) { // a finished sentence keeps the times its words showed up at
            const words = segments[sentences.length].split(/\s+/).filter(Boolean);
            sentences.push(words.map((text, i) => ({ text, at: before[i]?.at ?? before.at(-1)?.at ?? now })));
            before = [];
          }
          guess = current.split(/\s+/).filter(Boolean).map((text, i) => ({ text, at: before[i]?.at ?? now }));
          draw();
        });
        redraw.current = window.setInterval(draw, 1000); // voices worked out since move words to the right speaker
      } catch {
        void DeviceStt.stop().catch(() => undefined); // a start that answers late must not keep listening
        device.current = null; // the small whisper model captions instead
      }
    }
    if (!usesPhoneStt) {
      // PC (2026-12-09): no built-in recognizer, so the sentence still being said is written again every 0.5 s on the
      // GPU (about 0.12 s each, local-cache/visit-scenarios) and shown under the finished ones. Its speaker is the
      // voice heard there so far, "확인 중" until there is one.
      let asking = false;
      redraw.current = window.setInterval(() => {
        const samples = splitter.current();
        if (!samples) return setPartial(null);
        if (asking) return;
        asking = true;
        const count = utterances.current.length;
        void toText(samples, true, false)
          .then((text) => {
            const talk = tracker.current;
            const speaker = talk ? talk.speakerAt(Math.max(0, talk.heardLength() - 8_000)) : "unsure";
            // Near-silence comes back as "2.3.2." and the like: a caption with no Korean is not shown.
            if (utterances.current.length === count && capture.current && /[가-힣]/.test(text)) setPartial({ speaker, text });
          })
          .catch(() => undefined)
          .finally(() => { asking = false; });
      }, 500);
    }
    try {
      await startCapture((chunk) => {
        tracker.current?.push(chunk);
        if (device.current) void DeviceStt.push({ pcm16: pcm16Base64([chunk]) });
        splitter.push(chunk).forEach(handle);
      });
    } catch {
      stopDevice();
      setPhase("intro");
      setMessage("마이크를 쓸 수 없습니다.");
      return;
    }
    capture.current = { stop: ((stop) => () => { stop(); splitter.flush().forEach(handle); })(capture.current!.stop) };
    setPhase("recording");
  }

  function stopDevice() {
    if (redraw.current !== null) window.clearInterval(redraw.current);
    redraw.current = null;
    if (!device.current) return;
    void device.current.remove();
    device.current = null;
    void DeviceStt.stop().catch(() => undefined);
  }

  // Each utterance: whose voice, then a quick caption. Captions are skipped while the phone is behind; the final
  // pass writes every utterance anyway.
  function handle({ start, samples }: { start: number; samples: Float32Array }) {
    const item: Utterance = { start, samples, voice: null, live: "unsure", caption: "" };
    utterances.current.push(item);
    setPartial(null);
    waiting.current += 1;
    queue.current = queue.current.then(async () => {
      if (tracker.current) {
        item.live = tracker.current.latest(); // the tracker already works out the voices
      } else {
        item.voice = await model.current!(samples).catch(() => null);
        item.live = liveSpeaker(item.voice, samples, patientSample.current!);
      }
      setLive([...utterances.current]);
      // PC: a quick caption, replaced within seconds by the accurate lines written ahead (2026-12-09: written
      // accurately here too, the server wrote everything twice and each request waited 5-9 s during the talk).
      if (!device.current && waiting.current <= 2) item.caption = await toText(samples, usesPhoneStt || tracker.current !== null).catch(() => "");
      waiting.current -= 1;
      setLive([...utterances.current]);
    });
  }

  async function finishTalk() {
    capture.current?.stop();
    stopDevice();
    setPhase("finishing");
    const rough = shownLive.filter((line) => line.text);
    if (rough.length > 0) {
      setDraft(talkFrom(joinLines(rough.map((line) => (line.speaker === "patient" ? "patient" : "doctor")),
        rough.map((line) => fixSoundAlike(spokenNumbersToDigits(line.text)))), summary, "draft", new Date().toISOString()));
    }
    await queue.current;
    const all = utterances.current;
    if (all.length === 0) {
      setDraft(null);
      setPhase("intro");
      setMessage("녹음된 대화가 없습니다.");
      return;
    }
    const heard = rawAudio.current.slice(-2).map(joinChunks);
    if (KEEP_AUDIO) await keepTestAudio(heard).catch(() => undefined);
    rawAudio.current = [];
    setMessage("누가 말했는지 나누는 중");
    const whole = (await tracker.current?.finish()) ?? null;
    tracker.current = null;
    const speakers = whole?.speakers ?? finalSpeakers(all, patientSample.current!);
    const runs = speakerRuns(speakers, whole?.samples ?? all.map((item) => item.samples));
    const texts: string[] = [];
    // The doctor's runs go to the Zipformer when it is on the phone: about as accurate as turbo for the doctor on
    // the 7 role-play recordings (PC), and a fraction of the time. The patient's stay on turbo (2026-12-05 trial).
    const zipformer = whole && usesPhoneStt && (await Zipformer.status().catch(() => ({ modelReady: false }))).modelReady;
    const textOfRun = (run: (typeof runs)[number]) => {
      const turbo = () => toText(run.samples, false, !whole);
      const ahead = run.speaker === "patient" || !usesPhoneStt ? whole?.written(run.items) : undefined;
      return ahead
        ? ahead.catch(turbo)
        : zipformer && run.speaker === "doctor"
        ? Zipformer.transcribe({ pcm16: pcm16Base64([run.samples]) }).then((result) => result.transcript, turbo)
        : turbo();
    };
    // PC: all sent at once, the server takes them one after another without waiting for the browser in between.
    const sent = usesPhoneStt ? null : runs.map(textOfRun);
    for (const [index, run] of runs.entries()) {
      setMessage(`대화를 정확하게 다시 글로 바꾸는 중 (${index + 1}/${runs.length})`);
      const captions = whole ? "" : run.items.map((item) => all[item].caption).join(" ");
      // "삼십 구도" → "39도", as on the symptom screen, so the record and the return rules read the number.
      texts.push(fixSoundAlike(spokenNumbersToDigits(await (sent?.[index] ?? textOfRun(run)).catch(() => captions))));
    }
    const said = (speaker: Speaker) => runs.flatMap((run, i) => (run.speaker === speaker ? [texts[i]] : [])).join(" ");
    const swap = rolesLookSwapped(said("doctor"), said("patient"));
    const lines = doctorQuestionsOut(joinLines(runs.map((run) => (swap ? SWAPPED[run.speaker] : run.speaker)), texts));
    const talk = talkFrom(lines, summary, crypto.randomUUID(), new Date().toISOString());
    const next = [talk, ...talks];
    setTalks(next);
    setMessage(saveTalks(next) ? "" : "이 휴대폰에 저장하지 못했습니다. 화면을 닫기 전에 내용을 확인해 주세요.");
    utterances.current = [];
    setDraft(null);
    setShown(talk);
    setPhase("result");
  }

  function swapSpeakers(talk: Talk) {
    const swapped = talkFrom(talk.lines.map((line) => ({ ...line, speaker: SWAPPED[line.speaker] })), summary, talk.id, talk.createdAt, talk.askedEdits);
    const next = talks.map((item) => (item.id === talk.id ? swapped : item));
    setTalks(next);
    saveTalks(next);
    setShown(swapped);
  }

  /** The patient's correction of one 의사가 물은 증상 reading; the 진료 전 check keeps its state at the visit except
   * for that symptom (the summary may have moved on since). */
  function editAsked(talk: Talk, edit: AskedEdit) {
    const askedEdits = [...(talk.askedEdits ?? []).filter((one) => one.name !== edit.name || one.question !== edit.question), edit];
    const check = talk.check?.map((item) => (item.kind === "증상" || item.kind === "위험 신호") && item.name === edit.name
      ? { ...item, state: edit.status === "absent" ? "denied" as const : "talked" as const } : item);
    const edited = { ...talk, askedEdits, check };
    const next = talks.map((item) => (item.id === talk.id ? edited : item));
    setTalks(next);
    setMessage(saveTalks(next) ? "" : "이 휴대폰에 저장하지 못했습니다.");
    setShown(edited);
  }

  function removeTalk(id: string) {
    const next = talks.filter((talk) => talk.id !== id);
    setTalks(next);
    saveTalks(next);
    if (shown?.id === id) setShown(null);
  }

  // PC (2026-12-09): the voice in the middle of the utterance, asked again on every redraw (the last piece's voice was
  // one utterance behind, so every line took the speaker of the one before).
  const speakerOfLine = (item: Utterance): LiveSpeaker => {
    const talk = tracker.current;
    if (usesPhoneStt || !talk) return item.live;
    const at = Math.round(item.start * 16_000 + item.samples.length / 2);
    return talk.speakerAt(at);
  };
  const shownLive = device.current || captions.length > 0
    ? captions
    : doctorQuestionsOut([
      ...(ahead?.lines ?? []),
      ...live.filter((item) => !ahead || item.start * 16_000 + item.samples.length / 2 > ahead.end)
        .map((item) => ({ speaker: speakerOfLine(item), text: item.caption })),
      ...(partial?.text ? [partial] : []),
    ]).map((line) => ({ ...line, text: liveFixed(line.text) }));
  // Speech heard but no words came (the phone's recognizer went silent, 2026-12-06): say so instead of rows of "…".
  const noCaptions = phase === "recording" && live.length >= 3 && shownLive.every((line) => !line.text);

  // New captions scroll into view, with the end button under them (2026-12-06 user request), unless the patient has
  // scrolled up to read: then the screen stays put until they come back down.
  const stopButton = useRef<HTMLButtonElement>(null);
  const following = useRef(true);
  useEffect(() => {
    const check = () => {
      const box = stopButton.current?.getBoundingClientRect();
      if (box) following.current = box.bottom <= window.innerHeight + 160;
    };
    document.addEventListener("scroll", check, true);
    return () => document.removeEventListener("scroll", check, true);
  }, []);
  const lastCaption = shownLive.at(-1)?.text;
  useEffect(() => {
    if (phase === "recording" && following.current) stopButton.current?.scrollIntoView({ block: "end" });
  }, [phase, shownLive.length, lastCaption]);

  return (
    <section className="visit-talk" aria-label="진료 대화">
      {(phase === "intro" || phase === "result") && (
        <>
          {phase === "intro" && !reminded && summary && (() => {
            const items = checkAgainstPrevisit(summary, "", "", false);
            return items.length > 0 && <RemindSheet items={items} onClose={() => setReminded(true)} />;
          })()}
          {phase === "intro" && <div className="talk-intro">
            <h2>진료 중 대화를 정리해 드려요</h2>
            <ol className="how-to">
              <li><strong>녹음해도 되는지 먼저 묻기</strong><span>의료진에게 대화를 녹음해도 되는지 물어봐 주세요.</span></li>
              {hasHomeVoice
                ? <li><strong>내 목소리는 이미 알아요</strong><span>증상 기록 때 녹음한 목소리로 의사 목소리와 구분합니다. 바로 녹음이 시작돼요.</span></li>
                : <li><strong>내 목소리 6초 들려주기</strong><span>녹음을 시작하면 {SAMPLE_SECONDS}초 동안 나 혼자 말해 주세요("오늘 ○○ 때문에 왔어요"처럼). 의사 목소리와 구분하는 데 씁니다.</span></li>}
              <li><strong>진료가 끝나면 정리하기</strong><span>의사가 한 말은 약·검사·다시 올 때로, 내가 한 말은 증상으로 나눠 정리합니다.</span></li>
            </ol>
          </div>}
          <button className="cta" type="button" onClick={() => void recordSample()}>{MIC_ICON}진료 대화 녹음 시작</button>
        </>
      )}
      {message && <p className="muted" role="status">{message}</p>}
      {phase === "sample" && (
        <div className="talk-sample" role="status">
          <span className="rec-dot" aria-hidden="true" />
          <strong>내 목소리를 들려주세요 · {sampleLeft}초</strong>
          <span>의사 목소리와 내 목소리를 구분하려고, {SAMPLE_SECONDS}초 동안 내 목소리만 들어요.</span>
          <span>이 동안은 나 혼자 말해 주세요. 예: "오늘 ○○ 때문에 왔어요"</span>
        </div>
      )}
      {(phase === "recording" || phase === "finishing") && (
        <>
          <div className={`talk-status${phase === "finishing" ? " talk-status--finishing" : ""}`} role="status">
            <span className={phase === "recording" ? "rec-dot" : "work-spinner"} aria-hidden="true" />
            {phase === "recording" ? "녹음 중" : "정확하게 다시 정리하는 중…"}
            <span className="talk-status__hint">{draft
              ? "지금 보이는 결과는 녹음 중 받아 적은 글이에요. 정리가 끝나면 이 표시가 사라지고 결과가 바뀝니다."
              : noCaptions
                ? "지금은 자막을 받아 오지 못하고 있어요. 녹음은 계속되고, 끝나면 정확하게 정리합니다."
                : "화면 글은 미리 보기예요. 끝나면 다시 정확하게 정리합니다."}</span>
          </div>
          {draft && <TalkResult talk={draft} />}
          {/* Live: rough captions, so only "came up" is shown; a denial waits for the accurate pass. Unsure lines count as the doctor's. */}
          {!draft && <PrevisitCheck live items={checkAgainstPrevisit(summary,
            shownLive.filter((item) => item.speaker === "patient").map((item) => item.text).join(" "),
            shownLive.filter((item) => item.speaker !== "patient").map((item) => item.text).join(" "), false)
            .map((item) => (item.state === "denied" ? { ...item, state: "talked" as const } : item))} />}
          {!draft && <ol className="talk-live" aria-live="polite">
            {shownLive.map((item, index) => (
              <li key={index} className={`talk-line talk-line--${item.speaker}`}>
                <strong>{WHO[item.speaker]}</strong> {item.text || "…"}
              </li>
            ))}
          </ol>}
          {phase === "recording" && <button ref={stopButton} className="cta cta--stop" type="button" onClick={() => void finishTalk()}><span className="stop-square" aria-hidden="true" />진료 끝 · 정리하기</button>}
        </>
      )}
      {shown && <TalkResult talk={shown} onSwap={() => swapSpeakers(shown)} onEdit={(edit) => editAsked(shown, edit)} />}
      {talks.length > 0 && phase !== "recording" && phase !== "finishing" && (
        <details className="talk-saved">
          <summary>지난 진료 대화 {talks.length}개</summary>
          <ul>
            {talks.map((talk) => (
              <li key={talk.id}>
                <button className="button--secondary" type="button" onClick={() => { setShown(talk); setPhase("result"); }}>
                  {new Intl.DateTimeFormat("ko-KR", { month: "long", day: "numeric", weekday: "short", hour: "numeric", minute: "2-digit" }).format(new Date(talk.createdAt))}
                </button>
                <button className="button--delete" type="button" onClick={() => removeTalk(talk.id)}>삭제</button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
