// "진료 대화" screen (2026-12-03 user decision): record the visit, show roughly who said what while it goes on, and
// after it ends keep an accurate record split into the doctor's words (sorted by topic) and the patient's.
// Audio never leaves the phone and is not kept; only the text is saved, on this phone.
import { useEffect, useRef, useState } from "react";
import { extractIntake } from "../intake/extractor";
import { DeviceStt, deviceSttReady, Whisper, Zipformer, pcm16Base64, usesPhoneStt } from "../phoneStt";
import { encodeMonoWav, hasSpeech, joinChunks, tidyCaption, trimSilence } from "../speechAudio";
import { cosine, finalSpeakers, liveSpeaker, rolesLookSwapped, sortDoctorNotes, speakerPieces, speakerRuns, UtteranceSplitter, voiceCenters, voiceWindows, type LiveSpeaker, type Speaker } from "./conversation";
import { checkAgainstPrevisit, type CheckItem } from "./previsitCheck";
import { loadTalks, saveTalks, type Line, type Talk } from "./talkStore";
import { medicineDaysOf, returnRulesOf } from "./returnRules";
import { loadVad, type VadStream } from "./vad";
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
const runKey = (ranges: Array<[number, number]>) => ranges.map(([start, end]) => `${start}:${end}`).join(",");

