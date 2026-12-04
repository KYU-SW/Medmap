// Speech finder for the 진료 대화 final pass (2026-12-04): Silero VAD v4 (MIT, the silero_vad.onnx sherpa-onnx
// publishes), copied to public/models/vad.onnx (not in Git). The loudness splitter threw away about half of what a
// doctor said from a few steps away (7 role-play recordings: 77.7% of speech found, Silero 98.4%).
// It runs block by block while the visit is recorded, so little is left to do when it ends.
import * as ort from "onnxruntime-web/wasm";
import { speechSegments } from "./conversation";

const WINDOW = 512; // 32 ms at 16 kHz, what the model takes

export type VadStream = {
  /** Feeds the next samples of the recording (any length). */
  push: (samples: Float32Array) => Promise<void>;
  /** Speech pieces [start, end) in samples over everything pushed so far. */
  segments: (total: number) => Array<[number, number]>;
};

export async function createVad(model: Uint8Array): Promise<() => VadStream> {
  const session = await ort.InferenceSession.create(model);
  return () => {
    let h: ort.Tensor = new ort.Tensor("float32", new Float32Array(128), [2, 1, 64]);
    let c: ort.Tensor = new ort.Tensor("float32", new Float32Array(128), [2, 1, 64]);
    const probs: number[] = [];
    let rest = new Float32Array(0);
    let running: Promise<void> = Promise.resolve();
    return {
      push: (samples) => {
        running = running.then(async () => {
          const all = new Float32Array(rest.length + samples.length);
          all.set(rest);
          all.set(samples, rest.length);
          let at = 0;
          for (; at + WINDOW <= all.length; at += WINDOW) {
            const x = new ort.Tensor("float32", all.slice(at, at + WINDOW), [1, WINDOW]);
            const out = await session.run({ x, h, c });
            probs.push((out.prob.data as Float32Array)[0]);
            h = out.new_h;
            c = out.new_c;
          }
          rest = all.slice(at);
        });
        return running;
      },
      segments: (total) => speechSegments(probs, WINDOW, total),
    };
  };
}

let loading: Promise<(() => VadStream) | null> | null = null;

/** Loaded once; null when the file is not in this build (the screen then keeps the live utterances). */
export function loadVad(): Promise<(() => VadStream) | null> {
  loading ??= (async () => {
    try {
      const response = await fetch("models/vad.onnx");
      if (!response.ok) return null;
      return await createVad(new Uint8Array(await response.arrayBuffer()));
    } catch {
      return null;
    }
  })();
  return loading;
}
