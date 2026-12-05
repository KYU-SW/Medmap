// The patient's voice taken from their own 증상 기록 recordings (2026-12-05 user request), so 진료 대화 can skip the
// 6 s sample: at home only the patient speaks, while in the room the doctor may talk over the sample and flip every
// speaker. Only the voice numbers are kept on this phone, never the sound.
import { trimSilence } from "../speechAudio";
import { cosine } from "./conversation";
import { loadVoiceModel } from "./voiceModel";

const KEY = "medmap.homeVoice";
const KEEP = 5; // the latest few: one odd recording (a cold, a noisy room) does not decide alone
const MAX_AGE_DAYS = 60; // a voice changes slowly, but a phone may change hands
const MIN_SPEECH = 3 * 16_000;

type Saved = Array<{ at: string; voice: number[] }>;

function load(): Saved {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "[]") as Saved;
    const oldest = Date.now() - MAX_AGE_DAYS * 86_400_000;
    return saved.filter((item) => Date.parse(item.at) >= oldest);
  } catch {
    return [];
  }
}

/** After a 증상 기록 recording (16 kHz): keep its voice. Skipped when too short or when the voice model is missing. */
export async function rememberVoice(recording: Float32Array): Promise<void> {
  const speech = trimSilence(recording);
  if (speech.length < MIN_SPEECH) return;
  const model = await loadVoiceModel();
  const voice = await model?.(speech).catch(() => null);
  if (!voice) return;
  const saved = [...load(), { at: new Date().toISOString(), voice: Array.from(voice) }].slice(-KEEP);
  localStorage.setItem(KEY, JSON.stringify(saved));
}

/** The kept voices averaged, or null when there is none. Voices far from the rest (someone else used the phone) are
 * left out when there are three or more. */
export function homeVoice(): Float32Array | null {
  const voices = load().map((item) => Float32Array.from(item.voice));
  if (voices.length === 0) return null;
  const mean = (list: Float32Array[]) => list[0].map((_, i) => list.reduce((sum, v) => sum + v[i], 0) / list.length);
  let center = mean(voices);
  if (voices.length >= 3) {
    const close = voices.filter((voice) => cosine(voice, center) >= 0.5);
    if (close.length > 0) center = mean(close);
  }
  return center;
}

export function forgetVoice(): void {
  localStorage.removeItem(KEY);
}
