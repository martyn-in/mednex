export type AnnouncementLang = "en" | "hi" | "te";

const CHANNEL_NAME = "mednex_token_callout";

export interface CalloutPayload {
  tokenNumber: string;
  department: string;
  lang?: AnnouncementLang;
  urgent?: boolean;
  ts: number;
}

let sharedAudioCtx: AudioContext | null = null;
let cachedVoices: SpeechSynthesisVoice[] = [];

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtx) return null;
  if (!sharedAudioCtx || sharedAudioCtx.state === "closed") {
    sharedAudioCtx = new AudioCtx();
  }
  if (sharedAudioCtx.state === "suspended") {
    void sharedAudioCtx.resume().catch(() => {});
  }
  return sharedAudioCtx;
}

function preloadVoices(): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const loaded = window.speechSynthesis.getVoices();
  if (loaded.length > 0) cachedVoices = loaded;
  if (window.speechSynthesis.onvoiceschanged === null) {
    window.speechSynthesis.onvoiceschanged = () => {
      cachedVoices = window.speechSynthesis.getVoices();
    };
  }
}

if (typeof window !== "undefined") {
  preloadVoices();
}

/**
 * Plays a clear, loud 3-note hospital PA chime inside the user gesture context.
 */
export function playHospitalChime(urgent = false): void {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const notes = urgent ? [659.25, 880.0, 1046.5] : [587.33, 783.99, 987.77];
    const startBase = ctx.currentTime + 0.02;

    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.value = freq;

      const t0 = startBase + idx * 0.16;
      gain.gain.setValueAtTime(0.001, t0);
      gain.gain.exponentialRampToValueAtTime(0.32, t0 + 0.03);
      gain.gain.exponentialRampToValueAtTime(0.001, t0 + 0.34);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + 0.38);
    });
  } catch {
    // Ignore restricted audio environments
  }
}

function pickBestVoice(lang: AnnouncementLang): SpeechSynthesisVoice | null {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
  const voices = cachedVoices.length > 0 ? cachedVoices : window.speechSynthesis.getVoices();
  if (!voices.length) return null;

  const preferredLangs =
    lang === "hi"
      ? ["hi-IN", "hi"]
      : lang === "te"
      ? ["te-IN", "te"]
      : ["en-IN", "en-GB", "en-US", "en"];

  for (const code of preferredLangs) {
    const exact = voices.filter((v) => v.lang.toLowerCase().startsWith(code.toLowerCase()));
    if (exact.length > 0) {
      // Prefer high-clarity natural/named voices when available
      const natural = exact.find((v) =>
        /samantha|rishi|veena|lekha|daniel|google|microsoft|natural|enhanced|neural/i.test(v.name)
      );
      return natural || exact[0];
    }
  }
  return voices[0] || null;
}

