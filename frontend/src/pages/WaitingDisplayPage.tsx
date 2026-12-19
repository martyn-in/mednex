import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Clock,
  Maximize2,
  Minimize2,
  ShieldAlert,
  Volume2,
  VolumeX,
} from "lucide-react";
import { api } from "../lib/api";
import { formatWaitDuration } from "../lib/priority";
import { MedNexLogo } from "../components/MedNexLogo";

type DisplayLang = "en" | "hi" | "te";

interface PublicDisplayItem {
  token_number: string;
  priority_level: number | null;
  department: string;
  status: "awaiting_review" | "waiting" | "under_consultation" | "referred_emergency";
  waiting_minutes: number;
  called_at: string | null;
  wait_breached: boolean;
}

interface PublicDisplayResponse {
  updated_at: string;
  now_serving: PublicDisplayItem[];
  waiting: PublicDisplayItem[];
  departments: string[];
  counts: {
    serving: number;
    waiting: number;
    urgent_pending: number;
  };
}

const PRIORITY_PUBLIC_LABEL: Record<number, { label: string; cls: string }> = {
  1: { label: "P1 · Critical", cls: "bg-red-100 text-red-950 border-red-300" },
  2: { label: "P2 · Emergency", cls: "bg-amber-100 text-amber-950 border-amber-300" },
  3: { label: "P3 · Urgent", cls: "bg-amber-50 text-[#091C26] border-amber-200" },
  4: { label: "P4 · Standard", cls: "bg-[#EAF6FA] text-[#075E63] border-[#80DDD5]" },
  5: { label: "P5 · Routine", cls: "bg-[#F8FAFC] text-[#091C26] border-[#D5DFE5]" },
};

function playSoftChime() {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const notes = [523.25, 659.25];
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.001, ctx.currentTime + idx * 0.22);
      gain.gain.exponentialRampToValueAtTime(0.14, ctx.currentTime + idx * 0.22 + 0.04);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.22 + 0.36);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.22);
      osc.stop(ctx.currentTime + idx * 0.22 + 0.4);
    });
    window.setTimeout(() => {
      void ctx.close().catch(() => {});
    }, 1000);
  } catch {
    // AudioContext blocked until gesture
  }
}

function speakTokenCallout(token: string, department: string, lang: DisplayLang) {
  playSoftChime();
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  try {
    const spokenToken = token.replace(/-/g, " ").split("").join(" ").replace(/\s+/g, " ");
    let phrase = `Token ${spokenToken}, please proceed to ${department}.`;
    let bcp47 = "en-IN";
    if (lang === "hi") {
      phrase = `टोकन ${token.replace("OPD-", "ओ पी डी ")}, कृपया ${department} जाएं।`;
      bcp47 = "hi-IN";
    } else if (lang === "te") {
      phrase = `టోకెన్ ${token.replace("OPD-", "ఓ పి డి ")}, దయచేసి ${department} కు వెళ్ళండి.`;
      bcp47 = "te-IN";
    }
    const utter = new SpeechSynthesisUtterance(phrase);
    utter.lang = bcp47;
    utter.rate = 0.92;
    window.speechSynthesis.cancel();
    window.setTimeout(() => window.speechSynthesis.speak(utter), 420);
  } catch {
    // Ignore speech errors in restricted browsers
  }
}

