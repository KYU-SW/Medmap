// 출처: 팀원 김민우(minu2246/MedMap, apps/web/src/visit, 커밋 ee7e236, 2026-12-09) — 진료 대화 PC판 화자 분리. 내용 수정 없이 가져옴(경로 한 줄만 이 폴더 깊이에 맞춤).
// The voice model: 512 numbers describing who is speaking, so the patient's voice can be told from the doctor's
// (conversation.ts). 3D-Speaker ERes2Net base (license still to confirm), the ONNX file sherpa-onnx publishes, copied to
// public/models/voice.onnx (not in Git). Runs on the phone with onnxruntime-web like the span model.
import * as ort from "onnxruntime-web/wasm";
import { fbank } from "./fbank.ts";

ort.env.wasm.numThreads = 1;

/** urgent: ahead of the others waiting (the live captions need each piece's voice soon, its windows can wait). */
export type VoiceModel = (samples: Float32Array, urgent?: boolean) => Promise<Float32Array | null>;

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

const WORKERS = 2;
let loading: Promise<VoiceModel | null> | null = null;

/** Loaded once; null when the file is not in this build or would not load. */
export function loadVoiceModel(): Promise<VoiceModel | null> {
  loading ??= (async () => {
    try {
      const response = await fetch("models/voice.onnx");
      if (!response.ok) return null;
      const [{ default: wasm }, { default: mjs }] = await Promise.all([
        import("../../../node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm?url"),
        import("../../../node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.mjs?url"),
      ]);
      ort.env.wasm.wasmPaths = { wasm, mjs }; // vad.ts runs on the page with the same files
      // In workers, so their runs never hold up the page (and the audio it passes on) — see voiceWorker.ts. Two of
      // them, one request each at a time, urgent ones first (2026-12-05 phone: with one, the 1.5 s windows fell about
      // 40 s behind by the end of a talk, and the live speakers of the last minute waited for them).
      const workers = Array.from({ length: WORKERS }, () => new Worker(new URL("./voiceWorker.ts", import.meta.url), { type: "module" }));
      const idle = [...workers];
      const waiting = new Map<number, { resolve: (voice: Float32Array | null) => void; reject: (error: Error) => void }>();
      const queues: Array<Array<(worker: Worker) => void>> = [[], []];
      let next = 0;
      const pump = () => {
        while (idle.length > 0) {
          const send = queues[0].shift() ?? queues[1].shift();
          if (!send) return;
          send(idle.pop()!);
        }
      };
      for (const worker of workers) {
        worker.onmessage = ({ data }: MessageEvent<{ id: number; voice?: Float32Array | null; error?: string }>) => {
          const call = waiting.get(data.id)!;
          waiting.delete(data.id);
          if (data.error) call.reject(new Error(data.error));
          else call.resolve(data.voice ?? null);
          idle.push(worker);
          pump();
        };
      }
      const post = (worker: Worker, message: object) => new Promise<Float32Array | null>((resolve, reject) => {
        const id = next++;
        waiting.set(id, { resolve, reject });
        worker.postMessage({ id, ...message });
      });
      const ask = (message: object, urgent = false) => new Promise<Float32Array | null>((resolve, reject) => {
        queues[urgent ? 0 : 1].push((worker) => { post(worker, message).then(resolve, reject); });
        pump();
      });
      const bytes = new Uint8Array(await response.arrayBuffer());
      idle.length = 0;
      await Promise.all(workers.map((worker) => post(worker, { bytes, paths: { wasm, mjs } })));
      idle.push(...workers);
      return (samples, urgent) => ask({ samples }, urgent);
    } catch {
      return null;
    }
  })();
  return loading;
}