function wholeTalkTracker(vad: VadStream, voiceOf: VoiceModel, patientSample: Float32Array) {
  let audio = new Float32Array(60 * 16_000);
  let length = 0;
  let asked = 0; // finished pieces whose voices are on their way
  const voices = new Map<string, Promise<Float32Array | null>>();
  const voiceAt = (start: number, end: number) => {
    const key = `${start}:${end}`;
    let voice = voices.get(key);
    if (!voice) {
      voice = voiceOf(audio.slice(start, end)).catch(() => null);
      voices.set(key, voice);
    }
    return voice;
  };
  const ask = (segments: Array<[number, number]>, upTo: number) => {
    for (; asked < upTo; asked += 1) {
      const [start, end] = segments[asked];
      void voiceAt(start, end).then((voice) => { latest = liveSpeaker(voice, audio.subarray(start, end), patientSample); });
      for (const [from, to] of voiceWindows(start, end)) void voiceAt(from, to);
    }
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
  let checkedAt = 20 * 16_000;
  let writing = false;
  async function writeAhead(segments: Array<[number, number]>) {
    writing = true;
    try {
      const built = await build(segments);
      if (!built) return;
      const runs = speakerRuns(built.speakers, built.ranges.map(([start, end]) => audio.subarray(start, end)));
      for (const run of runs.slice(0, -1)) { // the last run may go on
        const key = runKey(run.items.map((item) => built.ranges[item]));
        if (run.speaker !== "patient" || written.has(key)) continue;
        const text = Whisper.transcribe({ pcm16: pcm16Base64([run.samples]), threads: AHEAD_THREADS, background: true }).then((result) => tidyCaption(result.transcript));
        written.set(key, text);
        await text.catch(() => written.delete(key));
      }
    } finally {
      writing = false;
    }
  }

  return {
    /** Who spoke in the last finished piece, for the live captions. */
    latest: () => latest,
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
        if (usesPhoneStt && !writing && total >= checkedAt) {
          checkedAt = total + 5 * 16_000;
          void writeAhead(segments.slice(0, -1));
        }
      });
    },
    /** Everything heard, for the test copy. */
    heard: () => audio.slice(0, length),
    async finish() {
      await pushing;
      const segments = vad.segments(length);
      ask(segments, segments.length);
      const built = segments.length > 0 ? await build(segments) : null;
      if (!built) return null;
      return {
        speakers: built.speakers,
        samples: built.ranges.map(([start, end]) => audio.slice(start, end)),
        /** The text written while recording for a run made of these pieces, if any. */
        written: (items: number[]) => written.get(runKey(items.map((item) => built.ranges[item]))),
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
  const response = await fetch("/v1/stt/transcribe", { method: "POST", body: form });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail ?? "음성 변환 실패");
  return String(data.transcript ?? "").trim();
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

const STATE_MARK = { talked: "✓ 이야기함", unsaid: "이야기하지 않음", denied: "진료 중에 없다고 함" } as const;

/** Before-the-visit items: unsaid important ones first, then other unsaid, then "없다고 함", then the covered. */
function PrevisitCheck({ items, live }: { items: CheckItem[]; live: boolean }) {
  if (items.length === 0) return null;
  const order = (item: CheckItem) => (item.state === "unsaid" ? (item.important ? 0 : 1) : item.state === "denied" ? 2 : 3);
  const sorted = [...items].sort((a, b) => order(a) - order(b));
  const unsaid = items.filter((item) => item.state === "unsaid");
  return (
    <section className="previsit-check" aria-label="진료 전 기록 확인">
      <h2>{live ? "진료 전에 기록한 것" : "진료 전 기록과 비교"}</h2>
      {!live && (unsaid.length > 0
        ? <p className={unsaid.some((item) => item.important) ? "severe-notice" : "muted"}>진료 전에 기록했지만 진료 중에 이야기하지 않은 것이 {unsaid.length}개 있습니다. 필요하면 의사에게 다시 물어보세요.</p>
        : <p className="muted">진료 전에 기록한 것을 모두 이야기했습니다.</p>)}
      <ul>
        {sorted.map((item) => (
          <li key={item.kind + item.name} className={`check-item check-item--${item.state}${item.important ? " check-item--important" : ""}`}>
            <span className="check-item__state">{STATE_MARK[item.state]}</span>
            <strong>{item.name}</strong> <span className="muted">{item.kind} · {item.note}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Everything the result shows, from who said what; run again when the user swaps the two speakers. */
function talkFrom(lines: Line[], summary: VisitSummary | null, id: string, createdAt: string): Talk {
  const textOf = (speaker: Speaker) => lines.filter((line) => line.speaker === speaker).map((line) => line.text).join(" ");
  const notes = sortDoctorNotes([textOf("doctor")]);
  const check = checkAgainstPrevisit(summary, textOf("patient"), textOf("doctor"), notes["약과 먹는 법"].length > 0);
  const followUp = {
    visitedAt: createdAt,
    rules: returnRulesOf(notes["다시 올 때"]),
    medicineDays: medicineDaysOf(notes["약과 먹는 법"]),
    symptoms: extractIntake(textOf("patient")).symptoms.filter((symptom) => symptom.status === "present").map((symptom) => symptom.name),
  };
  return { id, createdAt, lines, check, followUp };
}

const SWAPPED = { patient: "doctor", doctor: "patient" } as const;

function TalkResult({ talk, onSwap }: { talk: Talk; onSwap: () => void }) {
  const notes = sortDoctorNotes(talk.lines.filter((line) => line.speaker === "doctor").map((line) => line.text));
  const patientText = talk.lines.filter((line) => line.speaker === "patient").map((line) => line.text).join(" ");
  const symptoms = patientText ? extractIntake(patientText).symptoms : [];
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
      {symptoms.length > 0 ? (
        <ul className="chips">
          {symptoms.map((symptom, index) => (
            <li key={index}><strong>{symptom.name}</strong> {symptom.status === "present" ? "" : symptom.status === "absent" ? "없음" : "확실하지 않음"}</li>
          ))}
        </ul>
      ) : <p className="muted">정리된 증상이 없습니다.</p>}
      <details className="talk-transcript">
        <summary>대화 전체 보기</summary>
        <ol>
          {talk.lines.map((line, index) => (
            <li key={index} className={`talk-line talk-line--${line.speaker}`}><strong>{WHO[line.speaker]}</strong> {line.text}</li>
          ))}
        </ol>
      </details>
      <p className="muted">누가 말했는지는 목소리로 자동으로 나눈 것이라 틀릴 수 있습니다.</p>
      <button className="button--secondary" type="button" onClick={onSwap}>의사와 환자가 거꾸로 됐어요 · 바꾸기</button>
    </div>
  );
}

export function VisitTalk({ summary }: { summary: VisitSummary | null }) {
  const [phase, setPhase] = useState<Phase>("intro");
  const [message, setMessage] = useState("");
  const [live, setLive] = useState<Utterance[]>([]);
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
    const chunks: Float32Array[] = [];
    let heard = 0;
    try {
      await startCapture((chunk) => {
        chunks.push(chunk);
        heard += chunk.length;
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
    const speech = trimSilence(joinChunks(chunks));
    const voice = hasSpeech(speech) && speech.length >= 2 * 16_000 ? await model.current!(speech) : null;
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
    tracker.current = makeVad ? wholeTalkTracker(makeVad(), model.current!, patientSample.current!) : null;
    device.current = null;
    if (usesPhoneStt && await deviceSttReady()) {
      try {
        await DeviceStt.start();
        const tags: LiveSpeaker[] = [];
        device.current = await DeviceStt.addListener("caption", ({ segments = [], current = "" }) => {
          const who = tracker.current?.latest() ?? utterances.current.at(-1)?.live ?? "unsure";
          while (tags.length < segments.length) tags.push(who);
          setCaptions([...segments.map((text, i) => ({ speaker: tags[i], text })), ...(current ? [{ speaker: who, text: current }] : [])]);
        });
      } catch {
        device.current = null; // the small whisper model captions instead
      }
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
    waiting.current += 1;
    queue.current = queue.current.then(async () => {
      if (tracker.current) {
        item.live = tracker.current.latest(); // the tracker already works out the voices
      } else {
        item.voice = await model.current!(samples).catch(() => null);
        item.live = liveSpeaker(item.voice, samples, patientSample.current!);
      }
      setLive([...utterances.current]);
      if (!device.current && waiting.current <= 2) item.caption = await toText(samples, true).catch(() => "");
      waiting.current -= 1;
      setLive([...utterances.current]);
    });
  }

  async function finishTalk() {
    capture.current?.stop();
    stopDevice();
    setPhase("finishing");
    await queue.current;
    const all = utterances.current;
    if (all.length === 0) {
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
    for (const [index, run] of runs.entries()) {
      setMessage(`대화를 정확하게 다시 글로 바꾸는 중 (${index + 1}/${runs.length})`);
      const captions = whole ? "" : run.items.map((item) => all[item].caption).join(" ");
      const turbo = () => toText(run.samples, false, !whole);
      const ahead = run.speaker === "patient" ? whole?.written(run.items) : undefined;
      const text = ahead
        ? ahead.catch(turbo)
        : zipformer && run.speaker === "doctor"
        ? Zipformer.transcribe({ pcm16: pcm16Base64([run.samples]) }).then((result) => result.transcript, turbo)
        : turbo();
      // "삼십 구도" → "39도", as on the symptom screen, so the record and the return rules read the number.
      texts.push(spokenNumbersToDigits(await text.catch(() => captions)));
    }
    const said = (speaker: Speaker) => runs.flatMap((run, i) => (run.speaker === speaker ? [texts[i]] : [])).join(" ");
    const swap = rolesLookSwapped(said("doctor"), said("patient"));
    const lines = joinLines(runs.map((run) => (swap ? SWAPPED[run.speaker] : run.speaker)), texts);
    const talk = talkFrom(lines, summary, crypto.randomUUID(), new Date().toISOString());
    const next = [talk, ...talks];
    setTalks(next);
    setMessage(saveTalks(next) ? "" : "이 휴대폰에 저장하지 못했습니다. 화면을 닫기 전에 내용을 확인해 주세요.");
    utterances.current = [];
    setShown(talk);
    setPhase("result");
  }

  function swapSpeakers(talk: Talk) {
    const swapped = talkFrom(talk.lines.map((line) => ({ ...line, speaker: SWAPPED[line.speaker] })), summary, talk.id, talk.createdAt);
    const next = talks.map((item) => (item.id === talk.id ? swapped : item));
    setTalks(next);
    saveTalks(next);
    setShown(swapped);
  }

  function removeTalk(id: string) {
    const next = talks.filter((talk) => talk.id !== id);
    setTalks(next);
    saveTalks(next);
    if (shown?.id === id) setShown(null);
  }

  const shownLive = device.current || captions.length > 0
    ? captions
    : live.map((item) => ({ speaker: item.live, text: item.caption }));

  return (
    <section className="visit-talk" aria-label="진료 대화">
      {(phase === "intro" || phase === "result") && (
        <>
          <p className="lead">진료 중 대화를 녹음해 의사가 한 말과 내가 한 말을 나눠 정리합니다. 녹음 전에 의료진에게 녹음해도 되는지 먼저 물어봐 주세요.</p>
          <button className="cta" type="button" onClick={() => void recordSample()}>진료 대화 녹음 시작</button>
          <p className="muted">시작하면 먼저 환자분 목소리를 6초 듣습니다. "오늘 ○○ 때문에 왔어요"처럼 편하게 말해 주세요.</p>
        </>
      )}
      {message && <p className="muted" role="status">{message}</p>}
      {phase === "sample" && <p className="lead" role="status">환자분이 말해 주세요… (6초)</p>}
      {(phase === "recording" || phase === "finishing") && (
        <>
          {/* Live: rough captions, so only "came up" is shown; a denial waits for the accurate pass. Unsure lines count as the doctor's. */}
          <PrevisitCheck live items={checkAgainstPrevisit(summary,
            shownLive.filter((item) => item.speaker === "patient").map((item) => item.text).join(" "),
            shownLive.filter((item) => item.speaker !== "patient").map((item) => item.text).join(" "), false)
            .map((item) => (item.state === "denied" ? { ...item, state: "talked" as const } : item))} />
          <ol className="talk-live" aria-live="polite">
            {shownLive.map((item, index) => (
              <li key={index} className={`talk-line talk-line--${item.speaker}`}>
                <strong>{WHO[item.speaker]}</strong> {item.text || "…"}
              </li>
            ))}
          </ol>
          <p className="muted">화면의 글과 누가 말했는지는 대충 보여 주는 것입니다. 끝나면 정확하게 다시 정리합니다.</p>
          {phase === "recording" && <button className="cta" type="button" onClick={() => void finishTalk()}>진료 끝 · 정리하기</button>}
        </>
      )}
      {shown && <TalkResult talk={shown} onSwap={() => swapSpeakers(shown)} />}
      {talks.length > 0 && phase !== "recording" && phase !== "finishing" && (
        <details className="talk-saved">
          <summary>지난 진료 대화 {talks.length}개</summary>
          <ul>
            {talks.map((talk) => (
              <li key={talk.id}>
                <button className="button--secondary" type="button" onClick={() => { setShown(talk); setPhase("result"); }}>
                  {new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(talk.createdAt))}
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
