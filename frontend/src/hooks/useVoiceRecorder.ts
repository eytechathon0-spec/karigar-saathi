import { useCallback, useEffect, useRef, useState } from "react";
import { rms, VoiceActivityDetector } from "../lib/voiceActivity";

export type RecorderState = "idle" | "starting" | "recording" | "finishing" | "unsupported" | "denied";
export type RecorderNotice = "no_speech" | null;

const PREFERRED_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
const TAIL_MS = 450;
const WARM_MS = 45000;
const FRAME_MS = 50;

function recorderSupported(): boolean {
  return typeof window !== "undefined" && "MediaRecorder" in window && Boolean(navigator.mediaDevices?.getUserMedia);
}

function pickMimeType(): string | undefined {
  return PREFERRED_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
}

function createAudioContext(): AudioContext | null {
  const Context = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  return Context ? new Context() : null;
}

export function useVoiceRecorder(maxSeconds: number, onComplete: (audio: Blob) => void) {
  const [state, setState] = useState<RecorderState>(() => (recorderSupported() ? "idle" : "unsupported"));
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [notice, setNotice] = useState<RecorderNotice>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const contextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const frameRef = useRef<number | null>(null);
  const warmTimerRef = useRef<number | null>(null);
  const tailTimerRef = useRef<number | null>(null);
  const cancelledRef = useRef(false);
  const onCompleteRef = useRef(onComplete);

  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  const clearFrame = () => {
    if (frameRef.current !== null) {
      window.clearInterval(frameRef.current);
      frameRef.current = null;
    }
  };

  const releaseStream = useCallback(() => {
    if (warmTimerRef.current !== null) {
      window.clearTimeout(warmTimerRef.current);
      warmTimerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    analyserRef.current = null;
    void contextRef.current?.close().catch(() => undefined);
    contextRef.current = null;
  }, []);

  const keepWarm = useCallback(() => {
    if (warmTimerRef.current !== null) window.clearTimeout(warmTimerRef.current);
    warmTimerRef.current = window.setTimeout(releaseStream, WARM_MS);
  }, [releaseStream]);

  const finish = useCallback(() => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === "inactive") return;
    clearFrame();
    setState("finishing");
    if (tailTimerRef.current !== null) window.clearTimeout(tailTimerRef.current);
    tailTimerRef.current = window.setTimeout(() => {
      tailTimerRef.current = null;
      if (recorder.state !== "inactive") recorder.stop();
    }, TAIL_MS);
  }, []);

  const stop = useCallback(() => finish(), [finish]);

  const cancel = useCallback(() => {
    cancelledRef.current = true;
    if (tailTimerRef.current !== null) window.clearTimeout(tailTimerRef.current);
    tailTimerRef.current = null;
    clearFrame();
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }, []);

  const acquire = useCallback(async (): Promise<MediaStream | null> => {
    const live = streamRef.current;
    if (live && live.getAudioTracks().some((track) => track.readyState === "live")) return live;
    releaseStream();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
      streamRef.current = stream;
      const context = createAudioContext();
      if (context) {
        const analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        context.createMediaStreamSource(stream).connect(analyser);
        contextRef.current = context;
        analyserRef.current = analyser;
      }
      return stream;
    } catch {
      return null;
    }
  }, [releaseStream]);

  const start = useCallback(async () => {
    if (!recorderSupported()) {
      setState("unsupported");
      return;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") return;
    setNotice(null);
    setState("starting");
    const stream = await acquire();
    if (!stream) {
      setState("denied");
      return;
    }
    if (warmTimerRef.current !== null) {
      window.clearTimeout(warmTimerRef.current);
      warmTimerRef.current = null;
    }
    await contextRef.current?.resume().catch(() => undefined);
    const mimeType = pickMimeType();
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType, audioBitsPerSecond: 48000 } : undefined);
    const chunks: BlobPart[] = [];
    cancelledRef.current = false;
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = () => {
      clearFrame();
      recorderRef.current = null;
      setState("idle");
      setSeconds(0);
      setLevel(0);
      keepWarm();
      const audio = new Blob(chunks, { type: recorder.mimeType || mimeType || "audio/webm" });
      if (!cancelledRef.current && audio.size > 0) onCompleteRef.current(audio);
    };
    recorder.onstart = () => {
      const startedAt = performance.now();
      const detector = new VoiceActivityDetector(startedAt);
      const analyser = analyserRef.current;
      const buffer = analyser ? new Float32Array(analyser.fftSize) : null;
      setState("recording");
      setSeconds(0);
      frameRef.current = window.setInterval(() => {
        const now = performance.now();
        setSeconds(Math.floor((now - startedAt) / 1000));
        if ((now - startedAt) / 1000 >= maxSeconds) {
          finish();
          return;
        }
        if (!analyser || !buffer) return;
        analyser.getFloatTimeDomainData(buffer);
        const value = rms(buffer);
        setLevel(Math.min(1, value * 8));
        const event = detector.update(value, now);
        if (event === "speech_ended") finish();
        if (event === "no_speech") {
          setNotice("no_speech");
          cancelledRef.current = true;
          clearFrame();
          if (recorder.state !== "inactive") recorder.stop();
        }
      }, FRAME_MS);
    };
    recorderRef.current = recorder;
    recorder.start(250);
  }, [acquire, finish, keepWarm, maxSeconds]);

  useEffect(
    () => () => {
      cancelledRef.current = true;
      clearFrame();
      if (tailTimerRef.current !== null) window.clearTimeout(tailTimerRef.current);
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") recorder.stop();
      releaseStream();
    },
    [releaseStream],
  );

  return { state, seconds, level, notice, start, stop, cancel };
}
