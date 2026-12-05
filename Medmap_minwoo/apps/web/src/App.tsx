import { useEffect, useRef, useState } from "react";
import QRCode from "qrcode";
import { decryptSummary, encryptSummary, KEY_DIGITS, keyDigits, newKeyNumber } from "./qrCrypto";
import { readSummary, type SummarySymptom } from "./summaryView";
import {
  deleteIntakeRecord,
  listIntakeRecords,
  saveIntakeRecord,
  saveIntakeRecords,
  type StoredIntakeRecord,
} from "./recordStorage";
import { createBackup, parseBackup } from "./backup";
import {
  asksSite,
  detailedSite,
  TIGHTNESS_CHOICES,
  vagueTightness,
  followUpQuestions,
  formatOnset,
  localDateString,
  addMedicineDetail,
  medicinesWithoutDose,
  nameMedicine,
  parseList,
  SUPPORTED_SYMPTOMS,
  tracksFrequency,
  type FollowUpQuestion,
  unnamedMedicines,
  URGENT_NOTICE,
  severeNotice,
  severeSymptoms,
  unsureUrgentNotice,
  unsureUrgentSymptoms,
  urgentSymptoms,
} from "./symptomOptions";
import { buildSymptomHistories, buildTimeline, type SymptomHistoryPoint } from "./timeline";
import { dayKey, monthGrid } from "./calendar";
import { DeviceStt, deviceSttReady, pcm16Base64, usesPhoneStt, Whisper } from "./phoneStt";
import { extractIntake } from "./intake/extractor";
import { VisitTalk } from "./visit/VisitTalk";
import { followUpAlerts } from "./visit/returnRules";
import { loadTalks } from "./visit/talkStore";
import { sourcePhrase, type OutsideSymptom } from "./intake/outsideSymptoms";
import { loadSpanModel } from "./intake/spanModel";
import { AI_MESSAGES, runAiAssist, type AiState } from "./intake/aiAssist";
import { applyListChanges, describeChanges, factChanges, spokenNumbersToDigits, type FactChange } from "./transcriptCheck";
import type { PluginListenerHandle } from "@capacitor/core";
import { encodeMonoWav, hasSpeech, joinChunks, tidyCaption, trimSilence } from "./speechAudio";
import { buildSymptomEpisodes, severityValue, type SymptomEpisode } from "./symptomEpisodes";
import { buildVisitSummary, episodePeriod, profileText, visitSummaryText, wasUrgent } from "./visitSummary";
import {
  createRecordGroup,
  deleteRecordGroup,
  getCurrentRecordGroupId,
  LEGACY_RECORD_GROUP_ID,
  mergeRecordGroups,
  prepareRecordGroups,
  setCurrentRecordGroupId,
  updateRecordGroupProfile,
  type PatientProfile,
  type RecordGroup,
} from "./recordGroups";

type View = "home" | "record" | "review" | "summary" | "history" | "trends" | "profile" | "doctor" | "visit";
const VIEWS: View[] = ["home", "record", "review", "summary", "history", "trends", "profile", "doctor", "visit"];

// One task per screen; the hash keeps the phone back button working.
function readView(): View {
  const name = window.location.hash.replace(/^#\/?/, "");
  return VIEWS.includes(name as View) ? (name as View) : "home";
}

function go(view: View) {
  window.location.hash = view === "home" ? "" : `/${view}`;
}

const STATUS_LABEL = { present: "있음", absent: "없음", uncertain: "확실하지 않음" } as const;
// Shown in this order, so what the patient has comes first and "열은 없어요" sits last (2026-11-10 user request).
// Keeps each symptom's own index, which the edit buttons use.
const STATUS_ORDER = { present: 0, uncertain: 1, absent: 2 } as const;
const presentFirst = <T extends { status: keyof typeof STATUS_ORDER }>(symptoms: T[]) =>
  symptoms.map((symptom, index) => [symptom, index] as const)
    .sort(([left], [right]) => STATUS_ORDER[left.status] - STATUS_ORDER[right.status]);
// "10월 16일 오전 10:10": short enough for the summary period to fit one line.
const summaryDate = new Intl.DateTimeFormat("ko-KR", { month: "long", day: "numeric", hour: "numeric", minute: "2-digit" });
const VIEW_TITLE: Record<View, string> = {
  home: "MedMap", record: "증상 기록", review: "정리된 내용 확인", summary: "진료 전 요약",
  history: "지난 기록", trends: "지난 기록", profile: "기본 정보", doctor: "의사용 · QR 열기", visit: "진료 대화",
};
const TREND_BADGE = {
  improving: { tone: "better", label: "↓ 호전 중" },
  worsening: { tone: "worse", label: "↑ 악화 중" },
  unchanged: { tone: "same", label: "= 변화 없음" },
} as const;
const TONE_MARK = { new: "+", worse: "↑", better: "↓", same: "=", unknown: "?" } as const;
const TONE_LABEL = { new: "새 증상", worse: "악화", better: "호전", same: "비슷함", unknown: "확실하지 않음" } as const;

const pointDate = new Intl.DateTimeFormat("ko-KR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit" });
const shortDate = new Intl.DateTimeFormat("ko-KR", { month: "long", day: "numeric" });

// Still there at its latest known record (not "없음" since then).
function isOngoing(history: { points: SymptomHistoryPoint[] }): boolean {
  const known = history.points.filter((point) => point.status !== "uncertain");
  return known[known.length - 1]?.status === "present";
}

// One record of a symptom in words: "5회 · 심함", "없음".
function pointValue(point: SymptomHistoryPoint): string {
  if (point.status !== "present") return STATUS_LABEL[point.status];
  return [point.frequency, point.severity].filter(Boolean).join(" · ") || "있음";
}

// Plain words for the arrow-style changes on screen; the stored wording stays the same.
const CHANGE_LABEL: Record<string, string> = { "있음 → 없음": "사라짐", "없음 → 있음": "다시 생김" };

// One labelled group of short items in the visit summary (medicines, allergies, history ...).
function ChipBlock({ title, items, kind }: { title: string; items: string[]; kind: string }) {
  return (
    <section className={`info-block info-block--${kind}${items.length === 0 ? " info-block--empty" : ""}`}>
      <h3>{title}</h3>
      {items.length > 0 ? (
        <ul className="chips">
          {items.map((item) => <li key={item}>{item}</li>)}
        </ul>
      ) : (
        <p className="info-block__empty">확인되지 않음</p>
      )}
    </section>
  );
}

const ACTION_ICONS = {
  copy: <><rect x="9" y="9" width="12" height="12" rx="2" /><path d="M5 15V5a2 2 0 0 1 2-2h10" /></>,
  pdf: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /><path d="M9 14h6M9 17h4" /></>,
  qr: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><path d="M14 14h3v3h-3zM21 14v3M14 21h3M20 21h1" /></>,
  // Lucide shapes (ISC), drawn the same way as the three above.
  mic: <><rect x="9" y="2" width="6" height="12" rx="3" /><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4" /></>,
  keyboard: <><rect x="2" y="5" width="20" height="14" rx="2" /><path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M7 15h10" /></>,
  back: <path d="m15 18-6-6 6-6" />,
  next: <path d="m9 18 6-6-6-6" />,
  summary: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M9 8h6M9 12h6M9 16h4" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 11h18" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  edit: <><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" /></>,
  sparkles: <><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z" /><path d="M19 15v4M17 17h4" /></>,
  check: <path d="M20 6 9 17l-5-5" />,
  folder: <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />,
};

function ActionIcon({ name, size = 26 }: { name: keyof typeof ACTION_ICONS; size?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ACTION_ICONS[name]}
    </svg>
  );
}

type Status = "idle" | "recording" | "transcribing" | "done" | "error";

type SymptomObservation = {
  name: string;
  status: "present" | "absent" | "uncertain";
  body_site: string | null;
  onset: string | null;
  onset_date?: string | null;
  severity: string | null;
  frequency: string | null;
  trend: "improving" | "worsening" | "unchanged" | null;
  source_text: string;
  details?: string[];
};

type IntakeResult = {
  symptoms: SymptomObservation[];
  medications: string[];
  allergies: string[];
  medical_history: string[];
  others_symptoms: OtherPersonSymptom[];
  // Basic information said in this transcript; saved to the record group after review.
  profile: PatientProfile;
  unrecognized_fragments: string[];
  needs_user_confirmation: boolean;
};

type OtherPersonSymptom = {
  person: string;
  symptom: string;
  source_text: string;
};

type ListDrafts = {
  medications: string;
  allergies: string;
  medical_history: string;
};

const EMPTY_LIST_DRAFTS: ListDrafts = { medications: "", allergies: "", medical_history: "" };

const MAX_RECORDING_MS = 60_000;
const LIVE_TRANSCRIPTION_INTERVAL_MS = 1_500;

// The opened QR laid out for a doctor's quick look (2026-11-11): warnings first, current symptoms as cards with
// onset / severity / change as tags, then medicines, allergies and history. Copy still gives the plain text.
function DoctorSummary({ text }: { text: string }) {
  const view = readSummary(text);
  const tone = (value: string) => (/악화/.test(value) ? " tag--worse" : /호전/.test(value) ? " tag--better" : /심함|(?:[7-9]|10)\/10점/.test(value) ? " tag--severe" : "");
  const card = (item: SummarySymptom, faded: boolean) => (
    <li className={`doc-card${item.urgent ? " doc-card--urgent" : ""}${faded ? " doc-card--faded" : ""}`} key={item.name}>
      <div className="doc-card__head">
        <strong>{item.name}</strong>
        {item.site && <span className="doc-card__site">{item.site}</span>}
        {item.urgent && <span className="tag tag--urgent">위험 증상</span>}
      </div>
      {item.facts.length > 0 && (
        <div className="doc-card__tags">
          {item.facts.map(([label, value]) => (
            <span className={`tag${tone(value)}`} key={label + value}>{label && <em>{label.replace("가장 심한 정도", "최고 정도")}</em>}{value}</span>
          ))}
        </div>
      )}
    </li>
  );
  return (
    <div className="doc-summary">
      {view.fields.map(([label, value]) => (
        <p className="doc-summary__field" key={label}><span>{label}</span>{value}</p>
      ))}
      {view.urgent.length > 0 && <p className="doc-alert doc-alert--urgent">🚨 빨리 진료가 필요할 수 있는 증상: <strong>{view.urgent.join(", ")}</strong></p>}
      {view.unsure.length > 0 && <p className="doc-alert">확실하지 않다고 했지만 확인이 필요한 위험 신호: <strong>{view.unsure.join(", ")}</strong></p>}
      {view.severe.length > 0 && <p className="doc-alert">심하다고 한 증상: <strong>{view.severe.join(", ")}</strong></p>}
      <h3 className="doc-summary__title">지금 있는 증상 <span className="count">{view.active.length}</span></h3>
      {view.active.length === 0 ? <p className="muted">확인된 증상 없음</p> : <ul className="doc-cards">{view.active.map((item) => card(item, false))}</ul>}
      {view.resolved.length > 0 && (
        <>
          <h3 className="doc-summary__title">사라진 증상</h3>
          <ul className="doc-cards">{view.resolved.map((item) => card(item, true))}</ul>
        </>
      )}
      <dl className="doc-lists">
        {view.lists.map(([label, value]) => (
          <div key={label} className={label === "알레르기" && value !== "확인되지 않음" ? "doc-lists__allergy" : undefined}>
            <dt>{label}</dt>
            <dd>{value === "확인되지 않음" ? <span className="muted">확인되지 않음</span> : value}</dd>
          </div>
        ))}
      </dl>
      {view.other.map((line) => <p key={line}>{line}</p>)}
      <p className="muted doc-summary__note">환자가 확인한 기록의 요약이며 진단 결과가 아닙니다.</p>
    </div>
  );
}

