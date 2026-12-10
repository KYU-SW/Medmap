#!/usr/bin/env python
"""MedMap STT 프로토타입: 오디오 파일 → 한국어 텍스트 (Whisper large-v3-turbo, transformers).
사용: ~/ai_env/bin/python stt/stt_whisper.py <audio.wav|mp3|m4a> [--lang ko] [--out out.json]
디코드: soundfile(wav/flac) → 실패 시 PyAV(mp3/m4a 등, ffmpeg CLI 없는 박스용). 이 박스 규칙: frame.to_ndarray 정수 스케일 주의.
"""
import argparse, json, sys, time
import numpy as np

MODEL = "openai/whisper-large-v3-turbo"
SR = 16000

def load_audio(path):
    try:
        import soundfile as sf
        x, sr = sf.read(path, dtype="float32", always_2d=True)
        x = x.mean(axis=1)
    except Exception:
        import av
        c = av.open(path)
        s = c.streams.audio[0]
        rs = av.AudioResampler(format="fltp", layout="mono", rate=SR)
        chunks = []
        for fr in c.decode(s):
            for f in rs.resample(fr):
                chunks.append(f.to_ndarray().reshape(-1).astype(np.float32))
        x, sr = np.concatenate(chunks), SR
        assert np.abs(x).max() <= 1.5, "PyAV 정수 스케일 의심"
    if sr != SR:
        import torch, torchaudio
        x = torchaudio.functional.resample(torch.from_numpy(x), sr, SR).numpy()
    return x

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio"); ap.add_argument("--lang", default="ko"); ap.add_argument("--out")
    a = ap.parse_args()
    import torch
    from transformers import pipeline
    dev = 0 if torch.cuda.is_available() else -1
    t0 = time.time()
    asr = pipeline("automatic-speech-recognition", model=MODEL, device=dev,
                   torch_dtype=torch.float16 if dev == 0 else torch.float32)
    t_load = time.time() - t0
    x = load_audio(a.audio)
    t0 = time.time()
    r = asr({"raw": x, "sampling_rate": SR}, chunk_length_s=30, batch_size=8,
            return_timestamps=True, generate_kwargs={"language": a.lang, "task": "transcribe"})
    t_inf = time.time() - t0
    out = {"audio": a.audio, "duration_s": round(len(x) / SR, 2), "text": r["text"].strip(),
           "chunks": [{"start": c["timestamp"][0], "end": c["timestamp"][1], "text": c["text"].strip()} for c in r.get("chunks", [])],
           "model": MODEL, "load_s": round(t_load, 1), "infer_s": round(t_inf, 2)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if a.out:
        json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
