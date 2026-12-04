package kr.medmap.app;

import android.os.SystemClock;
import android.util.Base64;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.k2fsa.sherpa.onnx.OnlineModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizer;
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig;

import java.io.File;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.ShortBuffer;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Korean streaming Zipformer (kangkyu/icefall-asr-ko-streaming-zipformer-174m, Apache-2.0, chunk-64 int8) through
 * sherpa-onnx, for the doctor's runs of the 진료 대화 final pass (2026-12-05 trial). On 7 role-play recordings (PC)
 * it wrote the doctor about as well as turbo (6.5% vs 5.9% character errors) but the patient much worse (16.2% vs
 * 9.9%), so the patient stays on turbo. Copied onto the phone with adb into files/zipformer-ko/, like the whisper model.
 */
@CapacitorPlugin(name = "Zipformer")
public class ZipformerPlugin extends Plugin {
    static final String DIRECTORY = "zipformer-ko";
    static final String STEM = "-epoch-99-avg-1-chunk-64-left-128.int8.onnx";

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private OnlineRecognizer recognizer;

    private File directory() {
        return new File(getContext().getExternalFilesDir(null), DIRECTORY);
    }

    @PluginMethod
    public void status(PluginCall call) {
        JSObject result = new JSObject();
        result.put("modelReady", new File(directory(), "encoder" + STEM).isFile());
        call.resolve(result);
    }

    /** Takes 16 kHz mono 16-bit PCM as base64 ("pcm16") and returns the transcript. */
    @PluginMethod
    public void transcribe(PluginCall call) {
        String pcm16 = call.getString("pcm16");
        if (pcm16 == null || pcm16.isEmpty()) {
            call.reject("녹음된 음성이 없습니다.");
            return;
        }
        worker.execute(() -> {
            try {
                File dir = directory();
                if (!new File(dir, "encoder" + STEM).isFile()) {
                    call.reject("휴대폰에 Zipformer 모델이 없습니다: " + dir.getAbsolutePath());
                    return;
                }
                if (recognizer == null) {
                    OnlineTransducerModelConfig transducer = new OnlineTransducerModelConfig();
                    transducer.setEncoder(new File(dir, "encoder" + STEM).getAbsolutePath());
                    transducer.setDecoder(new File(dir, "decoder" + STEM).getAbsolutePath());
                    transducer.setJoiner(new File(dir, "joiner" + STEM).getAbsolutePath());
                    OnlineModelConfig model = new OnlineModelConfig();
                    model.setTransducer(transducer);
                    model.setTokens(new File(dir, "tokens.txt").getAbsolutePath());
                    model.setNumThreads(4);
                    OnlineRecognizerConfig config = new OnlineRecognizerConfig();
                    config.setModelConfig(model);
                    // Same as the PC trial (zipformer_pipeline.py) and the model card.
                    config.setDecodingMethod("modified_beam_search");
                    config.setMaxActivePaths(8);
                    recognizer = new OnlineRecognizer(null, config);
                }
                long started = SystemClock.elapsedRealtime();
                ShortBuffer pcm = ByteBuffer.wrap(Base64.decode(pcm16, Base64.DEFAULT))
                        .order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
                float[] samples = new float[pcm.remaining()];
                for (int i = 0; i < samples.length; i++) samples[i] = pcm.get(i) / 32768f;
                OnlineStream stream = recognizer.createStream("");
                stream.acceptWaveform(samples, 16000);
                // Trailing silence so the last chunk (64 frames of 40 ms) is decoded.
                stream.acceptWaveform(new float[(int) (64 * 0.04 * 16000)], 16000);
                stream.inputFinished();
                while (recognizer.isReady(stream)) recognizer.decode(stream);
                String text = recognizer.getResult(stream).getText().trim();
                stream.release();
                JSObject result = new JSObject();
                result.put("transcript", text);
                result.put("processing_seconds", (SystemClock.elapsedRealtime() - started) / 1000.0);
                result.put("audio_seconds", samples.length / 16000.0);
                call.resolve(result);
            } catch (RuntimeException error) {
                call.reject("Zipformer 변환 중 오류가 났습니다: " + error.getMessage());
            }
        });
    }
}