export default function App() {
  const [status, setStatus] = useState<Status>("idle");
  const [showAllEpisodes, setShowAllEpisodes] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [message, setMessage] = useState("버튼을 누르고 증상을 말해 주세요.");
  const [intake, setIntake] = useState<IntakeResult | null>(null);
  const [listDrafts, setListDrafts] = useState<ListDrafts>(EMPTY_LIST_DRAFTS);
  const [backupMessage, setBackupMessage] = useState("");
  const [view, setView] = useState<View>(readView);

  useEffect(() => {
    const onHashChange = () => {
      const next = readView();
      setView(next);
      // A message belongs to the screen it came with; the save message comes with the summary that saving opens.
      if (next !== "summary") setRecordMessage("");
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  const [skippedQuestions, setSkippedQuestions] = useState<Set<string>>(new Set());
  // Two questions at a time; the rest behind "더 보기", so the review screen does not run long (2026-11-11).
  const [showAllQuestions, setShowAllQuestions] = useState(false);
  // The medicine fields: open when the words gave some, otherwise folded behind a button.
  const [listsOpen, setListsOpen] = useState(false);
  const [answerDrafts, setAnswerDrafts] = useState<Record<string, string>>({});
  const [extracting, setExtracting] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [records, setRecords] = useState<StoredIntakeRecord[]>([]);
  const [recordGroups, setRecordGroups] = useState<RecordGroup[]>([]);
  const [currentRecordGroupId, setCurrentGroupId] = useState("");
  const [savingRecord, setSavingRecord] = useState(false);
  const [recordMessage, setRecordMessage] = useState("");
  const [summaryMessage, setSummaryMessage] = useState("");
  const [summaryQrCode, setSummaryQrCode] = useState("");
  // The number that opens this QR: shown to the patient only, kept nowhere else (2026-11-11 encrypted QR).
  const [summaryQrNumber, setSummaryQrNumber] = useState("");
  // Doctor screen: the QR's text (camera, scanner or pasted), the number the patient says, and what it opened to.
  const [doctorQr, setDoctorQr] = useState("");
  const [doctorNumber, setDoctorNumber] = useState("");
  const [doctorSummary, setDoctorSummary] = useState("");
  const [doctorMessage, setDoctorMessage] = useState("");
  const [doctorBusy, setDoctorBusy] = useState(false);
  const [calendarMonth, setCalendarMonth] = useState<Date | null>(null);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [selectedHistory, setSelectedHistory] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timeoutRef = useRef<number | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const audioSourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const audioProcessorRef = useRef<ScriptProcessorNode | null>(null);
  const silentGainRef = useRef<GainNode | null>(null);
  const liveSamplesRef = useRef<Float32Array[]>([]);
  const liveSampleRateRef = useRef(16_000);
  const liveIntervalRef = useRef<number | null>(null);
  const liveRequestRef = useRef<AbortController | null>(null);
  const liveRequestRunningRef = useRef(false);
  // On the phone: the running caption request (small model), awaited before the final transcription.
  const phoneCaptionRef = useRef<Promise<void> | null>(null);
  // On the phone with an on-device Korean recognizer: its caption listener while a recording is live, and the
  // turbo check of the transcript it produced (compared when the patient asks to organize the symptoms).
  const deviceSessionRef = useRef<PluginListenerHandle | null>(null);
  // Symptoms the on-device model found that the rules do not know (HANDOFF 7-1-1), offered to add on the review screen.
  const [outsideFound, setOutsideFound] = useState<OutsideSymptom[]>([]);
  // What the model is doing for this review, shown so "could not run" never reads as "found nothing".
  const [aiState, setAiState] = useState<AiState | null>(null);
  // The card a suggestion was just added as: briefly marked and scrolled to, as it lands above the suggestions.
  const [addedIndex, setAddedIndex] = useState<number | null>(null);
  // The card being filled in (a hand-added symptom, or an AI part with no name): open until "이 증상으로 추가하기".
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const outsideRunRef = useRef(0);
  const turboCheckRef = useRef<{ deviceText: string; turbo: Promise<string | null>; done: boolean } | null>(null);
  const [verification, setVerification] = useState<{ quickText: string; turboText: string; changes: FactChange<SymptomObservation>[] } | null>(null);
  const verificationRef = useRef<HTMLDivElement | null>(null);
  // The review screen opens on the on-device transcript; saving waits until turbo has checked it.
  const [turboChecking, setTurboChecking] = useState(false);
  const transcriptRef = useRef<HTMLTextAreaElement | null>(null);
  const savingRecordRef = useRef(false);

  useEffect(() => {
    void listIntakeRecords()
      .then((loadedRecords) => {
        setRecords(loadedRecords);
        const groups = prepareRecordGroups(loadedRecords);
        setRecordGroups(groups);
        setCurrentGroupId(getCurrentRecordGroupId(groups));
      })
      .catch(() => setRecordMessage("저장된 기록을 불러오지 못했습니다."));
    return () => {
      stopLiveCapture();
      stopMediaTracks();
    };
  }, []);

  useEffect(() => {
    setSummaryQrCode("");
    setSummaryMessage("");
  }, [records, recordGroups, currentRecordGroupId]);

  function stopLiveCapture() {
    if (liveIntervalRef.current !== null) {
      window.clearInterval(liveIntervalRef.current);
      liveIntervalRef.current = null;
    }
    liveRequestRef.current?.abort();
    liveRequestRef.current = null;
    liveRequestRunningRef.current = false;
    audioProcessorRef.current?.disconnect();
    audioSourceRef.current?.disconnect();
    silentGainRef.current?.disconnect();
    audioProcessorRef.current = null;
    audioSourceRef.current = null;
    silentGainRef.current = null;
    void audioContextRef.current?.close();
    audioContextRef.current = null;
  }

  async function requestLiveTranscript() {
    if (liveRequestRunningRef.current) return;
    const sampleCount = liveSamplesRef.current.reduce(
      (total, chunk) => total + chunk.length,
      0,
    );
    if (sampleCount < liveSampleRateRef.current * 0.6) return;

    liveRequestRunningRef.current = true;
    const controller = new AbortController();
    liveRequestRef.current = controller;
    const form = new FormData();
    form.append(
      "file",
      encodeMonoWav([...liveSamplesRef.current], liveSampleRateRef.current),
      "live.wav",
    );

    try {
      const response = await fetch("/v1/stt/transcribe", {
        method: "POST",
        body: form,
        signal: controller.signal,
      });
      const data = await response.json();
      if (response.ok && typeof data.transcript === "string" && data.transcript.trim()) {
        setTranscript(data.transcript);
        setMessage("듣고 있습니다. 말하는 동안 문장이 계속 수정될 수 있습니다.");
      }
    } catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        console.error("Live transcription failed", error);
      }
    } finally {
      if (liveRequestRef.current === controller) liveRequestRef.current = null;
      liveRequestRunningRef.current = false;
    }
  }

  async function startLiveCapture(stream: MediaStream) {
    const context = new AudioContext({ sampleRate: 16_000 });
    await context.resume();
    const source = context.createMediaStreamSource(stream);
    const processor = context.createScriptProcessor(4096, 1, 1);
    const silentGain = context.createGain();
    silentGain.gain.value = 0;
    liveSamplesRef.current = [];
    liveSampleRateRef.current = context.sampleRate;
    processor.onaudioprocess = (event) => {
      const chunk = new Float32Array(event.inputBuffer.getChannelData(0));
      liveSamplesRef.current.push(chunk);
      // The on-device recognizer hears the same audio that turbo will check.
      if (deviceSessionRef.current) void DeviceStt.push({ pcm16: pcm16Base64([chunk]) });
    };
    source.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(context.destination);
    audioContextRef.current = context;
    audioSourceRef.current = source;
    audioProcessorRef.current = processor;
    silentGainRef.current = silentGain;
    // The on-device recognizer captions by itself. Otherwise on the phone a small quick model captions and
    // turbo transcribes once at the end; in the browser the server re-transcribes as the patient speaks.
    if (deviceSessionRef.current) return;
    liveIntervalRef.current = window.setInterval(
      () => void (usesPhoneStt ? requestPhoneCaption() : requestLiveTranscript()),
      LIVE_TRANSCRIPTION_INTERVAL_MS,
    );
  }

  function stopMediaTracks() {
    if (timeoutRef.current !== null) {
      window.clearTimeout(timeoutRef.current);
      timeoutRef.current = null;
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setStatus("error");
      setMessage("이 브라우저에서는 음성 녹음을 지원하지 않습니다.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : undefined;
      const recorder = new MediaRecorder(
        stream,
        preferredType ? { mimeType: preferredType } : undefined,
      );

      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => void (usesPhoneStt ? transcribeOnPhone() : sendRecording(recorder.mimeType || "audio/webm"));
      turboCheckRef.current = null;
      setVerification(null);
      setTurboChecking(false);
      if (usesPhoneStt && await deviceSttReady()) {
        try {
          await DeviceStt.start();
          deviceSessionRef.current = await DeviceStt.addListener("caption", (event) => {
            // Captions are only shown while recording; they are never saved as the record.
            if (deviceSessionRef.current) setTranscript(event.text);
          });
        } catch {
          deviceSessionRef.current = null; // fall back to the small model and turbo
        }
      }
      recorder.start();
      await startLiveCapture(stream);
      setStatus("recording");
      setMessage(deviceSessionRef.current
        ? "듣고 있습니다. 말하는 대로 글자가 나옵니다."
        : usesPhoneStt
          ? "듣고 있습니다. 미리보기 자막은 대략적이고, 녹음 종료를 누르면 정확하게 다시 바꿉니다."
          : "듣고 있습니다. 말하는 동안 변환 문장이 표시됩니다.");
      timeoutRef.current = window.setTimeout(() => stopRecording(), MAX_RECORDING_MS);
    } catch {
      stopMediaTracks();
      setStatus("error");
      setMessage("마이크를 사용할 수 없습니다. 브라우저 권한을 확인해 주세요.");
    }
  }

  function stopRecording() {
    if (recorderRef.current?.state === "recording") {
      stopLiveCapture();
      recorderRef.current.stop();
      setStatus("transcribing");
      setMessage("음성을 글자로 바꾸고 있습니다. 첫 실행은 시간이 더 걸릴 수 있습니다.");
    }
    stopMediaTracks();
  }

  function startTextEntry() {
    turboCheckRef.current = null; // typed text is the patient's own; nothing to check against
    setVerification(null);
    setTurboChecking(false);
    setStatus("idle");
    setIntake(null);
    setConfirmed(false);
    setMessage("증상을 직접 입력한 뒤 증상 정보 정리를 눌러 주세요.");
    window.requestAnimationFrame(() => transcriptRef.current?.focus());
  }

  async function sendRecording(contentType: string) {
    const audio = new Blob(chunksRef.current, { type: contentType });
    chunksRef.current = [];

    if (audio.size === 0) {
      setStatus("error");
      setMessage("녹음된 음성이 없습니다. 다시 시도해 주세요.");
      return;
    }

    const form = new FormData();
    form.append("file", audio, "recording.webm");

    try {
      const response = await fetch("/v1/stt/transcribe", { method: "POST", body: form });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "음성 변환에 실패했습니다.");

      setTranscript(data.transcript);
      setIntake(null);
      setConfirmed(false);
      setStatus("done");
      setMessage("변환 결과를 확인하고 틀린 부분을 직접 수정해 주세요.");
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "음성 변환에 실패했습니다.");
    }
  }

  // The 16 kHz samples captured for live preview go to whisper.cpp on the phone; nothing is uploaded.
  function requestPhoneCaption() {
    if (phoneCaptionRef.current || liveSampleRateRef.current !== 16_000) return;
    const samples = joinChunks(liveSamplesRef.current);
    if (!hasSpeech(samples)) return;
    phoneCaptionRef.current = Whisper.preview({ pcm16: pcm16Base64([samples]) })
      .then((result) => {
        // A caption that finishes after "녹음 종료" must not overwrite the final transcript.
        if (liveIntervalRef.current !== null && result.transcript) setTranscript(tidyCaption(result.transcript));
      })
      .catch(() => {
        // No caption model on this phone: keep recording without captions.
        if (liveIntervalRef.current !== null) window.clearInterval(liveIntervalRef.current);
        liveIntervalRef.current = null;
      })
      .finally(() => {
        phoneCaptionRef.current = null;
      });
  }

  async function transcribeOnPhone() {
    chunksRef.current = [];
    const recording = joinChunks(liveSamplesRef.current);
    liveSamplesRef.current = [];
    const session = deviceSessionRef.current;
    deviceSessionRef.current = null;
    void session?.remove();
    if (liveSampleRateRef.current !== 16_000 || !hasSpeech(recording)) {
      if (session) void DeviceStt.stop().catch(() => undefined);
      setStatus("error");
      setMessage("녹음된 말소리가 없습니다. 다시 시도해 주세요.");
      return;
    }
    if (session) {
      try {
        const { transcript: deviceText } = await DeviceStt.stop();
        if (deviceText) {
          setTranscript(deviceText);
          setIntake(null);
          setConfirmed(false);
          setStatus("done");
          setMessage("변환 결과를 확인하고 틀린 부분을 직접 수정해 주세요. 정밀 인식으로 한 번 더 확인하고 있습니다.");
          // turbo checks the same audio while the patient reads; the result is compared in extractMedicalInformation.
          turboCheckRef.current = {
            deviceText,
            done: false,
            turbo: Whisper.transcribe({ pcm16: pcm16Base64([trimSilence(recording)]) })
              .then((result) => spokenNumbersToDigits(result.transcript))
              .catch(() => null),
          };
          return;
        }
      } catch {
        // The on-device recognizer failed: turbo below transcribes the recording as before.
      }
    }
    setMessage("말씀하신 내용을 정확하게 다시 확인하고 있습니다. 잠시만 기다려 주세요.");
    try {
      await phoneCaptionRef.current;
      const result = await Whisper.transcribe({ pcm16: pcm16Base64([trimSilence(recording)]) });
      setTranscript(spokenNumbersToDigits(result.transcript));
      setIntake(null);
      setConfirmed(false);
      setStatus("done");
      setMessage("변환 결과를 확인하고 틀린 부분을 직접 수정해 주세요.");
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "음성 변환에 실패했습니다.");
    }
  }

  // The rules run on the phone itself (intake/extractor.ts), so reading needs no server (2026-10-15).
  function readIntake(text: string): IntakeResult {
    return extractIntake(text, localDateString());
  }

  // Runs in the background after the review screen opens on the on-device transcript. When turbo hears the medical
  // facts differently, each difference is offered above the save button to apply or ignore, so the patient's own
  // edits on the review screen stay. A transcript the patient has edited is theirs and is not checked.
  async function checkAgainstTurbo(text: string) {
    const check = turboCheckRef.current;
    if (!check || check.done) return;
    if (text !== check.deviceText) {
      turboCheckRef.current = null;
      return;
    }
    check.done = true;
    setTurboChecking(true);
    try {
      const turboText = await check.turbo;
      if (!turboText) return;
      const changes = turboText === check.deviceText
        ? []
        : factChanges(readIntake(check.deviceText), readIntake(turboText));
      // A new recording or typed text started while turbo ran: this result no longer applies.
      if (turboCheckRef.current !== check) return;
      // Kept even without changes, so the patient can read what turbo heard.
      setVerification({ quickText: check.deviceText, turboText, changes });
    } catch {
      // The check is a second opinion; if turbo fails, the on-device transcript stands.
    } finally {
      if (turboCheckRef.current === check) setTurboChecking(false);
    }
  }

  // "모두 반영" adds or changes only what turbo heard differently, so details the patient set stay.
  function resolveVerification(apply: boolean) {
    const changes = apply ? verification?.changes ?? [] : [];
    setVerification((current) => current && { ...current, changes: [] });
    if (changes.length === 0) return;
    // The AI's suggestions were read from the first transcript ("냄새도 잘 못 먹겠어요"); once turbo's reading is taken,
    // read them again from turbo's text so a misheard part is not offered (2026-11-11 phone test).
    if (verification?.turboText) void findOutsideSymptoms(verification.turboText);
    setIntake((current) => {
      if (!current) return current;
      let symptoms = current.symptoms;
      for (const change of changes) {
        if (change.kind !== "symptom") continue;
        const turboSymptom = change.symptom;
        const index = symptoms.findIndex((symptom) => symptom.name === change.name);
        symptoms = !turboSymptom
          ? symptoms.filter((_, itemIndex) => itemIndex !== index)
          : index < 0
            ? [...symptoms, turboSymptom]
            : symptoms.map((symptom, itemIndex) => itemIndex === index
              ? {
                ...symptom,
                status: turboSymptom.status,
                onset: turboSymptom.onset,
                onset_date: turboSymptom.onset_date,
                severity: turboSymptom.severity ?? symptom.severity,
                frequency: turboSymptom.frequency ?? symptom.frequency,
                trend: turboSymptom.trend ?? symptom.trend,
                details: turboSymptom.details ?? symptom.details,
              }
              : symptom);
      }
      return { ...current, symptoms };
    });
    setListDrafts((current) => {
      const next = { ...current };
      for (const kind of ["medications", "allergies", "medical_history"] as const) {
        const listChanges = changes.flatMap((change) => change.kind === kind ? [change] : []);
        if (listChanges.length) next[kind] = applyListChanges(parseList(next[kind]), listChanges).join(", ");
      }
      return next;
    });
    setConfirmed(false);
  }

  async function extractMedicalInformation(text = transcript) {
    if (!text.trim()) return;
    setExtracting(true);
    setConfirmed(false);
    try {
      const result = readIntake(text);
      setIntake(result);
      setSkippedQuestions(new Set());
      setShowAllQuestions(false);
      setEditingIndex(null);
      setListsOpen(result.medications.length + result.allergies.length + result.medical_history.length > 0);
      setAnswerDrafts({});
      setListDrafts({
        medications: result.medications.join(", "),
        allergies: result.allergies.join(", "),
        medical_history: result.medical_history.join(", "),
      });
      go("review");
      void checkAgainstTurbo(text);
      void findOutsideSymptoms(text);
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "의료정보를 정리하지 못했습니다.");
    } finally {
      setExtracting(false);
    }
  }

  // Runs after the review screen opens: the model's parts the rules missed are offered to add, and where a symptom the
  // rules found is ("관자놀이도 욱신거려" → 두통) fills its body site when the rules left it empty.
  async function findOutsideSymptoms(text: string) {
    const run = ++outsideRunRef.current;
    setOutsideFound([]);
    setAddedIndex(null);
    // A newer reading (or an edited transcript) bumps the run; this one's states and results are then dropped.
    const last = await runAiAssist(text, extractIntake(text, localDateString()), loadSpanModel,
      (state) => { if (run === outsideRunRef.current) setAiState(state); });
    if (run !== outsideRunRef.current || last.kind !== "done") return;
    setIntake((current) => current && ({
      ...current,
      symptoms: current.symptoms.map((symptom) =>
        symptom.body_site ? symptom : { ...symptom, body_site: last.sites.get(symptom.name)?.[0] ?? null }),
    }));
    setOutsideFound(last.found.filter((part) => !part.known));
  }

  function addOutsideSymptom(part: OutsideSymptom) {
    const [kind, site] = part.name.split("/");
    setIntake((current) => current && ({
      ...current,
      symptoms: [...current.symptoms, {
        name: part.name === "기타" ? part.text : kind,
        status: part.status,
        body_site: site ?? part.site,
        onset: null,
        onset_date: null,
        severity: null,
        frequency: null,
        trend: null,
        source_text: part.text,
      }],
    }));
    setOutsideFound((current) => current.filter((item) => item !== part));
    setConfirmed(false);
    const index = intake?.symptoms.length ?? 0;
    setAddedIndex(index);
    if (part.name === "기타") setEditingIndex(index);
    scrollToSymptom(index);
  }

  // By the card's own index: the cards are shown present-first, not in list order.
  function scrollToSymptom(index: number) {
    setTimeout(() => document.querySelector(`.observation[data-index="${index}"]`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
  }

  async function answerFollowUp(question: FollowUpQuestion, answer: string) {
    const value = answer.trim();
    const index = intake?.symptoms.findIndex((symptom) => symptom.name === question.symptom) ?? -1;
    if (!value || !intake || index < 0) return;
    if (question.field !== "onset") {
      updateSymptom(index, { [question.field]: value });
      return;
    }
    // Reuse the extractor so "어제부터" gets the same wording and date as a spoken onset; otherwise keep the words.
    const found = readIntake(`${value} ${intake.symptoms[index].source_text}`).symptoms
      .find((symptom) => symptom.name === question.symptom && symptom.onset);
    updateSymptom(index, found ? { onset: found.onset, onset_date: found.onset_date } : { onset: value, onset_date: null });
  }

  function updateSymptom(index: number, changes: Partial<SymptomObservation>) {
    setIntake((current) => current && ({
      ...current,
      symptoms: current.symptoms.map((item, itemIndex) =>
        itemIndex === index ? { ...item, ...changes } : item,
      ),
    }));
    setConfirmed(false);
  }

  function addSymptom() {
    setIntake((current) => current && ({
      ...current,
      symptoms: [...current.symptoms, {
        name: "",
        status: "present",
        body_site: null,
        onset: null,
        onset_date: null,
        severity: null,
        frequency: null,
        trend: null,
        source_text: "사용자가 직접 추가",
      }],
    }));
    setConfirmed(false);
    const index = intake?.symptoms.length ?? 0;
    setAddedIndex(null);
    setEditingIndex(index);
    scrollToSymptom(index);
  }

  function finishSymptom(index: number) {
    setEditingIndex(null);
    setAddedIndex(index);
    scrollToSymptom(index);
  }

  function removeSymptom(index: number) {
    setAddedIndex(null);
    setEditingIndex(null);
    setIntake((current) => current && ({
      ...current,
      symptoms: current.symptoms.filter((_, itemIndex) => itemIndex !== index),
    }));
    setConfirmed(false);
  }

  function moveOtherToPatient(index: number) {
    setIntake((current) => {
      if (!current) return current;
      const item = current.others_symptoms[index];
      return {
        ...current,
        others_symptoms: current.others_symptoms.filter((_, itemIndex) => itemIndex !== index),
        symptoms: [...current.symptoms, {
          name: item.symptom,
          status: "present",
          body_site: null,
          onset: null,
        onset_date: null,
          severity: null,
          frequency: null,
          trend: null,
          source_text: item.source_text,
        }],
      };
    });
    setConfirmed(false);
  }

  function removeOther(index: number) {
    setIntake((current) => current && ({
      ...current,
      others_symptoms: current.others_symptoms.filter((_, itemIndex) => itemIndex !== index),
    }));
    setConfirmed(false);
  }

  // Questions about the medicine list: a pill taken without a name, a medicine named without how much.
  const tightness = intake ? vagueTightness(transcript, intake.symptoms) : null;
  const medicineQuestions = [
    ...(tightness ? [{
      key: `tightness:${tightness}`,
      question: `“${tightness}”: 어디가 답답한가요?`,
      placeholder: "직접 입력 (증상 이름)",
      choices: Object.keys(TIGHTNESS_CHOICES),
      apply: (answer: string) => {
        const name = TIGHTNESS_CHOICES[answer] ?? answer.trim();
        if (!name) return;
        setIntake((current) => current && ({ ...current, symptoms: [...current.symptoms, {
          name, status: "present", body_site: null, onset: null, onset_date: null,
          severity: null, frequency: null, trend: null, source_text: tightness,
        }] }));
        // The AI's "추가로 확인할 표현: 답답한데" asks the same thing: answered here, it goes.
        setOutsideFound((current) => current.filter((part) => !part.text.includes(tightness) && !tightness.includes(part.text)));
        setConfirmed(false);
      },
    }] : []),
    ...unnamedMedicines(listDrafts.medications).map((line) => ({
      key: `medicine:${line}`,
      question: `먹은 약 이름이 뭔가요? (${line.replace("이름 모르는 약", "").trim() || "약"})`,
      placeholder: "예: 타이레놀",
      choices: undefined,
      apply: (answer: string) => answer.trim()
        && updateListDraft("medications", nameMedicine(listDrafts.medications, line, answer.trim())),
    })),
    ...medicinesWithoutDose(listDrafts.medications).map((line) => ({
      key: `dose:${line}`,
      question: `${line}: 한 번에 얼마나 먹었나요?`,
      placeholder: "예: 500mg, 자기 전 한 알",
      choices: ["반 알", "한 알", "두 알"],
      apply: (answer: string) => answer.trim()
        && updateListDraft("medications", addMedicineDetail(listDrafts.medications, line, answer.trim())),
    })),
  ].filter((question) => !skippedQuestions.has(question.key));

  function updateListDraft(key: keyof ListDrafts, value: string) {
    setListDrafts((current) => ({ ...current, [key]: value }));
    setConfirmed(false);
  }

  async function confirmAndSave() {
    if (!intake || !transcript.trim() || savingRecordRef.current || confirmed || turboChecking) return;
    if (verification?.changes.length) {
      verificationRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    if (!currentRecordGroupId) {
      setRecordMessage("증상 기록 묶음을 불러오는 중입니다. 잠시 후 다시 저장해 주세요.");
      return;
    }
    if (intake.symptoms.some((symptom) => !symptom.name.trim())) {
      setRecordMessage("이름이 비어 있는 증상이 있습니다. 증상 이름을 입력하거나 삭제해 주세요.");
      return;
    }
    savingRecordRef.current = true;
    setSavingRecord(true);
    setRecordMessage("");
    const record: StoredIntakeRecord = {
      id: crypto.randomUUID(),
      recordGroupId: currentRecordGroupId,
      createdAt: new Date().toISOString(),
      transcript: transcript.trim(),
      intake: {
        ...intake,
        symptoms: intake.symptoms.map((symptom) => ({
          ...symptom,
          name: symptom.name.trim(),
          frequency: tracksFrequency(symptom.name.trim()) ? symptom.frequency : null,
        })),
        medications: parseList(listDrafts.medications),
        allergies: parseList(listDrafts.allergies),
        medical_history: parseList(listDrafts.medical_history),
      },
    };
    try {
      await saveIntakeRecord(record);
      setRecords((current) => [record, ...current]);
      setConfirmed(true);
      const said = Object.fromEntries(
        Object.entries(intake.profile).filter(([, value]) => value !== null && value !== undefined),
      ) as PatientProfile;
      if (Object.keys(said).length > 0) updateProfile(said);
      go("summary");
      setRecordMessage("이 휴대폰에 기록을 저장했습니다.");
    } catch {
      setConfirmed(false);
      setRecordMessage("기록을 저장하지 못했습니다. 브라우저 저장 권한을 확인해 주세요.");
    } finally {
      savingRecordRef.current = false;
      setSavingRecord(false);
    }
  }

  async function removeRecord(id: string) {
    try {
      await deleteIntakeRecord(id);
      setRecords((current) => current.filter((record) => record.id !== id));
      setRecordMessage("기록을 삭제했습니다.");
      setBackupMessage("");
    } catch {
      setRecordMessage("기록을 삭제하지 못했습니다.");
    }
  }

  function selectRecordGroup(id: string) {
    setCurrentRecordGroupId(id);
    setCurrentGroupId(id);
    setTranscript("");
    setIntake(null);
    setConfirmed(false);
    setRecordMessage("");
  }

  function startNewRecordGroup() {
    const group = createRecordGroup();
    setRecordGroups((current) => [group, ...current]);
    selectRecordGroup(group.id);
    setMessage("새 증상 기록을 시작했습니다. 증상을 말하거나 입력해 주세요.");
  }

  async function removeCurrentRecordGroup() {
    if (!currentRecordGroupId) return;
    try {
      await Promise.all(visibleRecords.map((record) => deleteIntakeRecord(record.id)));
      setRecords((current) => current.filter(
        (record) => (record.recordGroupId || LEGACY_RECORD_GROUP_ID) !== currentRecordGroupId,
      ));
      let remaining = deleteRecordGroup(currentRecordGroupId);
      if (remaining.length === 0) {
        const replacement = createRecordGroup();
        remaining = [replacement];
      }
      setRecordGroups(remaining);
      selectRecordGroup(remaining[0].id);
      setRecordMessage("선택한 증상 기록 묶음을 삭제했습니다.");
    } catch {
      setRecordMessage("증상 기록 묶음을 삭제하지 못했습니다.");
    }
  }

  const busy = status === "recording" || status === "transcribing";
  const turboTextLink = verification && (
    <details className="turbo-text">
      <summary>정밀 인식 문장 보기</summary>
      <p>{verification.turboText}</p>
    </details>
  );
  const verificationBox = verification && (verification.changes.length === 0 ? (
    <div className="verification-done"><ActionIcon name="check" size={18} />정밀 인식으로 확인했어요{turboTextLink}</div>
  ) : (
    <div className="review-warning verification" role="status" ref={verificationRef}>
      <div className="verification__row">
        <strong>정밀 인식이 {verification.changes.length}가지를 다르게 들었어요</strong>
        <button type="button" onClick={() => resolveVerification(true)}>모두 반영</button>
        <button className="button--secondary" type="button" onClick={() => resolveVerification(false)}>무시</button>
      </div>
      <details>
        <summary>무엇이 다른지 보기</summary>
        <p>처음 들은 말 → 다시 확인한 말</p>
        <ul>
          {describeChanges(verification.quickText, verification.turboText, verification.changes)
            .map((line) => <li key={line}>{line}</li>)}
        </ul>
      </details>
      {turboTextLink}
    </div>
  ));
  // Parts the rules could not read, minus those the model already offers or the patient added from its offers.
  const unexplainedFragments = (intake?.unrecognized_fragments ?? []).filter((fragment) =>
    ![...outsideFound.map((part) => part.text), ...(intake?.symptoms ?? []).map((symptom) => symptom.source_text)]
      .some((said) => fragment.replace(/\s+/g, "").includes(said.replace(/\s+/g, ""))));
  const visibleRecords = records.filter(
    (record) => (record.recordGroupId || LEGACY_RECORD_GROUP_ID) === currentRecordGroupId,
  );
  const timeline = buildTimeline(visibleRecords);
  const symptomEpisodes = buildSymptomEpisodes(visibleRecords);
  // The calendar opens on the latest recorded day until the user picks another.
  const latestEntry = timeline[timeline.length - 1];
  const shownDay = selectedDay ?? (latestEntry ? dayKey(latestEntry.createdAt) : null);
  const shownMonth = calendarMonth ?? (shownDay ? new Date(`${shownDay}T00:00:00`) : new Date());
  const calendarCells = monthGrid(shownMonth.getFullYear(), shownMonth.getMonth(), timeline, symptomEpisodes);
  const shownDayEntries = timeline.filter((entry) => dayKey(entry.createdAt) === shownDay);
  const todayKey = dayKey(new Date());
  const activeEpisodes = symptomEpisodes.filter((episode) => episode.status === "active");
  const episodeDays = [...activeEpisodes.reduce((days, episode) => {
    const period = episodePeriod(episode);
    return days.set(period, [...(days.get(period) ?? []), episode.name]);
  }, new Map<string, string[]>())];
  const moveMonth = (offset: number) =>
    setCalendarMonth(new Date(shownMonth.getFullYear(), shownMonth.getMonth() + offset, 1));
  const profile = recordGroups.find((group) => group.id === currentRecordGroupId)?.profile ?? {};
  const visitSummary = buildVisitSummary(visibleRecords, symptomEpisodes, profile);
  // Summary: the five most pressing current symptoms in sight, the rest one tap away (2026-12-05 user request).
  // Danger signs first, then worsening, then the worst severity, then the latest started.
  const pressing = (symptom: SymptomEpisode) =>
    (wasUrgent(symptom) ? 4 : 0) + (symptom.latestTrend === "worsening" ? 2 : 0) + (severityValue(symptom.peakSeverity) ?? 0);
  const summaryActive = (visitSummary?.symptoms ?? []).filter((symptom) => symptom.status === "active")
    .map((symptom, index) => ({ symptom, index }))
    .sort((a, b) => pressing(b.symptom) - pressing(a.symptom) || a.index - b.index)
    .map(({ symptom }) => symptom);
  const summaryTop = summaryActive.slice(0, 5);
  const summaryRest = summaryActive.slice(5);
  const summaryRow = (symptom: SymptomEpisode) => (
    <li key={`summary-${symptom.id}`} className="symptom-row">
      {/* folded to one line so ten symptoms fit on a screen; tap opens the details (2026-12-05) */}
      <details>
      <summary className="symptom-row__head">
        <strong>{symptom.name}</strong>
        {symptom.latestTrend && (
          <span className={`trend trend--${TREND_BADGE[symptom.latestTrend].tone}`}>
            {TREND_BADGE[symptom.latestTrend].label}
          </span>
        )}
        <span className="symptom-row__brief">
          {[symptom.bodySite, formatOnset(symptom.statedOnset, symptom.statedOnsetDate, symptom.statedOnsetAt), symptom.peakSeverity].filter(Boolean).join(" · ")}
        </span>
      </summary>
      <dl className="facts">
        {symptom.bodySite && <div><dt>부위</dt><dd>{symptom.bodySite}</dd></div>}
        <div><dt>시작</dt><dd>{formatOnset(symptom.statedOnset, symptom.statedOnsetDate, symptom.statedOnsetAt) || "확인되지 않음"}</dd></div>
        <div><dt>가장 심한 정도</dt><dd>{symptom.peakSeverity || "확인되지 않음"}</dd></div>
        {tracksFrequency(symptom.name) && symptom.frequencies.length > 0 && (
          <div><dt>횟수</dt><dd>{symptom.frequencies.join(", ")}</dd></div>
        )}
        {symptom.details.length > 0 && <div><dt>특징</dt><dd>{symptom.details.join(", ")}</dd></div>}
        <div><dt>기록</dt><dd>{symptom.recordCount}회</dd></div>
      </dl>
      </details>
    </li>
  );
  const step = view === "record" ? 1 : view === "review" ? 2 : view === "summary" ? 3 : 0;
  // The doctor's "come back if…" from a recent visit, met by what is being recorded now (2026-12-03).
  const followUps = view === "review" && intake
    ? followUpAlerts(loadTalks().flatMap((talk) => (talk.followUp ? [talk.followUp] : [])), intake.symptoms, new Date())
    : [];
  const symptomHistories = buildSymptomHistories(timeline);
  const shownHistory = symptomHistories.find((history) => history.name === selectedHistory) ?? symptomHistories[0];
  const shownKnown = shownHistory?.points.filter((point) => point.status !== "uncertain") ?? [];
  // Two pages, not tabs: each has its own address, so the phone's back button returns to the other.
  const historySwitch = (
    <nav className="view-switch" aria-label="지난 기록 보는 방식">
      <a href="#/history" aria-current={view === "history" ? "page" : undefined}>날짜별</a>
      <a href="#/trends" aria-current={view === "trends" ? "page" : undefined}>증상별</a>
    </nav>
  );

  function startNewEntry() {
    setTranscript("");
    setIntake(null);
    setConfirmed(false);
    setRecordMessage("");
    go("record");
  }
  const currentGroupName = recordGroups.find((group) => group.id === currentRecordGroupId)?.name;

  function updateProfile(changes: Partial<PatientProfile>) {
    if (!currentRecordGroupId) return;
    setRecordGroups(updateRecordGroupProfile(currentRecordGroupId, { ...profile, ...changes }));
  }

  async function copyVisitSummary() {
    if (!visitSummary) return;
    try {
      await navigator.clipboard.writeText(visitSummaryText(visitSummary));
      setSummaryMessage("진료 전 요약을 복사했습니다.");
    } catch {
      setSummaryMessage("요약을 복사하지 못했습니다. 브라우저의 클립보드 권한을 확인해 주세요.");
    }
  }

  async function toggleVisitSummaryQr() {
    if (summaryQrCode) {
      setSummaryQrCode("");
      setSummaryMessage("");
      return;
    }
    if (!visitSummary) return;
    try {
      // Only ciphertext goes in the QR; the number is told to the doctor in the room (docs/QR_FORMAT.md).
      const number = newKeyNumber();
      const dataUrl = await QRCode.toDataURL(await encryptSummary(visitSummaryText(visitSummary), number), {
        errorCorrectionLevel: "M",
        margin: 2,
        width: 360,
      });
      setSummaryQrNumber(number);
      setSummaryQrCode(dataUrl);
      setSummaryMessage("암호화한 QR을 만들었습니다. 환자 정보가 서버로 전송되지는 않습니다.");
    } catch {
      setSummaryMessage("기록이 너무 길어 QR을 만들지 못했습니다. PDF 저장을 이용해 주세요.");
    }
  }

  // Doctor screen. Nothing leaves the device: the QR is opened here with the number the patient says.
  async function openDoctorQr() {
    setDoctorBusy(true);
    setDoctorSummary("");
    try {
      setDoctorSummary(await decryptSummary(doctorQr, doctorNumber));
      setDoctorMessage("");
    } catch (error) {
      setDoctorMessage(error instanceof Error ? error.message : "QR을 열지 못했습니다.");
    } finally {
      setDoctorBusy(false);
    }
  }

  // A photo of the QR (or the phone camera via capture), read by the platform's BarcodeDetector where there is one.
  async function readDoctorQrPhoto(file: File | undefined) {
    if (!file) return;
    const Detector = (window as unknown as { BarcodeDetector?: new (options: { formats: string[] }) => {
      detect(image: ImageBitmap): Promise<Array<{ rawValue: string }>>;
    } }).BarcodeDetector;
    if (!Detector) {
      setDoctorMessage("이 기기는 사진에서 QR을 읽지 못해요. 카메라 앱이나 스캐너로 읽은 글을 위 칸에 붙여넣어 주세요.");
      return;
    }
    try {
      const [found] = await new Detector({ formats: ["qr_code"] }).detect(await createImageBitmap(file));
      if (!found) throw new Error();
      setDoctorQr(found.rawValue);
      setDoctorMessage("QR을 읽었어요. 환자가 불러 주는 번호를 넣어 주세요.");
    } catch {
      setDoctorMessage("사진에서 QR을 찾지 못했어요. 다시 찍어 주세요.");
    }
  }

  function printVisitSummary() {
    setSummaryMessage("인쇄 화면에서 대상을 PDF로 저장으로 선택해 주세요.");
    document.querySelectorAll(".visit-summary-symptoms details").forEach((item) => { (item as HTMLDetailsElement).open = true; });
    window.print();
  }

  function exportBackup() {
    if (records.length === 0) {
      setBackupMessage("내보낼 기록이 없습니다.");
      return;
    }
    const backup = createBackup(recordGroups, records);
    const url = URL.createObjectURL(new Blob([JSON.stringify(backup, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `medmap-backup-${backup.exportedAt.slice(0, 10)}.json`;
    link.click();
    URL.revokeObjectURL(url);
    setBackupMessage(`기록 ${records.length}개를 백업 파일로 내보냈습니다. 파일에 건강 정보가 들어 있으니 안전하게 보관해 주세요.`);
  }

  async function importBackup(file: File) {
    setRecordMessage("");
    try {
      const backup = parseBackup(await file.text());
      const knownIds = new Set(records.map((record) => record.id));
      const newRecords = backup.records.filter((record) => !knownIds.has(record.id));
      await saveIntakeRecords(newRecords);
      const allRecords = [...records, ...newRecords].sort(
        (left, right) => right.createdAt.localeCompare(left.createdAt),
      );
      mergeRecordGroups(backup.groups);
      setRecords(allRecords);
      setRecordGroups(prepareRecordGroups(allRecords));
      const skipped = backup.records.length - newRecords.length;
      setBackupMessage(
        `기록 ${newRecords.length}개를 가져왔습니다.`
          + (skipped > 0 ? ` 이미 있는 기록 ${skipped}개는 건너뛰었습니다.` : ""),
      );
    } catch (error) {
      setBackupMessage(error instanceof Error ? error.message : "백업 파일을 가져오지 못했습니다.");
    }
  }

  return (
    <main className="page">
      <section className="card" aria-live="polite">
        {view === "home" ? (
          <header className="home-header">
            <p className="eyebrow">MedMap</p>
            <h1>증상을 기록하고<br />진료 때 보여 주세요</h1>
          </header>
        ) : (
          <header className="topbar">
            <button className="icon-button" type="button" onClick={() => go("home")} aria-label="처음 화면으로">
              <ActionIcon name="back" size={24} />
            </button>
            <h1 className="topbar__title">{VIEW_TITLE[view]}</h1>
          </header>
        )}
        {step > 0 && (
        <ol className="steps" aria-label="사용 순서">
          {["말하기", "확인", "요약"].map((label, index) => (
            <li
              key={label}
              className={`steps__item${index + 1 === step ? " steps__item--current" : ""}${index + 1 < step ? " steps__item--done" : ""}`}
              aria-current={index + 1 === step ? "step" : undefined}
            >
              <span>{index + 1}</span>{label}
            </li>
          ))}
        </ol>
        )}
        {view === "home" && (
          <section className="home-status" aria-label="지금 기록 상태">
            <div className="home-status__head">
              <h2>{latestEntry ? "진행 중인 증상" : "이렇게 써요"}</h2>
              {latestEntry && (
                <span className="home-status__last">
                  마지막 기록 {new Intl.DateTimeFormat("ko-KR", { month: "long", day: "numeric", weekday: "short" }).format(new Date(latestEntry.createdAt))}
                </span>
              )}
            </div>
            {activeEpisodes.length > 0 ? (
              <>
                {/* one line per start day, so ten symptoms read as two or three lines (2026-12-05) */}
                <ul className="episode-days">
                  {episodeDays.slice(0, showAllEpisodes ? undefined : 3).map(([period, names]) => (
                    <li key={period}><span>{period}</span><strong>{names.join(" · ")}</strong></li>
                  ))}
                </ul>
                {episodeDays.length > 3 && (
                  <button className="text-button" type="button" onClick={() => setShowAllEpisodes((open) => !open)}>
                    {showAllEpisodes ? "접기" : `${episodeDays.slice(3).reduce((sum, [, names]) => sum + names.length, 0)}개 더 보기`}
                  </button>
                )}
              </>
            ) : (
              latestEntry ? <p className="muted">진행 중인 증상이 없습니다.</p> : (
                <ol className="how-to">
                  <li><strong>말하거나 적기</strong><span>어디가 언제부터 어떻게 아픈지 편하게 말해 주세요.</span></li>
                  <li><strong>정리된 내용 확인</strong><span>증상·약·알레르기를 자동으로 정리해요. 틀린 곳만 고치면 돼요.</span></li>
                  <li><strong>진료 때 보여 주기</strong><span>쌓인 기록을 요약해 의사에게 보여 주거나 QR로 넘겨요.</span></li>
                </ol>
              )
            )}
          </section>
        )}
        {view === "home" && (
          <>
            <button className="cta" type="button" onClick={startNewEntry}>
              <ActionIcon name="mic" size={24} />
              새 증상 기록하기
            </button>
            <nav className="menu-list" aria-label="메뉴">
              {([
                ["summary", "summary", "진료 전 요약", visitSummary ? "의사에게 보여 줄 요약" : "기록을 저장하면 만들어져요", !visitSummary],
                ["visit", "mic", "진료 대화", "진료 중 대화를 녹음해 의사 말과 내 말을 나눠 정리", false],
                ["history", "calendar", "지난 기록", `${visibleRecords.length}개 · 달력과 증상별 변화`, false],
                ["profile", "user", "기본 정보", profileText(profile) || "나이·성별·흡연·음주 (선택)", false],
                ["doctor", "qr", "의사용 · QR 열기", "환자의 암호화 QR과 번호로 요약 보기", false],
              ] as const).map(([target, icon, label, hint, disabled]) => (
                <button className="menu-list__item" type="button" key={target} onClick={() => go(target)} disabled={disabled}>
                  <span className="menu-list__icon"><ActionIcon name={icon} size={22} /></span>
                  <span className="menu-list__text"><strong>{label}</strong><span>{hint}</span></span>
                  <ActionIcon name="next" size={20} />
                </button>
              ))}
            </nav>
            <details className="record-group-picker">
              <summary>
                <ActionIcon name="folder" size={18} />
                <span>기록 묶음 · {currentGroupName ?? "불러오는 중"}</span>
              </summary>
              <p>아픈 기간마다 기록 묶음을 나누면 요약·달력·PDF·QR이 그 묶음 안에서만 만들어집니다.</p>
              <label htmlFor="record-group">기록 묶음 바꾸기</label>
              <select
                id="record-group"
                value={currentRecordGroupId}
                onChange={(event) => selectRecordGroup(event.target.value)}
              >
                {recordGroups.map((group) => (
                  <option key={group.id} value={group.id}>{group.name}</option>
                ))}
              </select>
              <div className="button-row">
                <button className="button--secondary" type="button" onClick={startNewRecordGroup}>새 묶음 시작</button>
                <button className="button--delete" type="button" onClick={() => void removeCurrentRecordGroup()}>이 묶음 삭제</button>
              </div>
            </details>
          </>
        )}
        {view === "visit" && <VisitTalk summary={visitSummary} />}
        {view === "doctor" && (
          <section className="doctor-open" aria-label="암호화 QR 열기">
            <p className="lead">환자의 QR을 읽고, 환자가 불러 주는 12자리 번호를 넣으면 진료 전 요약이 보입니다. 이 기기 안에서만 풀며 아무 데도 보내지 않습니다.</p>
            <label htmlFor="doctor-qr">QR 내용</label>
            <textarea
              id="doctor-qr"
              rows={3}
              value={doctorQr}
              placeholder="스캐너로 읽거나, 카메라 앱으로 읽은 글을 붙여넣으세요 (MM1.로 시작)"
              onChange={(event) => { setDoctorQr(event.target.value); setDoctorSummary(""); }}
            />
            <label className="button--secondary fold-button doctor-open__photo">
              QR 사진 찍기 · 고르기
              <input type="file" accept="image/*" capture="environment" hidden
                onChange={(event) => { void readDoctorQrPhoto(event.target.files?.[0]); event.target.value = ""; }} />
            </label>
            <label htmlFor="doctor-number">환자가 불러 준 번호 (숫자 12자리)</label>
            <input
              id="doctor-number"
              inputMode="numeric"
              autoComplete="off"
              value={doctorNumber}
              placeholder="예: 4821-0937-5562"
              onChange={(event) => { setDoctorNumber(event.target.value); setDoctorSummary(""); }}
            />
            <button
              className="primary-wide"
              type="button"
              disabled={doctorBusy || !doctorQr.trim() || keyDigits(doctorNumber).length !== KEY_DIGITS}
              onClick={() => void openDoctorQr()}
            >
              {doctorBusy ? "여는 중…" : "요약 열기"}
            </button>
            {doctorMessage && <p className="record-message" role="status">{doctorMessage}</p>}
            {doctorSummary && (
              <>
                <DoctorSummary text={doctorSummary} />
                <div className="button-row">
                  <button type="button" onClick={() => void navigator.clipboard.writeText(doctorSummary)
                    .then(() => setDoctorMessage("요약을 복사했어요. EMR에 붙여넣으세요."))
                    .catch(() => setDoctorMessage("복사하지 못했어요. 글을 길게 눌러 복사해 주세요."))}>
                    요약 복사
                  </button>
                  <button className="button--secondary" type="button"
                    onClick={() => { setDoctorQr(""); setDoctorNumber(""); setDoctorSummary(""); setDoctorMessage(""); }}>
                    지우기
                  </button>
                </div>
              </>
            )}
          </section>
        )}
        {view === "profile" && (
        <section className="patient-profile">
          <p className="lead">진료 전 요약에 함께 적힙니다. 모두 선택 사항이며 이 휴대폰에만 저장됩니다.</p>
          <label>
            나이
            <input
              type="number"
              min={0}
              max={130}
              value={profile.age ?? ""}
              onChange={(event) => updateProfile({
                age: event.target.value === "" ? null : Math.min(130, Math.max(0, Math.floor(Number(event.target.value)))),
              })}
            />
          </label>
          <label>
            성별
            <select
              value={profile.sex ?? ""}
              onChange={(event) => updateProfile({ sex: (event.target.value || null) as PatientProfile["sex"] })}
            >
              <option value="">선택 안 함</option>
              <option value="female">여성</option>
              <option value="male">남성</option>
            </select>
          </label>
          {profile.sex === "female" && (
            <label>
              임신 가능성
              <select
                value={profile.pregnancy ?? ""}
                onChange={(event) => updateProfile({ pregnancy: (event.target.value || null) as PatientProfile["pregnancy"] })}
              >
                <option value="">선택 안 함</option>
                <option value="yes">임신 중이거나 가능성 있음</option>
                <option value="no">임신 아님</option>
                <option value="unknown">모름</option>
              </select>
            </label>
          )}
          <label>
            흡연
            <select
              value={profile.smoking ?? ""}
              onChange={(event) => updateProfile({ smoking: (event.target.value || null) as PatientProfile["smoking"] })}
            >
              <option value="">선택 안 함</option>
              <option value="current">흡연</option>
              <option value="former">과거 흡연</option>
              <option value="never">비흡연</option>
            </select>
          </label>
          <label>
            음주
            <select
              value={profile.drinking ?? ""}
              onChange={(event) => updateProfile({ drinking: (event.target.value || null) as PatientProfile["drinking"] })}
            >
              <option value="">선택 안 함</option>
              <option value="yes">음주</option>
              <option value="no">음주 안 함</option>
            </select>
          </label>
          <button type="button" onClick={() => go("home")}>완료</button>
        </section>
        )}
        {view === "record" && (
        <>
        <h2 className="step-title">어디가 어떻게 불편하세요?</h2>
        <p className={`status status--${status}`}>{message}</p>
        {status === "transcribing" && <progress className="stt-progress" aria-label="음성 변환 중" />}

        <div className="controls">
          {status === "recording" ? (
            <button className="button--stop" type="button" onClick={stopRecording}>
              <span className="rec-dot" aria-hidden="true" />
              녹음 종료
            </button>
          ) : (
            <>
              <button type="button" onClick={startRecording} disabled={busy}>
                <ActionIcon name="mic" size={22} />
                {status === "transcribing" ? "변환 중…" : "말로 기록"}
              </button>
              <button
                className="button--secondary"
                type="button"
                onClick={startTextEntry}
                disabled={busy}
              >
                <ActionIcon name="keyboard" size={22} />
                글로 적기
              </button>
            </>
          )}
        </div>

        <label htmlFor="transcript">말한 내용</label>
        <textarea
          ref={transcriptRef}
          id="transcript"
          value={transcript}
          onChange={(event) => {
            setTranscript(event.target.value);
            outsideRunRef.current += 1; // a model reading of the old text must not land on the new one
            setAiState(null);
            setIntake(null);
            setConfirmed(false);
          }}
          placeholder="예: 어제부터 머리가 아프고 열이 38도까지 났어요."
          rows={5}
          disabled={status === "transcribing"}
        />

        <button
          className="primary-wide"
          type="button"
          onClick={() => void extractMedicalInformation()}
          disabled={!transcript.trim() || extracting || busy}
        >
          {extracting ? "정리 중…" : "증상 정리하기"}
        </button>
        </>
        )}

        {view === "review" && !intake && (
          <div className="empty-step">
            <p className="empty-result">정리된 내용이 없습니다. 먼저 증상을 말하거나 적어 주세요.</p>
            <button type="button" onClick={() => go("record")}>증상 말하기로 가기</button>
          </div>
        )}
        {view === "review" && intake && (
          <section className="intake" aria-label="정리된 의료정보">
            <p className="lead">말씀하신 내용을 이렇게 정리했어요. 틀린 곳은 고쳐 주세요.</p>
            {urgentSymptoms(intake.symptoms).length > 0 && (
              <div className="urgent-notice" role="alert">
                <strong>{urgentSymptoms(intake.symptoms).join(", ")}</strong>
                <p>{URGENT_NOTICE}</p>
              </div>
            )}
            {severeSymptoms(intake.symptoms).length > 0 && (
              <p className="severe-notice" role="status">{severeNotice(severeSymptoms(intake.symptoms))}</p>
            )}
            {unsureUrgentSymptoms(intake.symptoms).length > 0 && (
              <p className="severe-notice" role="status">{unsureUrgentNotice(unsureUrgentSymptoms(intake.symptoms))}</p>
            )}
            {followUps.length > 0 && (
              <div className="follow-up-notice" role="alert">
                <strong>지난 진료에서 의사가 이렇게 말했어요</strong>
                <ul>
                  {followUps.map((alert, index) => (
                    <li key={index}>“{alert.sentence}” <span>— {alert.reason}</span></li>
                  ))}
                </ul>
                <p>병원에 다시 가거나 전화로 물어보세요.</p>
              </div>
            )}
            {verificationBox}

            <h2 className="section-title">증상 <span className="count">{intake.symptoms.length}</span></h2>
            {intake.symptoms.length === 0 && (
              <p className="empty-result">찾은 증상이 없습니다. 아래에서 직접 추가할 수 있어요.</p>
            )}
            {presentFirst(intake.symptoms).map(([symptom, index]) => (
              <div
                className={`observation${urgentSymptoms([symptom]).length > 0 ? " observation--urgent" : ""}${index === addedIndex ? " observation--added" : ""}`}
                key={index}
                data-index={index}
              >
                {index === addedIndex && (
                  <p className="added-note" role="status">
                    {symptom.source_text === "사용자가 직접 추가" ? "증상을 추가했어요" : "AI 제안에서 추가했어요"}
                  </p>
                )}
                <div className="observation-header">
                  <strong className="observation-name">{symptom.name || "새 증상"}</strong>
                  <span className={`badge badge--${symptom.status}`}>{STATUS_LABEL[symptom.status]}</span>
                  {detailedSite(symptom.body_site) && <span className="badge badge--site">{symptom.body_site}</span>}
                  {symptom.status === "present" && symptom.trend && (
                    <span className={`trend trend--${TREND_BADGE[symptom.trend].tone}`}>{TREND_BADGE[symptom.trend].label}</span>
                  )}
                </div>
                {symptom.status === "present" && (
                  <dl className="facts">
                    <div><dt>시작</dt><dd>{formatOnset(symptom.onset, symptom.onset_date) || "—"}</dd></div>
                    <div><dt>정도</dt><dd>{symptom.severity || "—"}</dd></div>
                    {tracksFrequency(symptom.name) && <div><dt>횟수</dt><dd>{symptom.frequency || "—"}</dd></div>}
                    {(symptom.details?.length ?? 0) > 0 && <div><dt>특징</dt><dd>{symptom.details!.join(", ")}</dd></div>}
                  </dl>
                )}
                {/* Details stay folded until the patient wants to correct them; a hand-added symptom, or an unnamed one added from
                    the AI (named with the patient's own words for now), opens ready to name. */}
                <details className="observation-edit" open={index === editingIndex || undefined}>
                <summary>
                  <span className="source-text">
                    {symptom.source_text === "사용자가 직접 추가" ? "직접 추가한 증상" : `“${sourcePhrase(transcript, symptom.source_text)}”`}
                  </span>
                  <span className="observation-edit__toggle"><ActionIcon name="edit" size={16} />고치기</span>
                </summary>
                <div className="observation-fields">
                <label>
                  증상
                  <input
                    value={symptom.name}
                    list="supported-symptoms"
                    placeholder="증상 이름"
                    onChange={(event) => updateSymptom(index, { name: event.target.value })}
                  />
                </label>
                {asksSite(symptom.name, symptom.body_site) && (
                  <label>
                    부위
                    <input
                      value={symptom.body_site ?? ""}
                      placeholder="확인되지 않음"
                      onChange={(event) => updateSymptom(index, { body_site: event.target.value || null })}
                    />
                  </label>
                )}
                <label>
                  상태
                  <select
                    value={symptom.status}
                    onChange={(event) => updateSymptom(index, {
                      status: event.target.value as SymptomObservation["status"],
                    })}
                  >
                    <option value="present">있음</option>
                    <option value="absent">없음</option>
                    <option value="uncertain">확실하지 않음</option>
                  </select>
                </label>
                <label>
                  시작 시점
                  <input
                    value={symptom.onset ?? ""}
                    placeholder="확인되지 않음"
                    onChange={(event) => updateSymptom(index, { onset: event.target.value || null, onset_date: null })}
                  />
                  {symptom.onset_date && (
                    <span className="onset-date">{formatOnset(symptom.onset, symptom.onset_date)}</span>
                  )}
                </label>
                <label>
                  정도
                  <input
                    value={symptom.severity ?? ""}
                    placeholder="확인되지 않음"
                    onChange={(event) => updateSymptom(index, { severity: event.target.value || null })}
                  />
                </label>
                {tracksFrequency(symptom.name) && (
                  <label>
                    횟수
                    <input
                      value={symptom.frequency ?? ""}
                      placeholder="확인되지 않음"
                      onChange={(event) => updateSymptom(index, { frequency: event.target.value || null })}
                    />
                  </label>
                )}
                {symptom.status === "present" && (
                  <label>
                    특징
                    <input
                      // Split only when leaving the box: splitting on each key ate the comma and space just typed.
                      key={symptom.details?.join(", ") ?? ""}
                      defaultValue={symptom.details?.join(", ") ?? ""}
                      placeholder="예: 누우면 심해짐, 왼팔까지 퍼짐"
                      onBlur={(event) => {
                        const details = event.target.value.split(",").map((part) => part.trim()).filter(Boolean);
                        updateSymptom(index, { details: details.length > 0 ? details : undefined });
                      }}
                    />
                  </label>
                )}
                {symptom.status === "present" && (
                  <label>
                    이전보다 변화
                    <select
                      value={symptom.trend ?? ""}
                      onChange={(event) => updateSymptom(index, {
                        trend: (event.target.value || null) as SymptomObservation["trend"],
                      })}
                    >
                      <option value="">확인되지 않음</option>
                      <option value="improving">호전 중</option>
                      <option value="worsening">악화 중</option>
                      <option value="unchanged">변화 없음</option>
                    </select>
                  </label>
                )}
                {index === editingIndex && (
                  <button type="button" disabled={!symptom.name.trim()} onClick={() => finishSymptom(index)}>
                    {symptom.name.trim() ? "이 증상으로 추가하기" : "증상 이름을 먼저 적어 주세요"}
                  </button>
                )}
                <button className="button--delete" type="button" onClick={() => removeSymptom(index)}>
                  이 증상 삭제
                </button>
                </div>
                </details>
              </div>
            ))}
            <datalist id="supported-symptoms">
              {SUPPORTED_SYMPTOMS.map((name) => <option key={name} value={name} />)}
            </datalist>
            <button className="add-button" type="button" onClick={addSymptom}>
              <ActionIcon name="plus" size={20} />
              증상 직접 추가
            </button>

            <div className="ai-status" aria-live="polite">
              {aiState?.kind === "loading" && <p>{AI_MESSAGES.loading}</p>}
              {aiState?.kind === "running" && <p>{AI_MESSAGES.running}</p>}
              {aiState?.kind === "done" && aiState.found.every((part) => part.known) && <p>{AI_MESSAGES.none}</p>}
              {aiState?.kind === "unavailable" && <p className="ai-status__warn">{AI_MESSAGES.unavailable}</p>}
              {aiState?.kind === "done" && aiState.readUpTo !== null && (
                <p className="ai-status__warn">{AI_MESSAGES.truncated(aiState.readUpTo)}</p>
              )}
            </div>
            {outsideFound.length > 0 && (
              <section className="panel panel--ai" aria-label="AI가 찾은 다른 증상">
                <h2 className="panel__title"><ActionIcon name="sparkles" size={20} />AI가 찾은 다른 증상</h2>
                <p className="panel__hint">맞으면 추가해 주세요.</p>
                <ul className="suggestions">
                  {outsideFound.map((part) => (
                    <li key={`${part.start}-${part.end}`}>
                      {/* No name the app can stand behind ("소변 색이 빨개요" is not decided as 혈뇨): the patient's words
                          are kept as they are, and the patient names it. */}
                      {part.name === "기타" ? (
                        <div>
                          <strong>
                            추가로 확인할 표현: “{part.text}”
                            <span className={`badge badge--${part.status}`}>{STATUS_LABEL[part.status]}</span>
                          </strong>
                          <span className="source-text">증상 이름: 사용자가 직접 입력 또는 수정</span>
                        </div>
                      ) : (
                        <div>
                          <strong>
                            {part.name.replace("/", " · ")}
                            <span className={`badge badge--${part.status}`}>{STATUS_LABEL[part.status]}</span>
                          </strong>
                          <span className="source-text">“{part.text}”</span>
                        </div>
                      )}
                      <button className="chip-button" type="button" onClick={() => addOutsideSymptom(part)}>
                        <ActionIcon name="plus" size={18} />추가
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {unexplainedFragments.length > 0 && (
              <div className="review-warning" role="alert">
                <strong>자동으로 정리하지 못한 표현</strong>
                {unexplainedFragments.map((fragment, index) => (
                  <p key={`${fragment}-${index}`}>“{fragment}”</p>
                ))}
                <p>필요하면 위 ‘증상 직접 추가’로 넣어 주세요.</p>
              </div>
            )}

            {followUpQuestions(intake.symptoms).filter((question) => !skippedQuestions.has(question.key)).length
              + medicineQuestions.length > 0 && (
              <section className="panel" aria-label="추가 질문">
                <h2 className="panel__title">더 알려 주시면 좋아요</h2>
                {[
                  ...followUpQuestions(intake.symptoms)
                    .filter((question) => !skippedQuestions.has(question.key))
                    .map((question) => ({
                      key: question.key,
                      question: question.question,
                      placeholder: question.field === "onset" ? "예: 어제부터, 3일 전부터" : "직접 입력",
                      choices: question.choices,
                      apply: (answer: string) => void answerFollowUp(question, answer),
                    })),
                  ...medicineQuestions,
                ].map((item, position, all) => ({ ...item, hidden: !showAllQuestions && position >= 2, more: all.length - 2 }))
                  .map(({ key, question, placeholder, choices, apply, hidden, more }, position) => hidden ? (
                  position === 2 && (
                    <button className="button--secondary fold-button" type="button" key="more" onClick={() => setShowAllQuestions(true)}>
                      질문 {more}개 더 보기
                    </button>
                  )
                ) : (
                  <div className="follow-up-item" key={key}>
                    <div className="follow-up-item__head">
                      <p>{question}</p>
                      <button
                        className="text-button"
                        type="button"
                        onClick={() => setSkippedQuestions((current) => new Set(current).add(key))}
                      >
                        건너뛰기
                      </button>
                    </div>
                    {choices && (
                      <div className="follow-up-choices">
                        {choices.map((choice) => (
                          <button className="chip-button" type="button" key={choice} onClick={() => apply(choice)}>
                            {choice}
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="follow-up-answer">
                      <input
                        value={answerDrafts[key] ?? ""}
                        placeholder={placeholder}
                        aria-label={question}
                        onChange={(event) => setAnswerDrafts((current) => ({ ...current, [key]: event.target.value }))}
                      />
                      <button className="chip-button" type="button" onClick={() => apply(answerDrafts[key] ?? "")}>
                        입력
                      </button>
                    </div>
                  </div>
                ))}
                {showAllQuestions && followUpQuestions(intake.symptoms).filter((question) => !skippedQuestions.has(question.key)).length
                  + medicineQuestions.length > 2 && (
                  <button className="button--secondary fold-button" type="button" onClick={() => setShowAllQuestions(false)}>
                    질문 접기
                  </button>
                )}
              </section>
            )}

            {/* Folded by default (most visits say none); folded, it still shows what was said. Opened and closed by
                visible buttons, not a bare summary line (2026-11-11 user feedback: "눌러서 추가" was not seen as a button). */}
            <section className="panel intake-lists" aria-label="약·알레르기·과거력">
              <h2 className="panel__title">약 · 알레르기 · 과거력</h2>
              {listsOpen ? (
                <>
                <label>
                  복용약
                  <input
                    value={listDrafts.medications}
                    placeholder="없으면 비워 두세요 (쉼표로 구분)"
                    onChange={(event) => updateListDraft("medications", event.target.value)}
                  />
                </label>
                <label>
                  알레르기
                  <input
                    value={listDrafts.allergies}
                    placeholder="없으면 비워 두세요 (쉼표로 구분)"
                    onChange={(event) => updateListDraft("allergies", event.target.value)}
                  />
                </label>
                <label>
                  과거력 (앓고 있는 병, 수술)
                  <input
                    value={listDrafts.medical_history}
                    placeholder="없으면 비워 두세요 (쉼표로 구분)"
                    onChange={(event) => updateListDraft("medical_history", event.target.value)}
                  />
                </label>
                  <button className="button--secondary fold-button" type="button" onClick={() => setListsOpen(false)}>
                    닫기
                  </button>
                </>
              ) : (
                <>
                  <p className="panel__hint">{[["복용약", listDrafts.medications], ["알레르기", listDrafts.allergies], ["과거력", listDrafts.medical_history]]
                .filter(([, value]) => value.trim()).map(([label, value]) => `${label}: ${value}`).join(" · ") || "말한 것 없음"}</p>
                  <button className="button--secondary fold-button" type="button" onClick={() => setListsOpen(true)}>
                    약 · 알레르기 · 과거력 입력하기
                  </button>
                </>
              )}
            </section>
            {profileText(intake.profile) && (
              <div className="others-review">
                <strong>말에서 찾은 기본 정보</strong>
                <p>{profileText(intake.profile)} · 저장하면 기본 정보에 반영됩니다.</p>
                <button
                  className="text-button"
                  type="button"
                  onClick={() => setIntake((current) => current && { ...current, profile: {} })}
                >
                  반영하지 않기
                </button>
              </div>
            )}
            {intake.others_symptoms.length > 0 && (
              <div className="others-review">
                <strong>다른 사람에 대한 내용</strong>
                <p>환자 본인의 증상이 아니어서 따로 모았습니다. 본인 증상이면 옮겨 주세요.</p>
                {intake.others_symptoms.map((item, index) => (
                  <div className="others-item" key={`${item.person}-${item.symptom}-${index}`}>
                    <span>{item.person}: {item.symptom} (“{item.source_text}”)</span>
                    <button className="chip-button" type="button" onClick={() => moveOtherToPatient(index)}>
                      본인 증상으로
                    </button>
                    <button className="text-button text-button--danger" type="button" onClick={() => removeOther(index)}>
                      삭제
                    </button>
                  </div>
                ))}
              </div>
            )}
            {turboChecking && <p className="record-message">정밀 인식으로 한 번 더 확인하고 있어요. 그동안 내용을 고칠 수 있습니다.</p>}
            {confirmed && <p className="confirmed">확인한 내용을 이 휴대폰에 저장했습니다.</p>}
            <div className="sticky-actions">
              {confirmed ? (
                <div className="button-row">
                  <button type="button" onClick={() => go("summary")}>진료 전 요약 보기</button>
                  <button className="button--secondary" type="button" onClick={() => go("home")}>처음으로</button>
                </div>
              ) : (
                <button type="button" onClick={() => void confirmAndSave()} disabled={savingRecord || !currentRecordGroupId || turboChecking}>
                  {savingRecord ? "저장 중…" : turboChecking ? "정밀 인식 확인 중…" : verification?.changes.length ? "위 정밀 인식 결과를 먼저 확인해 주세요" : "확인하고 저장"}
                </button>
              )}
            </div>
          </section>
        )}
        {recordMessage && <p className="record-message">{recordMessage}</p>}
        {view === "summary" && (
        <>
        <section className="visit-summary" aria-label="진료 전 요약">
          <p className="lead">확인한 기록을 진료 때 보여 주기 좋게 정리했어요.</p>
          {!visitSummary ? (
            <p className="empty-result">요약할 기록이 없습니다.</p>
          ) : (
            <div className="visit-summary-card">
              <p className="summary-meta">
                <span className="summary-meta__label">기록 기간</span>
                <span>
                  {summaryDate.format(new Date(visitSummary.firstRecordedAt))}
                  {" ~ "}
                  {summaryDate.format(new Date(visitSummary.lastRecordedAt))}
                </span>
              </p>
              {visitSummary.profile && (
                <ChipBlock title="기본 정보" kind="profile" items={visitSummary.profile.split(" / ")} />
              )}
              {visitSummary.urgentSymptoms.length > 0 && (
                <div className="urgent-notice" role="alert">
                  <strong>{visitSummary.urgentSymptoms.join(", ")}</strong>
                  <p>{URGENT_NOTICE}</p>
                </div>
              )}
              {visitSummary.severeSymptoms.length > 0 && (
                <p className="severe-notice" role="status">{severeNotice(visitSummary.severeSymptoms)}</p>
              )}
              {visitSummary.unsureUrgentSymptoms.length > 0 && (
                <p className="severe-notice" role="status">{unsureUrgentNotice(visitSummary.unsureUrgentSymptoms)}</p>
              )}
              <div className="visit-summary-symptoms">
                <strong>지금 있는 증상</strong>
                {summaryActive.length === 0 && (
                  <p className="empty-result">지금 있는 증상이 없습니다.</p>
                )}
                <ul className="symptom-list symptom-list--folded">
                  {summaryTop.map(summaryRow)}
                </ul>
                {summaryRest.length > 0 && (
                  <details className="summary-more">
                    <summary>나머지 증상 {summaryRest.length}개 더 보기</summary>
                    <ul className="symptom-list symptom-list--folded">{summaryRest.map(summaryRow)}</ul>
                  </details>
                )}
                {visitSummary.symptoms.some((symptom) => symptom.status === "resolved") && (
                  <>
                    <strong className="resolved-title">사라진 증상</strong>
                    <ul className="resolved-list">
                      {visitSummary.symptoms.filter((symptom) => symptom.status === "resolved").map((symptom) => (
                        <li key={`resolved-${symptom.id}`} className={wasUrgent(symptom) ? "resolved-list__urgent" : undefined}>
                          <span className="resolved-list__name">{symptom.name}</span>
                          {wasUrgent(symptom) && <span className="badge badge--urgent">위험 증상</span>}
                          <span>
                            {episodePeriod(symptom)}
                            {symptom.peakSeverity && ` · 최고 ${symptom.peakSeverity}`}
                            {tracksFrequency(symptom.name) && symptom.frequencies.length > 0 && ` · ${symptom.frequencies.join(", ")}`}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </div>
              <div className="info-grid">
                <ChipBlock title="알레르기" kind="allergy" items={visitSummary.allergies} />
                <ChipBlock title="기록 기간 중 복용약" kind="medication" items={visitSummary.medications} />
                <ChipBlock title="과거력" kind="history" items={visitSummary.medicalHistory} />
                {visitSummary.uncertainSymptoms.length > 0 && (
                  <ChipBlock title="있는지 확실하지 않다고 한 증상" kind="uncertain" items={visitSummary.uncertainSymptoms} />
                )}
                {visitSummary.othersSymptoms.length > 0 && (
                  <ChipBlock title="주변 사람에 대해 말한 내용" kind="others" items={visitSummary.othersSymptoms} />
                )}
              </div>
              <p className="summary-notice">사용자가 확인한 기록의 요약이며 진단 결과가 아닙니다.</p>
              <div className="summary-actions" aria-label="요약 보내기">
                <button className="button--secondary action-tile" type="button" onClick={() => void copyVisitSummary()}>
                  <ActionIcon name="copy" />
                  <span className="action-tile__label">요약 복사</span>
                  <span className="action-tile__hint">문자·메모에 붙여넣기</span>
                </button>
                <button className="button--secondary action-tile" type="button" onClick={printVisitSummary}>
                  <ActionIcon name="pdf" />
                  <span className="action-tile__label">PDF로 저장</span>
                  <span className="action-tile__hint">파일·인쇄</span>
                </button>
                <button className="button--secondary action-tile" type="button" onClick={() => void toggleVisitSummaryQr()}>
                  <ActionIcon name="qr" />
                  <span className="action-tile__label">{summaryQrCode ? "QR 숨기기" : "QR 만들기"}</span>
                  <span className="action-tile__hint">의사 카메라로 읽기</span>
                </button>
              </div>
              {summaryQrCode && (
                <div className="summary-qr">
                  <img src={summaryQrCode} alt="진료 전 증상 요약 QR 코드 (암호화됨)" />
                  <p>의사에게 이 번호를 불러 주세요</p>
                  <p className="summary-qr__number">{summaryQrNumber}</p>
                  <p>QR은 암호화되어 있어 이 번호가 있어야 열립니다. 번호는 QR을 만들 때마다 바뀌고 어디에도 저장되지 않습니다.</p>
                </div>
              )}
              {summaryMessage && <p className="confirmed summary-feedback">{summaryMessage}</p>}
            </div>
          )}
        </section>
        <div className="next-actions">
          <button type="button" onClick={startNewEntry}>새 증상 기록하기</button>
          <button className="button--secondary" type="button" onClick={() => go("history")}>지난 기록 보기</button>
        </div>
        </>
        )}
        {view === "trends" && (
        <>
        {historySwitch}
        {!shownHistory ? (
          <p className="empty-result">아직 저장된 기록이 없습니다.</p>
        ) : (
          <>
            {/* One line however many symptoms pile up; the phone's own list opens on tap. */}
            <div className="symptom-picker">
              <label htmlFor="symptom-history">볼 증상</label>
              <select
                id="symptom-history"
                value={shownHistory.name}
                onChange={(event) => setSelectedHistory(event.target.value)}
              >
                {([["지금 있는 증상", true], ["사라진 증상", false]] as const).map(([label, ongoing]) => {
                  const histories = symptomHistories.filter((history) => isOngoing(history) === ongoing);
                  return histories.length > 0 && (
                    <optgroup key={label} label={label}>
                      {histories.map((history) => (
                        <option key={history.name} value={history.name}>{history.name}</option>
                      ))}
                    </optgroup>
                  );
                })}
              </select>
            </div>
            <section className="symptom-history" aria-label={`${shownHistory.name} 기록 변화`}>
              <div className="symptom-history__head">
                <h3>{shownHistory.name}</h3>
                {shownHistory.overall && (
                  <span className={`trend trend--${shownHistory.overall.tone}`}>
                    {TONE_MARK[shownHistory.overall.tone]} {shownHistory.overall.label}
                  </span>
                )}
              </div>
              {shownHistory.overall ? (
                <div className="then-now">
                  <div>
                    <span>처음 · {shortDate.format(new Date(shownKnown[0].createdAt))}</span>
                    <strong>{pointValue(shownKnown[0])}</strong>
                  </div>
                  <span className="then-now__arrow" aria-hidden="true">→</span>
                  <div>
                    <span>최근 · {shortDate.format(new Date(shownKnown[shownKnown.length - 1].createdAt))}</span>
                    <strong>{pointValue(shownKnown[shownKnown.length - 1])}</strong>
                  </div>
                </div>
              ) : (
                <p className="empty-result">기록이 한 번뿐이라 아직 비교할 수 없어요. 다음에 또 기록하면 여기서 변화를 볼 수 있어요.</p>
              )}
              <ol className="history-points" aria-label="기록한 순서">
                {shownHistory.points.map((point, index) => (
                  <li key={`${point.createdAt}-${index}`}>
                    <time dateTime={point.createdAt}>{pointDate.format(new Date(point.createdAt))}</time>
                    <span className={`trend trend--${point.tone}`}>
                      {TONE_MARK[point.tone]} {CHANGE_LABEL[point.change] ?? point.change}
                    </span>
                    <strong className="history-points__value">{pointValue(point)}</strong>
                    {point.level !== null && (
                      <span className="history-points__bar" aria-hidden="true">
                        <i style={{ width: `${Math.max(4, Math.round(point.level * 100))}%` }} />
                      </span>
                    )}
                  </li>
                ))}
              </ol>
            </section>
          </>
        )}
        </>
        )}

        {view === "history" && (
        <>
        {historySwitch}
        <section className="calendar" aria-label="증상 기록 달력">
          <div className="calendar__head">
            <button className="icon-button" type="button" onClick={() => moveMonth(-1)} aria-label="이전 달"><ActionIcon name="back" size={22} /></button>
            <h2>{shownMonth.getFullYear()}년 {shownMonth.getMonth() + 1}월</h2>
            <button className="icon-button" type="button" onClick={() => moveMonth(1)} aria-label="다음 달"><ActionIcon name="next" size={22} /></button>
          </div>
          <div className="calendar__grid">
            {["일", "월", "화", "수", "목", "금", "토"].map((weekday) => (
              <span className="calendar__weekday" key={weekday}>{weekday}</span>
            ))}
            {calendarCells.map((cell, index) => cell ? (
              <button
                key={cell.key}
                type="button"
                className={`calendar__day${cell.inEpisode ? " calendar__day--episode" : ""}${cell.key === shownDay ? " calendar__day--selected" : ""}${cell.key === todayKey ? " calendar__day--today" : ""}`}
                aria-current={cell.key === todayKey ? "date" : undefined}
                onClick={() => setSelectedDay(cell.key)}
                aria-pressed={cell.key === shownDay}
                aria-label={`${cell.day}일${cell.tone ? `, 기록 있음 (${TONE_LABEL[cell.tone]})` : ""}`}
              >
                {cell.day}
                {cell.tone && <span className={`calendar__dot calendar__dot--${cell.tone}`} />}
              </button>
            ) : <span key={`pad-${index}`} />)}
          </div>
          <p className="calendar__legend">
            <span><i className="calendar__dot calendar__dot--worse" />악화</span>
            <span><i className="calendar__dot calendar__dot--new" />새 증상</span>
            <span><i className="calendar__dot calendar__dot--same" />비슷함</span>
            <span><i className="calendar__dot calendar__dot--better" />호전</span>
            <span><i className="calendar__swatch" />증상 기간</span>
          </p>
          {symptomEpisodes.length > 0 && (
            // folded: 18 lines pushed the day's records far down (2026-12-05 user request)
            <details className="summary-more episode-fold">
              <summary>
                증상 기간 보기 · 진행 중 {symptomEpisodes.filter((episode) => episode.status === "active").length}개
                {symptomEpisodes.some((episode) => episode.status !== "active") && ` · 끝남 ${symptomEpisodes.filter((episode) => episode.status !== "active").length}개`}
              </summary>
            <ul className="episode-lines">
              {[...symptomEpisodes].sort((a, b) => Number(a.status !== "active") - Number(b.status !== "active")).map((episode) => (
                <li key={episode.id}>
                  <strong>{episode.name}</strong>
                  <span className={`episode-status episode-status--${episode.status}`}>
                    {episode.status === "active" ? "진행 중" : "종료됨"}
                  </span>
                  <span>
                    {episodePeriod(episode)}
                    {episode.peakSeverity && ` · 최고 ${episode.peakSeverity}`}
                  </span>
                </li>
              ))}
            </ul>
            </details>
          )}
        </section>
        <section className="timeline" aria-label="선택한 날의 기록">
          <h2>{shownDay ? `${Number(shownDay.slice(5, 7))}월 ${Number(shownDay.slice(8))}일 기록` : "기록"}</h2>
          {shownDayEntries.length === 0 ? (
            <p className="empty-result">
              {timeline.length === 0 ? "아직 저장된 기록이 없습니다." : "이 날은 기록이 없습니다. 점이 찍힌 날을 눌러 보세요."}
            </p>
          ) : shownDayEntries.map((entry) => (
            <article className="timeline-entry" key={entry.id}>
              <time dateTime={entry.createdAt}>
                {new Intl.DateTimeFormat("ko-KR", { timeStyle: "short" }).format(new Date(entry.createdAt))}
              </time>
              {entry.symptoms.length === 0 ? (
                <p>확인된 증상이 없습니다.</p>
              ) : (
                // one line each, unknown parts left out: a day's ten cards filled several screens (2026-12-05 user request)
                <ul className="symptom-list symptom-list--folded">
                  {presentFirst(entry.symptoms).map(([symptom, index]) => (
                    <li key={`${entry.id}-${symptom.name}-${index}`} className="symptom-row">
                      <div className="symptom-row__head">
                        <strong>{symptom.name}</strong>
                        <span className={`trend trend--${symptom.tone}`}>
                          {TONE_MARK[symptom.tone]} {CHANGE_LABEL[symptom.change] ?? symptom.change}
                        </span>
                        {symptom.status === "present" && (
                          <span className="symptom-row__brief">
                            {[detailedSite(symptom.body_site) && symptom.body_site, formatOnset(symptom.onset, symptom.onset_date, entry.createdAt),
                              symptom.severity, tracksFrequency(symptom.name) && symptom.frequency].filter(Boolean).join(" · ")}
                          </span>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          ))}
        </section>
        <details className="history">
          <summary>저장된 기록 관리·백업 ({visibleRecords.length}개)</summary>
          <p className="muted">기록은 이 휴대폰에만 보관됩니다.</p>
          <div className="backup-actions">
            <button className="button--secondary" type="button" onClick={exportBackup}>
              전체 기록 백업 파일로 내보내기
            </button>
            <label className="button--secondary backup-import">
              백업 파일 가져오기
              <input
                type="file"
                accept="application/json,.json"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  event.target.value = "";
                  if (file) void importBackup(file);
                }}
              />
            </label>
          </div>
          <p className="backup-note">다른 브라우저나 기기로 옮길 때 사용하세요. 백업 파일은 서버로 전송되지 않습니다.</p>
          {backupMessage && <p className="record-message">{backupMessage}</p>}
          {visibleRecords.length === 0 ? (
            <p className="empty-result">아직 저장된 기록이 없습니다.</p>
          ) : visibleRecords.map((record) => (
            <article className="record" key={record.id}>
              <time dateTime={record.createdAt}>
                {new Intl.DateTimeFormat("ko-KR", {
                  dateStyle: "medium",
                  timeStyle: "short",
                }).format(new Date(record.createdAt))}
              </time>
              <p>{record.transcript}</p>
              <div className="record-symptoms">
                <strong>증상</strong>
                {record.intake.symptoms.length === 0 ? (
                  <p>확인되지 않음</p>
                ) : (
                  <ul>
                    {presentFirst(record.intake.symptoms).map(([symptom, index]) => (
                      <li key={`${record.id}-${symptom.name}-${index}`}>
                        <strong>{symptom.name}</strong>
                        {` · ${symptom.status === "present" ? "있음" : symptom.status === "absent" ? "없음" : "확실하지 않음"}`}
                        {detailedSite(symptom.body_site) && ` · 부위: ${symptom.body_site}`}
                        {symptom.status === "present" && ` · 시작: ${formatOnset(symptom.onset, symptom.onset_date, record.createdAt) || "확인되지 않음"}`}
                        {symptom.status === "present" && ` · 정도: ${symptom.severity || "확인되지 않음"}`}
                        {symptom.status === "present" && symptom.trend && ` · 변화: ${symptom.trend === "improving" ? "호전 중" : symptom.trend === "worsening" ? "악화 중" : "변화 없음"}`}
                        {tracksFrequency(symptom.name) && symptom.status === "present" && symptom.frequency && ` · 횟수: ${symptom.frequency}`}
                        {symptom.status === "present" && (symptom.details?.length ?? 0) > 0 && ` · 특징: ${symptom.details!.join(", ")}`}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <p><strong>복용약:</strong> {record.intake.medications.join(", ") || "확인되지 않음"}</p>
              <p><strong>알레르기:</strong> {record.intake.allergies.join(", ") || "확인되지 않음"}</p>
              <p><strong>과거력:</strong> {record.intake.medical_history?.join(", ") || "확인되지 않음"}</p>
              {(record.intake.others_symptoms?.length ?? 0) > 0 && (
                <p>
                  <strong>주변 사람:</strong>{" "}
                  {record.intake.others_symptoms!.map((item) => `${item.person} ${item.symptom}`).join(", ")}
                </p>
              )}
              <button className="button--delete" type="button" onClick={() => void removeRecord(record.id)}>
                이 기록 삭제
              </button>
            </article>
          ))}
        </details>
        </>
        )}
        {view === "home" && (
          <p className="privacy-note">
            음성은 이 휴대폰 안에서 글자로 바꾸고, 확인한 기록도 이 휴대폰에만 저장합니다. 서버로 보내지 않습니다.
          </p>
        )}
      </section>
    </main>
  );
}
