export type BuzzerAudioState = "idle" | "unlocked" | "locked" | "unsupported";

export function shouldPlayAlertBuzzer(options: {
  pendingCount: number;
  muted: boolean;
  audioState: BuzzerAudioState;
}): boolean {
  return (
    options.pendingCount > 0 &&
    !options.muted &&
    options.audioState !== "locked" &&
    options.audioState !== "unsupported"
  );
}

type AudioContextCtor = typeof AudioContext;

function resolveAudioContextCtor(): AudioContextCtor | null {
  if (typeof window === "undefined") return null;
  const win = window as Window & { webkitAudioContext?: AudioContextCtor };
  return window.AudioContext ?? win.webkitAudioContext ?? null;
}

export interface AlertBuzzerController {
  start: () => Promise<BuzzerAudioState>;
  stop: () => void;
  unlock: () => Promise<BuzzerAudioState>;
  getState: () => BuzzerAudioState;
  dispose: () => void;
}

export function createAlertBuzzer(
  onStateChange?: (state: BuzzerAudioState) => void,
): AlertBuzzerController {
  let ctx: AudioContext | null = null;
  let intervalId: number | null = null;
  let active = false;
  let state: BuzzerAudioState = resolveAudioContextCtor() ? "idle" : "unsupported";

  const emitState = (next: BuzzerAudioState) => {
    if (state !== next) {
      state = next;
      onStateChange?.(next);
    }
  };

  const ensureContext = (): AudioContext | null => {
    const Ctor = resolveAudioContextCtor();
    if (!Ctor) {
      emitState("unsupported");
      return null;
    }
    if (!ctx) {
      ctx = new Ctor();
    }
    return ctx;
  };

  const playBurst = () => {
    if (!ctx || ctx.state !== "running") return;
    try {
      const now = ctx.currentTime;
      const playTone = (startOffset: number, freq: number, duration: number) => {
        if (!ctx) return;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(freq, now + startOffset);
        gain.gain.setValueAtTime(0.0001, now + startOffset);
        gain.gain.exponentialRampToValueAtTime(0.16, now + startOffset + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + startOffset + duration);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + startOffset);
        osc.stop(now + startOffset + duration + 0.02);
      };
      // Short two-tone repeating alert burst
      playTone(0, 880, 0.16);
      playTone(0.2, 660, 0.18);
    } catch {
      // Ignore transient Web Audio errors without crashing UI.
    }
  };

  const clearTimer = () => {
    if (intervalId !== null && typeof window !== "undefined") {
      window.clearInterval(intervalId);
      intervalId = null;
    }
  };

  const beginLoop = () => {
    clearTimer();
    playBurst();
    if (typeof window !== "undefined") {
      intervalId = window.setInterval(() => {
        if (active && ctx?.state === "running") {
          playBurst();
        }
      }, 2400);
    }
  };

  const unlock = async (): Promise<BuzzerAudioState> => {
    const audioCtx = ensureContext();
    if (!audioCtx) return state;
    try {
      if (audioCtx.state === "suspended") {
        await audioCtx.resume();
      }
      if (audioCtx.state === "running") {
        emitState("unlocked");
        if (active && intervalId === null) {
          beginLoop();
        }
      } else {
        emitState("locked");
      }
    } catch {
      emitState("locked");
    }
    return state;
  };

  const start = async (): Promise<BuzzerAudioState> => {
    active = true;
    const audioCtx = ensureContext();
    if (!audioCtx) return state;

    if (audioCtx.state === "suspended") {
      try {
        await audioCtx.resume();
      } catch {
        emitState("locked");
        return state;
      }
    }

    if (audioCtx.state === "running") {
      emitState("unlocked");
      beginLoop();
    } else {
      emitState("locked");
    }
    return state;
  };

  const stop = () => {
    active = false;
    clearTimer();
  };

  const dispose = () => {
    stop();
    if (ctx) {
      void ctx.close().catch(() => {});
      ctx = null;
    }
  };

  return {
    start,
    stop,
    unlock,
    getState: () => state,
    dispose,
  };
}
