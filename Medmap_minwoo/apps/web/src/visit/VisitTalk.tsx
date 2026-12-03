// "진료 대화" screen (2026-12-03 user decision): record the visit, show roughly who said what while it goes on, and
// after it ends keep an accurate record split into the doctor's words (sorted by topic) and the patient's.
// Audio never leaves the phone and is not kept; only the text is saved, on this phone.
import { useEffect, useRef, useState } from "react";
import { extractIntake } from "../intake/extractor";
import { Whisper, pcm16Base64, usesPhoneStt } from "../phoneStt";
import { encodeMonoWav, hasSpeech, joinChunks, tidyCaption, trimSilence } from "../speechAudio";
import { finalSpeakers, liveSpeaker, sortDoctorNotes, UtteranceSplitter, type LiveSpeaker, type Speaker } from "./conversation";
import { loadVoiceModel, type VoiceModel } from "./voiceModel";

type Utterance = { start: number; samples: Float32Array; voice: Float32Array | null; live: LiveSpeaker; caption: string };
type Line = { speaker: Speaker; text: string };
type Talk = { id: string; createdAt: string; lines: Line[] };
type Phase = "intro" | "sample" | "recording" | "finishing" | "result";

const STORAGE_KEY = "medmap.visitTalks";
const SAMPLE_SECONDS = 6;
const WHO = { patient: "환자", doctor: "의사", unsure: "확인 중" } as const;

function loadTalks(): Talk[] {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]") as Talk[];
  } catch {
    return [];
  }
}

function saveTalks(talks: Talk[]): boolean {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(talks));
    return true;
  } catch {
    return false;
  }
}

// Phone: whisper.cpp on the phone (base for the live caption, turbo after). Browser: the PC server.
async function toText(samples: Float32Array, quick: boolean): Promise<string> {
  if (usesPhoneStt) {
    const pcm16 = pcm16Base64([trimSilence(samples)]);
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

function TalkResult({ talk }: { talk: Talk }) {
  const notes = sortDoctorNotes(talk.lines.filter((line) => line.speaker === "doctor").map((line) => line.text));
  const patientText = talk.lines.filter((line) => line.speaker === "patient").map((line) => line.text).join(" ");
  const symptoms = patientText ? extractIntake(patientText).symptoms : [];
  return (
    <div className="talk-result">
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
    </div>
  );
}

export function VisitTalk() {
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

  useEffect(() => () => capture.current?.stop(), []);

  async function startCapture(onChunk: (chunk: Float32Array) => void) {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const context = new AudioContext({ sampleRate: 16_000 });
    await context.resume();
    const source = context.createMediaStreamSource(stream);
    const processor = context.createScriptProcessor(4096, 1, 1);
    const silent = context.createGain();
    silent.gain.value = 0;
    processor.onaudioprocess = (event) => onChunk(new Float32Array(event.inputBuffer.getChannelData(0)));
    source.connect(processor);
    processor.connect(silent);
    silent.connect(context.destination);
    capture.current = {
      stop: () => {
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
    try {
      await startCapture((chunk) => splitter.push(chunk).forEach(handle));
    } catch {
      setPhase("intro");
      setMessage("마이크를 쓸 수 없습니다.");
      return;
    }
    capture.current = { stop: ((stop) => () => { stop(); splitter.flush().forEach(handle); })(capture.current!.stop) };
    setPhase("recording");
  }

  // Each utterance: whose voice, then a quick caption. Captions are skipped while the phone is behind; the final
  // pass writes every utterance anyway.
  function handle({ start, samples }: { start: number; samples: Float32Array }) {
    const item: Utterance = { start, samples, voice: null, live: "unsure", caption: "" };
    utterances.current.push(item);
    waiting.current += 1;
    queue.current = queue.current.then(async () => {
      item.voice = await model.current!(samples).catch(() => null);
      item.live = liveSpeaker(item.voice, samples, patientSample.current!);
      setLive([...utterances.current]);
      if (waiting.current <= 2) item.caption = await toText(samples, true).catch(() => "");
      waiting.current -= 1;
      setLive([...utterances.current]);
    });
  }

  async function finishTalk() {
    capture.current?.stop();
    setPhase("finishing");
    await queue.current;
    const all = utterances.current;
    if (all.length === 0) {
      setPhase("intro");
      setMessage("녹음된 대화가 없습니다.");
      return;
    }
    const speakers = finalSpeakers(all, patientSample.current!);
    const texts: string[] = [];
    for (const [index, item] of all.entries()) {
      setMessage(`대화를 정확하게 다시 글로 바꾸는 중 (${index + 1}/${all.length})`);
      texts.push(await toText(item.samples, false).catch(() => item.caption));
    }
    const talk: Talk = { id: crypto.randomUUID(), createdAt: new Date().toISOString(), lines: joinLines(speakers, texts) };
    const next = [talk, ...talks];
    setTalks(next);
    setMessage(saveTalks(next) ? "" : "이 휴대폰에 저장하지 못했습니다. 화면을 닫기 전에 내용을 확인해 주세요.");
    utterances.current = [];
    setShown(talk);
    setPhase("result");
  }

  function removeTalk(id: string) {
    const next = talks.filter((talk) => talk.id !== id);
    setTalks(next);
    saveTalks(next);
    if (shown?.id === id) setShown(null);
  }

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
          <ol className="talk-live" aria-live="polite">
            {live.map((item, index) => (
              <li key={index} className={`talk-line talk-line--${item.live}`}>
                <strong>{WHO[item.live]}</strong> {item.caption || "…"}
              </li>
            ))}
          </ol>
          <p className="muted">화면의 글과 누가 말했는지는 대충 보여 주는 것입니다. 끝나면 정확하게 다시 정리합니다.</p>
          {phase === "recording" && <button className="cta" type="button" onClick={() => void finishTalk()}>진료 끝 · 정리하기</button>}
        </>
      )}
      {shown && <TalkResult talk={shown} />}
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
