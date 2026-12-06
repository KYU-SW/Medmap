import { Capacitor, registerPlugin, type PluginListenerHandle } from "@capacitor/core";

type WhisperPlugin = {
  transcribe(options: { pcm16: string; threads?: number; background?: boolean }): Promise<{
    transcript: string;
    load_seconds: number;
    processing_seconds: number;
    audio_seconds: number;
  }>;
  // Rough caption from a small model while the patient is still speaking.
  preview(options: { pcm16: string }): Promise<{ transcript: string; processing_seconds: number }>;
  status(): Promise<{ modelReady: boolean; modelPath: string }>;
};

// Inside the Android app speech is transcribed on the phone (WhisperPlugin.java).
export const usesPhoneStt = Capacitor.isNativePlatform();
export const Whisper = registerPlugin<WhisperPlugin>("Whisper");

// Korean streaming Zipformer (ZipformerPlugin.java), for the doctor's runs of the 진료 대화 final pass.
export const Zipformer = registerPlugin<{
  status(): Promise<{ modelReady: boolean }>;
  transcribe(options: { pcm16: string }): Promise<{ transcript: string; processing_seconds: number }>;
}>("Zipformer");

type DeviceSttPlugin = {
  support(): Promise<{ onDeviceAvailable: boolean; installed?: string[] }>;
  start(): Promise<void>;
  push(options: { pcm16: string }): Promise<void>;
  stop(): Promise<{ transcript: string }>;
  addListener(event: "caption", listener: (event: { text: string; segments?: string[]; current?: string }) => void): Promise<PluginListenerHandle>;
};

// Android's on-device recognizer (DeviceSttPlugin.java): captions as the patient speaks and a transcript right
// after "녹음 종료". turbo still checks it in the background (transcriptCheck.ts).
export const DeviceStt = registerPlugin<DeviceSttPlugin>("DeviceStt");

let deviceReady: Promise<boolean> | null = null;

/** Rejects after ms. Android's on-device recognizer has hung without ever answering (2026-12-06, the phone test), and
 *  the screen then waited forever; with this it goes on without the live captions. */
export function within<T>(promise: Promise<T>, ms = 5000): Promise<T> {
  return Promise.race([promise, new Promise<T>((_, reject) => setTimeout(() => reject(new Error("no answer")), ms))]);
}

/** Whether this phone recognizes Korean on the device (Android 13+ with the offline language pack). */
export function deviceSttReady(): Promise<boolean> {
  deviceReady ??= usesPhoneStt
    ? within(DeviceStt.support())
      .then((support) => support.onDeviceAvailable && (support.installed ?? []).includes("ko-KR"))
      .catch(() => {
        deviceReady = null; // asked again next time: the recognizer may answer once it recovers
        return false;
      })
    : Promise.resolve(false);
  return deviceReady;
}

// 16 kHz float samples → little-endian 16-bit PCM, base64 for the plugin bridge.
export function pcm16Base64(chunks: Float32Array[]): string {
  const length = chunks.reduce((total, chunk) => total + chunk.length, 0);
  const pcm = new DataView(new ArrayBuffer(length * 2));
  let offset = 0;
  for (const chunk of chunks) {
    for (const sample of chunk) {
      const clamped = Math.max(-1, Math.min(1, sample));
      pcm.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
      offset += 2;
    }
  }
  const bytes = new Uint8Array(pcm.buffer);
  let binary = "";
  for (let start = 0; start < bytes.length; start += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
  }
  return btoa(binary);
}
