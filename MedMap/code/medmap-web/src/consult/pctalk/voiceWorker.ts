// 출처: 팀원 김민우(minu2246/MedMap, apps/web/src/visit, 커밋 ee7e236, 2026-12-09) — 진료 대화 PC판 화자 분리. 내용 수정 없이 가져옴(경로 한 줄만 이 폴더 깊이에 맞춤).
// Runs the voice model off the page's thread (2026-12-05): on the page, its runs held up the recording's audio on
// the way to the built-in recognizer for up to 19 s, and the recognizer lost the sentences that then came in a burst.
import * as ort from "onnxruntime-web/wasm";
import { createVoiceModel, type VoiceModel } from "./voiceModel";

let model: Promise<VoiceModel> | null = null;

self.onmessage = async ({ data }: MessageEvent<{ id: number; bytes?: Uint8Array; paths?: { wasm: string; mjs: string }; samples?: Float32Array }>) => {
  try {
    if (data.bytes) {
      ort.env.wasm.wasmPaths = data.paths!;
      model = createVoiceModel(data.bytes);
      await model;
      self.postMessage({ id: data.id, voice: null });
    } else {
      self.postMessage({ id: data.id, voice: await (await model!)(data.samples!) });
    }
  } catch (error) {
    self.postMessage({ id: data.id, error: String(error) });
  }
};
