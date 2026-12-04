// Speech finder for the 진료 대화 final pass (2026-12-04): Silero VAD v4 (MIT, the silero_vad.onnx sherpa-onnx
// publishes), copied to public/models/vad.onnx (not in Git). The loudness splitter threw away about half of what a
// doctor said from a few steps away (7 role-play recordings: 77.7% of speech found, Silero 98.4%).
import * as ort from "onnxruntime-web/wasm";
import { speechSegments } from "./conversation";

const WINDOW = 512; // 32 ms at 16 kHz, what the model takes

export type Vad = (samples: Float32Array) => Promise<Array<[number, number]>>;

/** Speech probability per 512-sample window over the whole recording. */
export async function createVad(model: Uint8Array): Promise<Vad> {
  const session = await ort.InferenceSession.create(model);
  return async (samples) => {
    let h: ort.Tensor = new ort.Tensor("float32", new Float32Array(128), [2, 1, 64]);
    let c: ort.Tensor = new ort.Tensor("float32", new Float32Array(128), [2, 1, 64]);
    const probs: number[] = [];
    for (let at = 0; at + WINDOW <= samples.length; at += WINDOW) {
      const x = new ort.Tensor("float32", samples.slice(at, at + WINDOW), [1, WINDOW]);
      const out = await session.run({ x, h, c });
      probs.push((out.prob.data as Float32Array)[0]);
      h = out.new_h;
      c = out.new_c;
    }
    return speechSegments(probs, WINDOW, samples.length);
  };
}

let loading: Promise<Vad | null> | null = null;

/** Loaded once; null when the file is not in this build (the screen then keeps the live utterances). */
export function loadVad(): Promise<Vad | null> {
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