function buildAnnouncementText(
  tokenNumber: string,
  department: string,
  lang: AnnouncementLang,
  urgent: boolean
): { phrase: string; bcp47: string } {
  const cleanDept = department.replace(/\//g, " ").replace(/&/g, "and").trim();
  const digitsSpaced = tokenNumber
    .replace(/^OPD-/i, "O P D, ")
    .replace(/-/g, " ")
    .replace(/(\d)/g, "$1 ")
    .replace(/\s+/g, " ")
    .trim();

  if (lang === "hi") {
    const tokHi = tokenNumber.replace(/^OPD-/i, "ओ पी डी ");
    return {
      phrase: `${urgent ? "तुरंत ध्यान दें। " : ""}टोकन ${tokHi}, कृपया ${cleanDept} कक्ष में जाएं। मैं दोहराती हूं, टोकन ${tokHi}, ${cleanDept}।`,
      bcp47: "hi-IN",
    };
  }

  if (lang === "te") {
    const tokTe = tokenNumber.replace(/^OPD-/i, "ఓ పి డి ");
    return {
      phrase: `${urgent ? "అత్యవసర గమనిక. " : ""}టోకెన్ ${tokTe}, దయచేసి ${cleanDept} గదికి వెళ్ళండి. మళ్ళీ చెబుతున్నాము, టోకెన్ ${tokTe}, ${cleanDept}.`,
      bcp47: "te-IN",
    };
  }

  return {
    phrase: `${urgent ? "Urgent attention please. " : "Attention please. "}Token ${digitsSpaced}, please proceed to ${cleanDept}. I repeat, Token ${digitsSpaced} to ${cleanDept}.`,
    bcp47: "en-IN",
  };
}

/**
 * Unlocks audio synchronously inside a click gesture, plays a loud hospital chime,
 * and speaks the token callout at maximum browser volume with clear pacing.
 */
export function announceTokenCallout(
  tokenNumber: string,
  department: string,
  options?: { lang?: AnnouncementLang; urgent?: boolean; broadcast?: boolean }
): void {
  const lang: AnnouncementLang = options?.lang || "en";
  const urgent = Boolean(options?.urgent);

  // Unlock AudioContext & play loud chime immediately inside gesture
  playHospitalChime(urgent);

  if (options?.broadcast) {
    const payload: CalloutPayload = { tokenNumber, department, lang, urgent, ts: Date.now() };
    try {
      const ch = new BroadcastChannel(CHANNEL_NAME);
      ch.postMessage(payload);
      ch.close();
    } catch {
      // BroadcastChannel fallback unavailable
    }
    try {
      localStorage.setItem(CHANNEL_NAME, JSON.stringify(payload));
    } catch {
      // ignore storage quota errors
    }
  }

  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  preloadVoices();

  const { phrase, bcp47 } = buildAnnouncementText(tokenNumber, department, lang, urgent);
  const speakNow = () => {
    try {
      const synth = window.speechSynthesis;
      synth.cancel();
      synth.resume();

      const utter = new SpeechSynthesisUtterance(phrase);
      utter.lang = bcp47;
      utter.volume = 1.0; // Maximum loudness
      utter.rate = 0.9; // Clear, unhurried PA pacing
      utter.pitch = 1.0;

      const voice = pickBestVoice(lang);
      if (voice) {
        utter.voice = voice;
        utter.lang = voice.lang || bcp47;
      }

      // Chrome safeguard: keep speech engine awake during longer callouts
      const keepAlive = window.setInterval(() => {
        if (!synth.speaking) {
          window.clearInterval(keepAlive);
        } else if (synth.paused) {
          synth.resume();
        }
      }, 2500);
      utter.onend = () => window.clearInterval(keepAlive);
      utter.onerror = () => window.clearInterval(keepAlive);

      synth.speak(utter);
    } catch {
      // Ignore synthesis restrictions silently
    }
  };

  // Start speaking right as the 3-note chime finishes
  window.setTimeout(speakNow, 520);
}

/**
 * Subscribe Waiting TV tabs to instant callout events triggered from the Patient Queue.
 */
export function subscribeTokenCallouts(onCallout: (payload: CalloutPayload) => void): () => void {
  let channel: BroadcastChannel | null = null;
  try {
    channel = new BroadcastChannel(CHANNEL_NAME);
    channel.onmessage = (ev) => {
      if (ev.data && typeof ev.data.tokenNumber === "string") {
        onCallout(ev.data as CalloutPayload);
      }
    };
  } catch {
    channel = null;
  }

  const onStorage = (ev: StorageEvent) => {
    if (ev.key === CHANNEL_NAME && ev.newValue) {
      try {
        const parsed = JSON.parse(ev.newValue) as CalloutPayload;
        if (parsed?.tokenNumber) onCallout(parsed);
      } catch {
        // ignore malformed event
      }
    }
  };
  window.addEventListener("storage", onStorage);

  return () => {
    channel?.close();
    window.removeEventListener("storage", onStorage);
  };
}
