export interface VoiceActivityOptions {
  calibrationMs: number;
  minThreshold: number;
  maxThreshold: number;
  floorMultiplier: number;
  speechFrames: number;
  endSilenceMs: number;
  noSpeechMs: number;
}

export const DEFAULT_VAD: VoiceActivityOptions = {
  calibrationMs: 250,
  minThreshold: 0.018,
  maxThreshold: 0.06,
  floorMultiplier: 2.6,
  speechFrames: 3,
  endSilenceMs: 1300,
  noSpeechMs: 7000,
};

export type VoiceEvent = "speech_started" | "speech_ended" | "no_speech" | null;

export class VoiceActivityDetector {
  private floorSamples: number[] = [];
  private threshold: number;
  private loudFrames = 0;
  private speaking = false;
  private heardSpeech = false;
  private lastLoudAt = 0;

  constructor(
    private readonly startedAt: number,
    private readonly options: VoiceActivityOptions = DEFAULT_VAD,
  ) {
    this.threshold = options.minThreshold;
  }

  get hasSpeech(): boolean {
    return this.heardSpeech;
  }

  update(level: number, now: number): VoiceEvent {
    const elapsed = now - this.startedAt;
    if (elapsed < this.options.calibrationMs) {
      this.floorSamples.push(level);
      const floor = Math.min(...this.floorSamples);
      this.threshold = Math.min(
        this.options.maxThreshold,
        Math.max(this.options.minThreshold, floor * this.options.floorMultiplier),
      );
    }
    if (level >= this.threshold) {
      this.loudFrames += 1;
      this.lastLoudAt = now;
      if (!this.speaking && this.loudFrames >= this.options.speechFrames) {
        this.speaking = true;
        this.heardSpeech = true;
        return "speech_started";
      }
      return null;
    }
    this.loudFrames = 0;
    if (this.speaking && now - this.lastLoudAt >= this.options.endSilenceMs) {
      this.speaking = false;
      return "speech_ended";
    }
    if (!this.heardSpeech && elapsed >= this.options.noSpeechMs) return "no_speech";
    return null;
  }
}

export function rms(samples: Float32Array): number {
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.sqrt(sum / samples.length);
}
