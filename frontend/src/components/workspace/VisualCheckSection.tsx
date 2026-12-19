import React, { useCallback, useEffect, useRef, useState } from "react";
import { Camera, Check, Eye, ShieldAlert, Trash2, Upload, X } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { useAuth } from "../AuthContext";
import { useToast } from "../ToastProvider";

export interface VisualObservation {
  sign: string;
  label: string;
  red_flag_code: string;
  confidence: number;
  evidence: string;
  sanitized?: boolean;
}

export interface ConfirmedVisualFinding {
  sign: string;
  confidence: number;
  evidence: string;
  confirmed: true;
}

interface VisionAssessResponse {
  banner: string;
  image_quality: "good" | "poor" | "no_person";
  no_reliable_observation: boolean;
  message: string;
  observations: VisualObservation[];
  complaint_suggestion?: string;
  sanitized?: boolean;
  images_retained: boolean;
  processing_ms: number;
}

const MAX_PHOTOS = 4;
const MAX_LONG_SIDE_PX = 1024;

async function drawDownscaledJpegBlob(
  source: HTMLVideoElement | HTMLImageElement | ImageBitmap,
  srcW: number,
  srcH: number
): Promise<Blob> {
  const scale = Math.min(1, MAX_LONG_SIDE_PX / Math.max(srcW, srcH, 1));
  const width = Math.max(1, Math.round(srcW * scale));
  const height = Math.max(1, Math.round(srcH * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas context unavailable");
  ctx.drawImage(source, 0, 0, width, height);
  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob);
        else reject(new Error("Could not encode JPEG photo"));
      },
      "image/jpeg",
      0.85
    );
  });
}

async function downscaleImageFileToJpeg(file: File): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = () => reject(new Error("Invalid image file"));
    });
    return await drawDownscaledJpegBlob(img, img.naturalWidth, img.naturalHeight);
  } finally {
    URL.revokeObjectURL(url);
  }
}

