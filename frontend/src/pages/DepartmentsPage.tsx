import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Clock, Plus, Settings2, Stethoscope, Users } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatWaitDuration } from "../lib/priority";
import { getDeptVisualProfile, type DepartmentCategory } from "../lib/departmentMeta";
import { PriorityBadge, QueueStatusBadge } from "../components/PriorityBadge";
import { CardSkeleton } from "../components/Skeletons";
import { useAuth } from "../components/AuthContext";
import { useToast } from "../components/ToastProvider";
import { liquidGlassStore } from "../components/webgl/LiquidGlassStore";
import type { DepartmentItem, QueueItem } from "../types/mednex";

const HospitalInteriorCanvas = lazy(() =>
  import("../components/webgl/HospitalInteriorCanvas").then((m) => ({
    default: m.HospitalInteriorCanvas,
  }))
);

const CATEGORIES: DepartmentCategory[] = [
  "All",
  "Acute & Critical",
  "Cardio-Neuro",
  "Specialty Clinics",
  "Primary & Pediatric",
];

export const DepartmentsPage: React.FC = () => {
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [selectedCode, setSelectedCode] = useState<string>(liquidGlassStore.selectedDeptCode);
  const [activeCategory, setActiveCategory] = useState<DepartmentCategory>("All");
  const [deptQueue, setDeptQueue] = useState<QueueItem[]>([]);
  const [queueLoading, setQueueLoading] = useState(false);

  const [loading, setLoading] = useState(true);

  const [editingDept, setEditingDept] = useState<DepartmentItem | null>(null);
  const [editDoctors, setEditDoctors] = useState(2);
  const [editConsultMin, setEditConsultMin] = useState(12);
  const [newOpen, setNewOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newCode, setNewCode] = useState("");

  const { session, setAuthModalOpen } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const isAdmin = session?.role === "admin";
  const staffingFormRef = useRef<HTMLFormElement | null>(null);
  const doctorsInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!editingDept) return;
    const raf = requestAnimationFrame(() => {
      if (staffingFormRef.current) {
        staffingFormRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
      } else {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
      doctorsInputRef.current?.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(raf);
  }, [editingDept]);

  const loadDepts = useCallback(async () => {
    try {
      const res = await api.get<{ items: DepartmentItem[] }>("/api/departments");
      setDepartments(res.items);
    } catch {
      notify("error", "Unable to load departments");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadDepts();
  }, [loadDepts]);

  const selectedDept = useMemo(
    () => departments.find((d) => d.code.toUpperCase() === selectedCode.toUpperCase()) || departments[0] || null,
    [departments, selectedCode]
  );

  useEffect(() => {
    if (!selectedDept) return;
    setQueueLoading(true);
    api
      .get<{ items: QueueItem[] }>(`/api/queue?department=${encodeURIComponent(selectedDept.name)}`)
      .then((res) => setDeptQueue(res.items || []))
      .catch(() => setDeptQueue([]))
      .finally(() => setQueueLoading(false));
  }, [selectedDept]);

  const filteredDepartments = useMemo(() => {
    if (activeCategory === "All") return departments;
    return departments.filter((d) => getDeptVisualProfile(d.code, d.name).category === activeCategory);
  }, [departments, activeCategory]);

  const handleSelectDept = (dept: DepartmentItem) => {
    const c = dept.code.toUpperCase();
    setSelectedCode(c);
    liquidGlassStore.setSelectedDepartment(c);
  };

  const saveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDept) return;
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required", "Sign in as Admin to edit department staffing.");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.patch(`/api/departments/${editingDept.id}`, {
        active_doctors: editDoctors,
        avg_consult_minutes: editConsultMin,
      });
      notify("success", `Updated ${editingDept.name}`);
      setEditingDept(null);
      loadDepts();
    } catch (err) {
      notify("error", "Update failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  const addDepartment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || session.role !== "admin") {
      notify("warning", "Admin role required");
      setAuthModalOpen(true);
      return;
    }
    try {
      await api.post("/api/departments", {
        name: newName.trim(),
        code: newCode.trim().toUpperCase(),
        active_doctors: 2,
        avg_consult_minutes: 12,
        description: "Outpatient specialist clinic",
      });
      notify("success", `Added ${newName}`);
      setNewName("");
      setNewCode("");
      setNewOpen(false);
      loadDepts();
    } catch (err) {
      notify("error", "Failed to add department", err instanceof ApiError ? err.message : undefined);
    }
  };

  if (loading) return <CardSkeleton count={8} />;

  const selectedProfile = selectedDept ? getDeptVisualProfile(selectedDept.code, selectedDept.name) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">
            Clinical Department Wings
          </h1>
          <p className="text-xs sm:text-sm text-[#425864]">
            Explore distinct medical service types inside the hospital concourse alongside live database queues.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setNewOpen((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-full border border-white/85 bg-white/75 backdrop-blur-xl px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[42px]"
        >
          <Plus className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
          <span>Add Department</span>
        </button>
      </div>

      {editingDept && (
        <form
          ref={staffingFormRef}
          onSubmit={saveConfig}
          className="scroll-mt-24 liquid-glass-solid rounded-2xl p-4 sm:p-5 border border-[#075E63]/35 shadow-md flex flex-wrap items-end gap-4"
        >
          <div className="mr-auto">
            <p className="text-xs font-semibold text-[#075E63]">Adjust Staffing</p>
            <p className="text-sm font-bold text-[#091C26]">{editingDept.name}</p>
          </div>
          <div>
            <label htmlFor="edit-d-docs" className="block text-xs font-semibold text-[#091C26] mb-1">
              Active Doctors
            </label>
            <input
              ref={doctorsInputRef}
              id="edit-d-docs"
              type="number"
              min={1}
              max={40}
              value={editDoctors}
              onChange={(e) => setEditDoctors(Number(e.target.value))}
              className="w-24 rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2 text-sm min-h-[42px]"
            />
          </div>
          <div>
            <label htmlFor="edit-d-min" className="block text-xs font-semibold text-[#091C26] mb-1">
              Mean Consult (m)
            </label>
            <input
              id="edit-d-min"
              type="number"
              min={3}
              max={90}
              value={editConsultMin}
              onChange={(e) => setEditConsultMin(Number(e.target.value))}
              className="w-28 rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2 text-sm min-h-[42px]"
            />
          </div>
          <button
            type="submit"
            className="rounded-full bg-[#075E63] text-white px-5 py-2 text-xs font-semibold min-h-[42px]"
          >
            Save
          </button>
          <button
            type="button"
            onClick={() => setEditingDept(null)}
            className="rounded-full border border-[#D5DFE5] bg-white/90 px-4 py-2 text-xs font-semibold min-h-[42px]"
          >
            Cancel
          </button>
        </form>
      )}

      {/* Category Type Selector Pills */}
      <div role="tablist" aria-label="Filter departments by clinical type" className="flex flex-wrap gap-2">
        {CATEGORIES.map((cat) => {
          const active = cat === activeCategory;
          return (
            <button
              key={cat}
              role="tab"
              type="button"
              aria-selected={active}
              onClick={() => setActiveCategory(cat)}
              className={`rounded-full px-4 py-2 text-xs font-semibold transition-all min-h-[38px] border ${
                active
                  ? "bg-[#091C26] text-white border-[#091C26] shadow-sm"
                  : "bg-white/65 backdrop-blur-lg text-[#425864] border-white/80 hover:border-[#075E63] hover:text-[#091C26]"
              }`}
            >
              {cat}
            </button>
          );
        })}
      </div>

      {/* Interactive 3D Inside-Hospital Corridor Portal Focused on Selected Suite */}
      <section
        aria-label="Interactive Hospital Corridor Camera View"
        className="relative h-64 sm:h-72 rounded-[28px] overflow-hidden border border-white/85 shadow-md"
      >
        <div className="w-full h-full glass-atmosphere-bg">
          <Suspense fallback={null}>
            <HospitalInteriorCanvas mode="workspace-departments" selectedDeptCode={selectedCode} />
          </Suspense>
        </div>

        {selectedDept && selectedProfile && (
          <div className="absolute bottom-4 left-4 right-4 sm:right-auto sm:max-w-xl liquid-glass-solid rounded-2xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="h-11 w-11 rounded-xl bg-white/90 border border-[#D5DFE5] flex items-center justify-center shrink-0">
                {selectedProfile.renderIcon()}
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#075E63]">
                  {selectedProfile.typeLabel} · {selectedProfile.bayLocation}
                </p>
                <h2 className="font-display text-lg font-bold text-[#091C26] mt-0.5">{selectedDept.name}</h2>
                <p className="text-xs text-[#425864] tabular-nums">
                  {selectedDept.queue_stats.waiting + selectedDept.queue_stats.awaiting_review} waiting ·{" "}
                  {selectedDept.active_doctors} doctors · {selectedDept.queue_stats.estimated_clearance_minutes}m est.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => navigate(`/workspace/queue?department=${encodeURIComponent(selectedDept.name)}`)}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold hover:bg-[#075E63] shrink-0 min-h-[40px]"
            >
              <span>Open Full Queue</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}
      </section>

      {newOpen && (
        <form onSubmit={addDepartment} className="liquid-glass-solid rounded-2xl p-4 flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="new-d-name" className="block text-xs font-semibold text-[#091C26] mb-1">
              Department Name
            </label>
            <input
              id="new-d-name"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2 text-sm min-h-[42px]"
            />
          </div>
          <div>
            <label htmlFor="new-d-code" className="block text-xs font-semibold text-[#091C26] mb-1">
              Code
            </label>
            <input
              id="new-d-code"
              required
              maxLength={8}
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              className="w-24 rounded-xl border border-[#D5DFE5] bg-white/90 px-3 py-2 text-sm uppercase min-h-[42px]"
            />
          </div>
          <button
            type="submit"
            className="rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold hover:bg-[#075E63] min-h-[42px]"
          >
            Create
          </button>
        </form>
      )}

      {/* Specialty-Typed Glass Department Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {filteredDepartments.map((dept) => {
          const active = dept.code.toUpperCase() === selectedCode.toUpperCase();
          const profile = getDeptVisualProfile(dept.code, dept.name);

          return (
            <div
              key={dept.id}
              onClick={() => handleSelectDept(dept)}
              className={`rounded-3xl p-5 flex flex-col justify-between gap-4 cursor-pointer transition-all backdrop-blur-2xl border shadow-sm ${
                profile.accentCardCls
              } ${active ? "ring-2 ring-[#075E63] shadow-lg -translate-y-0.5" : ""}`}
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <span className="h-10 w-10 rounded-xl bg-white/85 border border-white flex items-center justify-center shadow-xs">
                    {profile.renderIcon()}
                  </span>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${profile.accentBadgeCls}`}
                  >
                    {dept.code}
                  </span>
                </div>

                <div>
                  <p className="text-[11px] font-semibold text-[#075E63]">{profile.typeLabel}</p>
                  <h3 className="font-display font-bold text-[#091C26] text-base mt-0.5">{dept.name}</h3>
                </div>

                <p className="text-xs text-[#425864] leading-relaxed">{dept.description}</p>
              </div>

              <div className="space-y-3 pt-2 border-t border-white/75">
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <span className="text-[#425864] flex items-center gap-1">
                      <Clock className="h-3 w-3 text-[#075E63]" aria-hidden="true" />
                      Waiting
                    </span>
                    <span className="font-display font-bold text-base text-[#091C26] tabular-nums">
                      {dept.queue_stats.waiting + dept.queue_stats.awaiting_review}
                    </span>
                  </div>
                  <div>
                    <span className="text-[#425864] flex items-center gap-1">
                      <Users className="h-3 w-3 text-[#075E63]" aria-hidden="true" />
                      Active Total
                    </span>
                    <span className="font-display font-bold text-base text-[#075E63] tabular-nums">
                      {dept.queue_stats.active_total}
                    </span>
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
                  <button
                    type="button"
                    onClick={() => {
                      handleSelectDept(dept);
                      setEditingDept(dept);
                      setEditDoctors(dept.active_doctors);
                      setEditConsultMin(dept.avg_consult_minutes);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                    className="inline-flex items-center gap-1 rounded-full border border-[#D5DFE5] bg-white/90 px-3 py-1.5 text-xs font-semibold text-[#425864] hover:text-[#091C26]"
                  >
                    <Settings2 className="h-3 w-3" aria-hidden="true" />
                    <span>Staffing</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => navigate(`/workspace/queue?department=${encodeURIComponent(dept.name)}`)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-[#075E63] hover:text-[#091C26]"
                  >
                    <span>View Queue</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Live Selected Department Queue Preview */}
      {selectedDept && selectedProfile && (
        <section
          aria-label={`Live patients in ${selectedDept.name}`}
          className="liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D5DFE5]/70 pb-3">
            <div>
              <h3 className="font-display text-lg font-bold text-[#091C26]">
                Active Patients in {selectedDept.name}
              </h3>
              <p className="text-xs text-[#425864]">Triage scope: {selectedProfile.triageScope}</p>
            </div>
            <span className="text-xs font-semibold text-[#075E63] tabular-nums">
              {deptQueue.length} active entries
            </span>
          </div>

          {queueLoading ? (
            <p className="text-xs text-[#425864] py-4">Loading department queue...</p>
          ) : deptQueue.length === 0 ? (
            <p className="text-xs text-[#425864] py-4">No patients currently queued in {selectedDept.name}.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs sm:text-sm">
                <thead className="text-xs font-semibold text-[#425864] border-b border-[#D5DFE5]/70">
                  <tr>
                    <th className="py-2.5 pr-4">Patient</th>
                    <th className="py-2.5 pr-4">Priority</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 pr-4">Wait</th>
                    <th className="py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D5DFE5]/60">
                  {deptQueue.map((item) => (
                    <tr key={item.id}>
                      <td className="py-3 pr-4">
                        <p className="font-semibold text-[#091C26]">{item.display_name}</p>
                        <p className="text-xs text-[#425864] tabular-nums">
                          {item.token_number} · {item.patient_code}
                        </p>
                      </td>
                      <td className="py-3 pr-4">
                        <PriorityBadge
                          level={item.confirmed_priority ?? item.preliminary_priority}
                          isPreliminary={item.confirmed_priority === null}
                          abstained={item.abstained && item.confirmed_priority === null}
                        />
                      </td>
                      <td className="py-3 pr-4">
                        <QueueStatusBadge status={item.status} />
                      </td>
                      <td className="py-3 pr-4 font-semibold text-[#425864] tabular-nums">
                        {formatWaitDuration(item.waiting_minutes)}
                      </td>
                      <td className="py-3 text-right">
                        {isAdmin ? (
                          <span className="text-[11px] font-medium text-[#425864]">View only</span>
                        ) : item.status === "under_consultation" || item.status === "completed" ? (
                          <span className="text-[11px] font-medium text-[#425864]">
                            {item.status === "under_consultation" ? "In consultation" : "Completed"}
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() =>
                              navigate(
                                item.patient_id !== null && !Number.isNaN(Number(item.patient_id))
                                  ? `/workspace/triage/${item.patient_id}`
                                  : "/workspace/triage",
                              )
                            }
                            className="inline-flex items-center gap-1 rounded-full bg-[#091C26] text-white px-3.5 py-1.5 text-xs font-semibold hover:bg-[#075E63]"
                          >
                            <Stethoscope className="h-3 w-3" aria-hidden="true" />
                            <span>Assess</span>
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
};