export const WaitingDisplayPage: React.FC = () => {
  const [data, setData] = useState<PublicDisplayResponse | null>(null);
  const [department, setDepartment] = useState("All");
  const [lang, setLang] = useState<DisplayLang>("en");
  const [audioEnabled, setAudioEnabled] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [clock, setClock] = useState(() => new Date());
  const [lastAnnounced, setLastAnnounced] = useState<string | null>(null);

  const seenCallsRef = useRef<Set<string>>(new Set());
  const initializedRef = useRef(false);

  const fetchDisplay = useCallback(async () => {
    try {
      const qs = department !== "All" ? `?department=${encodeURIComponent(department)}` : "";
      const res = await api.get<PublicDisplayResponse>(`/api/queue/public-display${qs}`);
      setData(res);

      // Track newly called tokens cleanly without announcing all pre-existing rows on initial load
      const newlyCalled: PublicDisplayItem[] = [];
      for (const item of res.now_serving) {
        const callKey = `${item.token_number}:${item.called_at || "active"}`;
        if (!seenCallsRef.current.has(callKey)) {
          seenCallsRef.current.add(callKey);
          if (initializedRef.current) newlyCalled.push(item);
        }
      }
      initializedRef.current = true;

      if (newlyCalled.length > 0 && audioEnabled) {
        const latest = newlyCalled[0];
        setLastAnnounced(`${latest.token_number} → ${latest.department}`);
        speakTokenCallout(latest.token_number, latest.department, lang);
      }
    } catch {
      // Keep last known screen state calmly on transient network hiccups
    }
  }, [department, audioEnabled, lang]);

  useEffect(() => {
    void fetchDisplay();
    const poll = window.setInterval(() => {
      void fetchDisplay();
    }, 6000);
    return () => window.clearInterval(poll);
  }, [fetchDisplay]);

  useEffect(() => {
    const t = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      void document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      void document.exitFullscreen?.().catch(() => {});
    }
  };

  const toggleAudio = () => {
    const next = !audioEnabled;
    setAudioEnabled(next);
    if (next) {
      playSoftChime();
    } else if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  };

  const testAnnouncement = () => {
    const sample = data?.now_serving[0];
    const token = sample?.token_number || "OPD-101";
    const dept = sample?.department || "General Medicine";
    setLastAnnounced(`${token} → ${dept}`);
    speakTokenCallout(token, dept, lang);
  };

  return (
    <div className="min-h-screen w-full glass-atmosphere-bg text-[#091C26] flex flex-col">
      {/* Top Hospital Display Bar */}
      <header className="liquid-glass-solid border-b border-white/80 px-5 sm:px-8 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <MedNexLogo size="md" />
          <div className="hidden sm:block h-8 w-px bg-[#D5DFE5]" aria-hidden="true" />
          <div className="hidden sm:block">
            <p className="font-display text-sm font-bold text-[#091C26]">OPD Waiting-Room Token Display</p>
            <p className="text-[11px] font-medium text-[#425864]">Privacy-safe · Token numbers only</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Filter display by department"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            className="rounded-full border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs font-semibold text-[#091C26] min-h-[38px]"
          >
            <option value="All">All Departments</option>
            {(data?.departments || []).map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>

          <select
            aria-label="Announcement language"
            value={lang}
            onChange={(e) => setLang(e.target.value as DisplayLang)}
            className="rounded-full border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs font-semibold text-[#091C26] min-h-[38px]"
          >
            <option value="en">English</option>
            <option value="hi">हिन्दी (Hindi)</option>
            <option value="te">తెలుగు (Telugu)</option>
          </select>

          <button
            type="button"
            onClick={toggleAudio}
            aria-pressed={audioEnabled}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold min-h-[38px] border transition-colors ${
              audioEnabled
                ? "bg-[#075E63] text-white border-[#075E63]"
                : "bg-white text-[#425864] border-[#D5DFE5] hover:border-[#075E63]"
            }`}
          >
            {audioEnabled ? <Volume2 className="h-4 w-4" aria-hidden="true" /> : <VolumeX className="h-4 w-4" aria-hidden="true" />}
            <span>{audioEnabled ? "Audio On" : "Audio Muted"}</span>
          </button>

          <button
            type="button"
            onClick={testAnnouncement}
            className="rounded-full border border-[#075E63]/35 bg-[#EAF6FA] px-3.5 py-2 text-xs font-semibold text-[#075E63] hover:bg-[#075E63] hover:text-white min-h-[38px]"
          >
            Test Call
          </button>

          <button
            type="button"
            onClick={toggleFullscreen}
            aria-label={isFullscreen ? "Exit fullscreen" : "Enter fullscreen"}
            className="h-9 w-9 rounded-full border border-[#D5DFE5] bg-white flex items-center justify-center text-[#091C26] hover:border-[#075E63]"
          >
            {isFullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </button>

          <div className="text-right pl-2 tabular-nums">
            <p className="font-display text-lg font-bold text-[#091C26] leading-tight">
              {clock.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
            </p>
            <p className="text-[11px] text-[#425864]">
              {clock.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" })}
            </p>
          </div>
        </div>
      </header>

      <main className="flex-1 p-5 sm:p-8 max-w-[1600px] w-full mx-auto space-y-6">
        {/* Urgent Review Non-PII Alert Strip */}
        {data && data.counts.urgent_pending > 0 && (
          <div
            role="status"
            className="rounded-2xl border border-red-300 bg-red-50/95 px-5 py-3 flex items-center justify-between gap-3 text-red-950"
          >
            <p className="inline-flex items-center gap-2 text-sm font-semibold">
              <ShieldAlert className="h-5 w-5 text-red-700 shrink-0" aria-hidden="true" />
              <span>
                Priority emergency cases are seen first — {data.counts.urgent_pending} urgent token(s) pending clinical room assignment.
              </span>
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Now Serving (Under Consultation) */}
          <section className="lg:col-span-5 liquid-glass-solid rounded-[28px] p-6 space-y-5 border-2 border-[#075E63]/30">
            <div className="flex items-center justify-between border-b border-[#D5DFE5] pb-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-[#075E63]">Now Calling</p>
                <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Please Proceed</h1>
              </div>
              <span className="rounded-full bg-[#075E63] text-white px-3.5 py-1 text-sm font-bold tabular-nums">
                {data?.counts.serving ?? 0}
              </span>
            </div>

            {lastAnnounced && (
              <p className="rounded-xl bg-[#EAF6FA] border border-[#80DDD5] px-4 py-2 text-xs font-semibold text-[#075E63]">
                Last announced: {lastAnnounced}
              </p>
            )}

            {!data || data.now_serving.length === 0 ? (
              <div className="py-12 text-center text-sm text-[#425864]">
                No token currently called inside consultation rooms.
              </div>
            ) : (
              <div className="space-y-4">
                {data.now_serving.map((item) => (
                  <div
                    key={item.token_number}
                    className="rounded-3xl bg-[#091C26] text-white p-6 flex items-center justify-between gap-4 shadow-md"
                  >
                    <div>
                      <p className="font-display text-4xl sm:text-5xl font-extrabold tracking-tight tabular-nums">
                        {item.token_number}
                      </p>
                      <p className="text-sm sm:text-base font-semibold text-[#80DDD5] mt-1">{item.department}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setLastAnnounced(`${item.token_number} → ${item.department}`);
                        speakTokenCallout(item.token_number, item.department, lang);
                      }}
                      className="rounded-full bg-white/15 hover:bg-white/25 border border-white/25 px-4 py-2 text-xs font-semibold inline-flex items-center gap-1.5 shrink-0"
                    >
                      <Volume2 className="h-4 w-4" aria-hidden="true" />
                      <span>Call</span>
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Next Up / Active Waiting Tokens */}
          <section className="lg:col-span-7 liquid-glass-solid rounded-[28px] p-6 space-y-5">
            <div className="flex items-center justify-between border-b border-[#D5DFE5] pb-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-[#425864]">Priority Queue</p>
                <h2 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Waiting Tokens</h2>
              </div>
              <span className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] text-[#075E63] px-3.5 py-1 text-sm font-bold tabular-nums">
                {data?.counts.waiting ?? 0} waiting
              </span>
            </div>

            {!data || data.waiting.length === 0 ? (
              <div className="py-12 text-center text-sm text-[#425864]">
                No tokens currently waiting in queue.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3.5">
                {data.waiting.map((item) => {
                  const isAtDesk = item.status === "awaiting_review";
                  const isEmergency = item.status === "referred_emergency";
                  const pMeta = item.priority_level ? PRIORITY_PUBLIC_LABEL[item.priority_level] : null;
                  return (
                    <div
                      key={item.token_number}
                      className={`rounded-2xl border p-4 space-y-2.5 ${
                        isEmergency
                          ? "bg-red-50 border-red-300"
                          : item.wait_breached
                          ? "bg-amber-50/75 border-amber-300"
                          : "bg-white border-[#D5DFE5]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-display text-2xl font-extrabold text-[#091C26] tabular-nums">
                          {item.token_number}
                        </span>
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#425864] tabular-nums">
                          <Clock className="h-3.5 w-3.5 text-[#075E63]" aria-hidden="true" />
                          {formatWaitDuration(item.waiting_minutes)}
                        </span>
                      </div>

                      <p className="text-xs font-semibold text-[#091C26] truncate">{item.department}</p>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {isEmergency ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-100 border border-red-300 px-2.5 py-0.5 text-[11px] font-semibold text-red-950">
                            <ShieldAlert className="h-3 w-3 text-red-700" aria-hidden="true" />
                            Emergency Referral
                          </span>
                        ) : isAtDesk ? (
                          <span className="inline-flex items-center rounded-full bg-[#F8FAFC] border border-[#D5DFE5] px-2.5 py-0.5 text-[11px] font-semibold text-[#425864]">
                            At Desk
                          </span>
                        ) : pMeta ? (
                          <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${pMeta.cls}`}>
                            {pMeta.label}
                          </span>
                        ) : null}

                        {item.wait_breached && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 border border-amber-400 px-2 py-0.5 text-[10px] font-semibold text-amber-950">
                            <AlertTriangle className="h-3 w-3 text-amber-700" aria-hidden="true" />
                            Extended wait
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      </main>

      <footer className="px-6 py-3 text-center text-[11px] text-[#425864]">
        MedNex OPD Queue Display · No personal health information is shown on this public screen · Auto-refreshes every 6 seconds
      </footer>
    </div>
  );
};