export const VisualCheckSection: React.FC<{
  resetSignal: number;
  onConfirmedChange: (findings: ConfirmedVisualFinding[]) => void;
  onComplaintSuggestion?: (suggestion: string) => void;
}> = ({ resetSignal, onConfirmedChange, onComplaintSuggestion }) => {
  const [consent, setConsent] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [serviceMessage, setServiceMessage] = useState<string | null>(null);

  const [previewUrls, setPreviewUrls] = useState<string[]>([]);
  const [result, setResult] = useState<VisionAssessResponse | null>(null);
  const [decisions, setDecisions] = useState<Record<string, "confirmed" | "dismissed">>({});

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const photoBlobsRef = useRef<Blob[]>([]);
  const previewUrlsRef = useRef<string[]>([]);

  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraOpen(false);
  }, []);

  const revokePreviews = useCallback(() => {
    previewUrlsRef.current.forEach((u) => URL.revokeObjectURL(u));
    previewUrlsRef.current = [];
    setPreviewUrls([]);
    photoBlobsRef.current = [];
  }, []);

  const clearAllMediaAndState = useCallback(() => {
    stopCamera();
    revokePreviews();
    setResult(null);
    setDecisions({});
    setServiceMessage(null);
    onConfirmedChange([]);
  }, [stopCamera, revokePreviews, onConfirmedChange]);

  // Clear all media and consent when parent form resets / submits
  useEffect(() => {
    if (resetSignal > 0) {
      clearAllMediaAndState();
      setConsent(false);
    }
  }, [resetSignal, clearAllMediaAndState]);

  // Always release camera tracks and object URLs on unmount
  useEffect(() => {
    return () => {
      stopCamera();
      revokePreviews();
    };
  }, [stopCamera, revokePreviews]);

  // Push only explicitly confirmed observations to parent registration form
  useEffect(() => {
    if (!result) {
      onConfirmedChange([]);
      return;
    }
    const confirmed: ConfirmedVisualFinding[] = result.observations
      .filter((o) => decisions[o.sign] === "confirmed")
      .map((o) => ({
        sign: o.sign,
        confidence: o.confidence,
        evidence: o.evidence,
        confirmed: true,
      }));
    onConfirmedChange(confirmed);
  }, [result, decisions, onConfirmedChange]);

  const submitPhotos = useCallback(
    async (blobs: Blob[]) => {
      if (!blobs.length) return;
      if (!consent) {
        notify("warning", "Consent required", "Tick patient/guardian consent first.");
        return;
      }
      setAnalyzing(true);
      setServiceMessage(null);
      setResult(null);
      setDecisions({});

      try {
        const fd = new FormData();
        fd.append("consent_confirmed", "true");
        blobs.slice(0, MAX_PHOTOS).forEach((blob, idx) => {
          fd.append("images", blob, `photo_${idx + 1}.jpg`);
        });
        // NOTE: Patient name and code are NEVER appended or sent to the vision endpoint.
        const res = await api.postForm<VisionAssessResponse>("/api/vision/assess", fd);
        setResult(res);
        // Clear raw photo blobs from memory immediately after response
        photoBlobsRef.current = [];
        previewUrlsRef.current.forEach((u) => URL.revokeObjectURL(u));
        previewUrlsRef.current = [];
        setPreviewUrls([]);
        if (res.image_quality === "good") {
          const derived =
            res.complaint_suggestion?.trim() ||
            res.observations
              .map((o) => o.evidence?.trim().replace(/\.$/, "") || o.label)
              .filter(Boolean)
              .join("; ");
          if (derived && onComplaintSuggestion) {
            onComplaintSuggestion(derived);
          }
        }
        if (res.no_reliable_observation) {
          notify("info", "No reliable observation", res.message);
        } else {
          notify(
            "success",
            `${res.observations.length} visual sign(s) detected`,
            "Added to Chief Complaint. Review and confirm or dismiss each observation before triage."
          );
        }
      } catch (err) {
        const msg =
          err instanceof ApiError
            ? err.message
            : "Visual check unavailable. You can continue intake normally.";
        setServiceMessage(msg);
        notify("warning", "Visual check skipped", msg);
      } finally {
        setAnalyzing(false);
      }
    },
    [consent, notify, onComplaintSuggestion]
  );

  const openPhotoCamera = async () => {
    if (!consent) return;
    if (!session) {
      notify("warning", "Clinician session required", "Sign in as Clinician to use visual check.");
      setAuthModalOpen(true);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      notify("error", "Camera unsupported", "Use the Upload Photo fallback button instead.");
      return;
    }

    stopCamera();
    revokePreviews();
    setResult(null);
    setDecisions({});
    setServiceMessage(null);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      });
    } catch (err) {
      const e = err as DOMException | undefined;
      if (e?.name === "NotAllowedError" || e?.name === "SecurityError") {
        notify("error", "Camera permission blocked", "Allow camera access or use Upload Photo fallback.");
      } else {
        notify("error", "Camera unavailable", e?.message || "Use Upload Photo fallback.");
      }
    }
  };

  const captureSinglePhoto = async () => {
    const v = videoRef.current;
    if (!v || v.videoWidth === 0 || v.videoHeight === 0) return;
    try {
      const blob = await drawDownscaledJpegBlob(v, v.videoWidth, v.videoHeight);
      const url = URL.createObjectURL(blob);
      stopCamera();
      previewUrlsRef.current = [url];
      setPreviewUrls([url]);
      photoBlobsRef.current = [blob];
      await submitPhotos([blob]);
    } catch {
      notify("error", "Capture failed", "Could not capture photo from camera.");
    }
  };

  const handleFileFallback = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []).slice(0, MAX_PHOTOS);
    e.target.value = "";
    if (!files.length) return;
    if (!consent) {
      notify("warning", "Consent required", "Tick patient/guardian consent before uploading.");
      return;
    }
    if (!session) {
      notify("warning", "Clinician session required", "Sign in as Clinician to use visual check.");
      setAuthModalOpen(true);
      return;
    }
    stopCamera();
    revokePreviews();
    setResult(null);
    setDecisions({});
    setServiceMessage(null);

    const blobs: Blob[] = [];
    const urls: string[] = [];
    try {
      for (const f of files) {
        const blob = await downscaleImageFileToJpeg(f);
        blobs.push(blob);
        urls.push(URL.createObjectURL(blob));
      }
      previewUrlsRef.current = urls;
      setPreviewUrls(urls);
      photoBlobsRef.current = blobs;
      await submitPhotos(blobs);
    } catch {
      urls.forEach((u) => URL.revokeObjectURL(u));
      notify("error", "Invalid image", "Upload JPEG, PNG, or WebP images only (max 5 MB each).");
    }
  };

  const setObsDecision = (sign: string, choice: "confirmed" | "dismissed") => {
    setDecisions((prev) => ({
      ...prev,
      [sign]: prev[sign] === choice ? (undefined as unknown as "confirmed" | "dismissed") : choice,
    }));
  };

  const confirmedCount = result
    ? result.observations.filter((o) => decisions[o.sign] === "confirmed").length
    : 0;

  return (
    <fieldset className="rounded-2xl border border-white/85 bg-white/68 backdrop-blur-xl shadow-xs p-5 space-y-4">
      <legend className="px-2 text-xs font-semibold uppercase tracking-wider text-[#075E63] flex items-center gap-1.5">
        <Eye className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Visual Check (Optional)</span>
      </legend>

      <div className="space-y-3">
        <label className="flex items-start gap-2.5 text-xs sm:text-sm text-[#091C26] cursor-pointer select-none">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => {
              const checked = e.target.checked;
              setConsent(checked);
              if (!checked) clearAllMediaAndState();
            }}
            className="mt-0.5 h-4 w-4 rounded border-[#075E63] accent-[#075E63] shrink-0"
          />
          <span>
            <span className="font-semibold">Patient (or guardian, for minors) consents to a photo for triage.</span>{" "}
            <span className="text-xs text-[#425864]">
              Photos are analyzed in memory and discarded immediately — never stored or linked to patient identity.
            </span>
          </span>
        </label>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={!consent || analyzing || cameraOpen}
            onClick={openPhotoCamera}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#075E63]/35 bg-[#EAF6FA] px-4 py-2 text-xs font-semibold text-[#075E63] hover:bg-[#075E63] hover:text-white min-h-[38px] disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Take photo</span>
          </button>

          <label
            className={`inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold text-[#425864] min-h-[38px] ${
              !consent || analyzing
                ? "opacity-50 cursor-not-allowed"
                : "hover:border-[#075E63] hover:text-[#091C26] cursor-pointer"
            }`}
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Upload Photo</span>
            <input
              type="file"
              accept="image/*"
              capture="environment"
              multiple
              disabled={!consent || analyzing}
              onChange={handleFileFallback}
              className="sr-only"
            />
          </label>

          {(cameraOpen || result || previewUrls.length > 0) && (
            <button
              type="button"
              onClick={clearAllMediaAndState}
              className="inline-flex items-center gap-1 rounded-full border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs font-semibold text-[#425864] hover:text-red-700 hover:border-red-300 min-h-[38px]"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Clear</span>
            </button>
          )}
        </div>
      </div>

      {/* Live Camera Preview (Photo Capture Only) */}
      {cameraOpen && (
        <div className="rounded-2xl border border-[#D5DFE5] bg-[#091C26] p-3 space-y-3">
          <div className="relative overflow-hidden rounded-xl bg-black aspect-video max-h-64 mx-auto">
            <video ref={videoRef} playsInline muted autoPlay className="w-full h-full object-cover" />
          </div>

          <div className="flex flex-wrap items-center justify-center gap-2">
            <button
              type="button"
              onClick={captureSinglePhoto}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#075E63] text-white px-5 py-2 text-xs font-semibold hover:bg-[#00A896] min-h-[40px]"
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Capture photo</span>
            </button>

            <button
              type="button"
              onClick={clearAllMediaAndState}
              className="rounded-full border border-white/30 text-white px-4 py-2 text-xs font-semibold hover:bg-white/10 min-h-[40px]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {analyzing && (
        <div role="status" className="rounded-xl border border-[#80DDD5] bg-[#EAF6FA] px-4 py-3 text-xs font-semibold text-[#075E63]">
          Checking anonymized photo(s) in memory for visible urgency signs…
        </div>
      )}

      {serviceMessage && (
        <div role="status" className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950">
          {serviceMessage}
        </div>
      )}

      {result && (
        <div className="space-y-3">
          <div
            role="alert"
            className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 flex items-center gap-2 text-xs font-semibold text-amber-950"
          >
            <ShieldAlert className="h-4 w-4 text-amber-700 shrink-0" aria-hidden="true" />
            <span>Visual observations only, not a diagnosis. Confirm before use.</span>
          </div>

          {result.complaint_suggestion && (
            <div className="rounded-xl border border-[#80DDD5] bg-[#EAF6FA] px-4 py-2.5 text-xs text-[#075E63]">
              <span className="font-semibold">Auto-entered in Chief Complaint:</span>{" "}
              <span className="text-[#091C26]">{result.complaint_suggestion}</span>
            </div>
          )}

          {result.no_reliable_observation ? (
            <div className="rounded-xl border border-[#D5DFE5] bg-[#F8FAFC] px-4 py-3 text-xs text-[#425864]">
              {result.message}
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-xs text-[#425864]">
                <span>
                  Review each observation — only <strong className="text-[#091C26]">confirmed</strong> signs affect triage.
                </span>
                <span className="font-semibold text-[#075E63] tabular-nums">
                  {confirmedCount} / {result.observations.length} confirmed
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {result.observations.map((obs) => {
                  const decision = decisions[obs.sign];
                  return (
                    <div
                      key={obs.sign}
                      className={`rounded-2xl border p-4 space-y-2.5 transition-colors ${
                        decision === "confirmed"
                          ? "border-[#075E63] bg-[#EAF6FA]/70"
                          : decision === "dismissed"
                          ? "border-[#D5DFE5] bg-[#F8FAFC] opacity-65"
                          : "border-[#D5DFE5] bg-white"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-[#091C26]">{obs.label}</p>
                          <p className="text-[11px] font-medium text-[#425864]">{obs.red_flag_code}</p>
                        </div>
                        <span className="rounded-full bg-[#EAF6FA] border border-[#80DDD5] px-2.5 py-0.5 text-[11px] font-semibold text-[#075E63] tabular-nums shrink-0">
                          {Math.round(obs.confidence * 100)}%
                        </span>
                      </div>

                      <p className="text-xs text-[#425864] leading-relaxed">{obs.evidence}</p>

                      <div className="flex items-center gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => setObsDecision(obs.sign, "confirmed")}
                          aria-pressed={decision === "confirmed"}
                          className={`inline-flex items-center gap-1 rounded-full px-3.5 py-1.5 text-xs font-semibold min-h-[34px] border ${
                            decision === "confirmed"
                              ? "bg-[#075E63] text-white border-[#075E63]"
                              : "bg-white text-[#075E63] border-[#075E63]/40 hover:bg-[#EAF6FA]"
                          }`}
                        >
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{decision === "confirmed" ? "Confirmed" : "Confirm"}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setObsDecision(obs.sign, "dismissed")}
                          aria-pressed={decision === "dismissed"}
                          className={`inline-flex items-center gap-1 rounded-full px-3.5 py-1.5 text-xs font-semibold min-h-[34px] border ${
                            decision === "dismissed"
                              ? "bg-[#091C26] text-white border-[#091C26]"
                              : "bg-white text-[#425864] border-[#D5DFE5] hover:border-[#091C26]"
                          }`}
                        >
                          <X className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{decision === "dismissed" ? "Dismissed" : "Dismiss"}</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </fieldset>
  );
};
