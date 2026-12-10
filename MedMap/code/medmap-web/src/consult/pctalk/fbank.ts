// 출처: 팀원 김민우(minu2246/MedMap, apps/web/src/visit, 커밋 ee7e236, 2026-12-09) — 진료 대화 PC판 화자 분리. 내용 수정 없이 가져옴(경로 한 줄만 이 폴더 깊이에 맞춤).
// Kaldi-style 80-bin log mel filterbank of 16 kHz audio, the input of the voice model (voiceModel.ts). Matches the
// settings sherpa-onnx uses for speaker embeddings (kaldi-native-fbank: 25 ms frames every 10 ms, no dither, edges
// snipped, Povey window, pre-emphasis 0.97, mel bins from 20 Hz to 7600 Hz), then the mean of each bin over the
// clip is taken away (the model's "global-mean").

const SAMPLE_RATE = 16_000;
const FRAME = 400;
const SHIFT = 160;
const FFT = 512;
const BINS = 80;

const WINDOW = Float64Array.from({ length: FRAME }, (_, i) => (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (FRAME - 1))) ** 0.85);

const mel = (hz: number) => 1127 * Math.log(1 + hz / 700);

// Triangles on the mel scale over the 256 spectrum points below Nyquist: [first point, weights].
const MEL_BANKS: Array<[number, Float64Array]> = (() => {
  const low = mel(20);
  const high = mel(SAMPLE_RATE / 2 - 400);
  const delta = (high - low) / (BINS + 1);
  const banks: Array<[number, Float64Array]> = [];
  for (let bin = 0; bin < BINS; bin++) {
    const [left, center, right] = [low + bin * delta, low + (bin + 1) * delta, low + (bin + 2) * delta];
    const weights: number[] = [];
    let first = -1;
    for (let k = 0; k < FFT / 2; k++) {
      const m = mel((k * SAMPLE_RATE) / FFT);
      if (m <= left || m >= right) continue;
      if (first < 0) first = k;
      while (weights.length < k - first) weights.push(0);
      weights.push(m <= center ? (m - left) / (center - left) : (right - m) / (right - center));
    }
    banks.push([first, Float64Array.from(weights)]);
  }
  return banks;
})();

// In-place radix-2 FFT.
function fft(re: Float64Array, im: Float64Array) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let size = 2; size <= n; size <<= 1) {
    const angle = (-2 * Math.PI) / size;
    for (let start = 0; start < n; start += size) {
      for (let k = 0; k < size / 2; k++) {
        const [c, s] = [Math.cos(angle * k), Math.sin(angle * k)];
        const [a, b] = [start + k, start + k + size / 2];
        const tr = re[b] * c - im[b] * s;
        const ti = re[b] * s + im[b] * c;
        re[b] = re[a] - tr;
        im[b] = im[a] - ti;
        re[a] += tr;
        im[a] += ti;
      }
    }
  }
}

/** Frames × 80 features, row by row, with each bin's mean over the clip taken away. */
export function fbank(samples: Float32Array): { data: Float32Array; frames: number } {
  const frames = samples.length < FRAME ? 0 : 1 + Math.floor((samples.length - FRAME) / SHIFT);
  const data = new Float32Array(frames * BINS);
  const re = new Float64Array(FFT);
  const im = new Float64Array(FFT);
  for (let f = 0; f < frames; f++) {
    re.fill(0);
    im.fill(0);
    let mean = 0;
    for (let i = 0; i < FRAME; i++) mean += samples[f * SHIFT + i];
    mean /= FRAME;
    for (let i = 0; i < FRAME; i++) re[i] = samples[f * SHIFT + i] - mean;
    for (let i = FRAME - 1; i > 0; i--) re[i] -= 0.97 * re[i - 1];
    re[0] -= 0.97 * re[0];
    for (let i = 0; i < FRAME; i++) re[i] *= WINDOW[i];
    fft(re, im);
    for (let bin = 0; bin < BINS; bin++) {
      const [first, weights] = MEL_BANKS[bin];
      let energy = 0;
      for (let k = 0; k < weights.length; k++) energy += weights[k] * (re[first + k] ** 2 + im[first + k] ** 2);
      data[f * BINS + bin] = Math.log(Math.max(energy, 1.1920929e-7));
    }
  }
  for (let bin = 0; bin < BINS; bin++) {
    let mean = 0;
    for (let f = 0; f < frames; f++) mean += data[f * BINS + bin];
    mean /= frames || 1;
    for (let f = 0; f < frames; f++) data[f * BINS + bin] -= mean;
  }
  return { data, frames };
}
