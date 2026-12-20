"use client";

const TARGET_SAMPLE_RATE = 16000;

export const MAX_RECORDING_SECONDS = 59;

export type VoiceRecorder = {
  stop: () => Promise<Blob>;
  cancel: () => void;
};

type RecorderOptions = {
  onAutoStop?: (audio: Blob) => void;
  onError?: (error: Error) => void;
};

function mergeSamples(
  chunks: Float32Array[],
): Float32Array {
  const length = chunks.reduce(
    (total, chunk) => total + chunk.length,
    0,
  );

  const output = new Float32Array(length);

  let offset = 0;

  for (const chunk of chunks) {
    output.set(chunk, offset);
    offset += chunk.length;
  }

  return output;
}

function resample(
  input: Float32Array,
  sourceRate: number,
): Float32Array {
  if (sourceRate === TARGET_SAMPLE_RATE) {
    return input;
  }

  const ratio = sourceRate / TARGET_SAMPLE_RATE;

  const length = Math.floor(input.length / ratio);

  const output = new Float32Array(length);

  for (let i = 0; i < length; i++) {
    const start = Math.floor(i * ratio);

    const end = Math.min(
      input.length,
      Math.max(
        start + 1,
        Math.floor((i + 1) * ratio),
      ),
    );

    let sum = 0;

    for (let j = start; j < end; j++) {
      sum += input[j];
    }

    output[i] = sum / (end - start);
  }

  return output;
}

export function encodeWav(
  samples: Float32Array,
  sampleRate = TARGET_SAMPLE_RATE,
): Blob {
  const dataSize = samples.length * 2;

  const buffer = new ArrayBuffer(44 + dataSize);

  const view = new DataView(buffer);

  function writeString(
    offset: number,
    value: string,
  ) {
    for (let i = 0; i < value.length; i++) {
      view.setUint8(
        offset + i,
        value.charCodeAt(i),
      );
    }
  }

  writeString(0, "RIFF");

  view.setUint32(4, 36 + dataSize, true);

  writeString(8, "WAVE");
  writeString(12, "fmt ");

  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);

  writeString(36, "data");

  view.setUint32(40, dataSize, true);

  for (let i = 0; i < samples.length; i++) {
    const sample = Math.max(
      -1,
      Math.min(1, samples[i]),
    );

    view.setInt16(
      44 + i * 2,
      sample < 0
        ? sample * 0x8000
        : sample * 0x7fff,
      true,
    );
  }

  return new Blob(
    [buffer],
    { type: "audio/wav" },
  );
}

export async function startVoiceRecording(
  options: RecorderOptions = {},
): Promise<VoiceRecorder> {
  if (
    typeof window === "undefined" ||
    !window.isSecureContext ||
    !navigator.mediaDevices?.getUserMedia ||
    !window.AudioContext
  ) {
    throw new Error(
      "Microphone recording requires a supported browser and a secure connection. You can type your answer instead.",
    );
  }

  let stream: MediaStream;

  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
      video: false,
    });
  } catch {
    throw new Error(
      "Microphone access is unavailable or denied. Check browser permissions or type your answer.",
    );
  }

  let context: AudioContext | undefined;

  let source: MediaStreamAudioSourceNode | undefined;

  let processor: ScriptProcessorNode | undefined;

  let mute: GainNode | undefined;

  let timer: ReturnType<typeof setTimeout> | undefined;

  let closed = false;

  let cancelled = false;

  let result: Promise<Blob> | null = null;

  let recordedSamples = 0;

  const chunks: Float32Array[] = [];

  function cleanup() {
    if (closed) return;

    closed = true;

    if (timer !== undefined) {
      clearTimeout(timer);
    }

    if (processor) {
      processor.onaudioprocess = null;
      processor.disconnect();
    }

    source?.disconnect();
    mute?.disconnect();

    for (const track of stream.getTracks()) {
      track.stop();
    }

    if (context && context.state !== "closed") {
      void context.close().catch(() => undefined);
    }
  }

  try {
    context = new AudioContext();

    await context.resume();

    const sampleRate = context.sampleRate;

    const maxSamples = Math.floor(
      sampleRate * MAX_RECORDING_SECONDS,
    );

    source = context.createMediaStreamSource(stream);

    processor = context.createScriptProcessor(
      4096,
      1,
      1,
    );

    mute = context.createGain();

    mute.gain.value = 0;

    function stop(): Promise<Blob> {
      if (cancelled) {
        return Promise.reject(
          new Error("Recording was cancelled."),
        );
      }

      if (result) return result;

      cleanup();

      result = Promise.resolve().then(() => {
        try {
          if (recordedSamples < sampleRate / 4) {
            throw new Error(
              "Recording is too short. Please try again.",
            );
          }

          const merged = mergeSamples(chunks);

          const converted = resample(
            merged,
            sampleRate,
          );

          return encodeWav(converted);
        } finally {
          chunks.length = 0;
        }
      });

      return result;
    }

    function autoStop() {
      if (closed) return;

      void stop()
        .then((audio) => {
          if (!cancelled) {
            options.onAutoStop?.(audio);
          }
        })
        .catch((error: unknown) => {
          if (!cancelled) {
            options.onError?.(
              error instanceof Error
                ? error
                : new Error("Recording failed."),
            );
          }
        });
    }

    processor.onaudioprocess = (event) => {
      if (closed) return;

      const input =
        event.inputBuffer.getChannelData(0);

      const remaining =
        maxSamples - recordedSamples;

      const count = Math.min(
        input.length,
        remaining,
      );

      if (count > 0) {
        chunks.push(
          new Float32Array(
            input.subarray(0, count),
          ),
        );

        recordedSamples += count;
      }

      if (recordedSamples >= maxSamples) {
        autoStop();
      }
    };

    source.connect(processor);
    processor.connect(mute);
    mute.connect(context.destination);

    timer = setTimeout(
      autoStop,
      MAX_RECORDING_SECONDS * 1000,
    );

    return {
      stop,

      cancel() {
        cancelled = true;
        cleanup();
        chunks.length = 0;
      },
    };
  } catch {
    cleanup();

    throw new Error(
      "Unable to initialize audio recording. You can type your answer instead.",
    );
  }
}
