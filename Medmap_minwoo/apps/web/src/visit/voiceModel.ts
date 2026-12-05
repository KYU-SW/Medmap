// The voice model: 512 numbers describing who is speaking, so the patient's voice can be told from the doctor's
// (conversation.ts). 3D-Speaker ERes2Net base (license still to confirm), the ONNX file sherpa-onnx publishes, copied to
// public/models/voice.onnx (not in Git). Runs on the phone with onnxruntime-web like the span model.
import * as ort from "onnxruntime-web/wasm";
import { fbank } from "./fbank.ts";

ort.env.wasm.numThreads = 1;

export type VoiceModel = (samples: Float32Array) => Promise<Float32Array | null>;

export async function createVoiceModel(model: Uint8Array): Promise<VoiceModel> {
  const session = await ort.InferenceSession.create(model);
  let running: Promise<unknown> = Promise.resolve();
  return (samples) => {
    // One run at a time: an onnxruntime-web session must not run twice at once.
    const result = running.then(async () => {
      const { data, frames } = fbank(samples);
      if (frames < 50) return null; // under half a second
      const output = await session.run({ x: new ort.Tensor("float32", data, [1, frames, 80]) });
      return output.embedding.data as Float32Array;
    });
    running = result.catch(() => undefined);
    return result;
  };
}

let loading: Promise<VoiceModel | null> | null = null;

/** Loaded once; null when the file is not in this build or would not load. */
export function loadVoiceModel(): Promise<VoiceModel | null> {
  loading ??= (async () => {
    try {
      const response = await fetch("models/voice.onnx");
      if (!response.ok) return null;
      const [{ default: wasm }, { default: mjs }] = await Promise.all([
        import("../../node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm?url"),
        import("../../node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.mjs?url"),
      ]);
      ort.env.wasm.wasmPaths = { wasm, mjs }; // vad.ts runs on the page with the same files
      // In a worker, so its runs never hold up the page (and the audio it passes on) — see voiceWorker.ts.
      const worker = new Worker(new URL("./voiceWorker.ts", import.meta.url), { type: "module" });
      const waiting = new Map<number, { resolve: (voice: Float32Array | null) => void; reject: (error: Error) => void }>();
      let next = 0;
      worker.onmessage = ({ data }: MessageEvent<{ id: number; voice?: Float32Array | null; error?: string }>) => {
        const call = waiting.get(data.id)!;
        waiting.delete(data.id);
        if (data.error) call.reject(new Error(data.error));
        else call.resolve(data.voice ?? null);
      };
      const ask = (message: object) => new Promise<Float32Array | null>((resolve, reject) => {
        const id = next++;
        waiting.set(id, { resolve, reject });
        worker.postMessage({ id, ...message });
      });
      await ask({ bytes: new Uint8Array(await response.arrayBuffer()), paths: { wasm, mjs } });
      return (samples) => ask({ samples });
    } catch {
      return null;
    }
  })();
  return loading;
}
