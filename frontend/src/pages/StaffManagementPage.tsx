import React, { useCallback, useEffect, useState } from "react";
import { KeyRound, Plus, RefreshCw, Shield, UserCheck, UserX } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { TableSkeleton } from "../components/Skeletons";
import { useToast } from "../components/ToastProvider";
import type { DepartmentItem, StaffMember, UserRole } from "../types/mednex";

export const StaffManagementPage: React.FC = () => {
  const { notify } = useToast();

  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

  const [username, setUsername] = useState("");
  const [staffId, setStaffId] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<UserRole>("doctor");
  const [password, setPassword] = useState("");
  const [selectedDepts, setSelectedDepts] = useState<string[]>(["General Medicine"]);

  const [editingDoctor, setEditingDoctor] = useState<StaffMember | null>(null);
  const [editDepts, setEditDepts] = useState<string[]>([]);
  const [resetTarget, setResetTarget] = useState<StaffMember | null>(null);
  const [newPassword, setNewPassword] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [sRes, dRes] = await Promise.all([
        api.get<{ items: StaffMember[] }>("/api/admin/staff"),
        api.get<{ items: DepartmentItem[] }>("/api/departments"),
      ]);
      setStaff(sRes.items || []);
      setDepartments(dRes.items || []);
    } catch (err) {
      notify("error", "Unable to load staff roster", err instanceof ApiError ? err.message : undefined);
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const toggleDept = (list: string[], setList: (v: string[]) => void, name: string) => {
    if (list.includes(name)) {
      setList(list.filter((d) => d !== name));
    } else {
      setList([...list, name]);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      await api.post("/api/admin/staff", {
        username: username.trim(),
        staff_id: staffId.trim() || undefined,
        email: email.trim() || undefined,
        full_name: fullName.trim(),
        role,
        assigned_departments: role === "doctor" ? selectedDepts : [],
        password,
      });
      notify("success", "Staff account created", `${fullName.trim()} (${role})`);
      setUsername("");
      setStaffId("");
      setEmail("");
      setFullName("");
      setPassword("");
      await loadAll();
    } catch (err) {
      notify("error", "Create staff failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setCreating(false);
    }
  };

  const handleSaveDoctorDepts = async () => {
    if (!editingDoctor) return;
    try {
      await api.patch(`/api/admin/staff/${editingDoctor.id}`, {
        assigned_departments: editDepts,
      });
      notify("success", "Updated doctor department assignments");
      setEditingDoctor(null);
      await loadAll();
    } catch (err) {
      notify("error", "Update failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  const handleToggleActive = async (member: StaffMember) => {
    try {
      await api.patch(`/api/admin/staff/${member.id}`, { is_active: !member.is_active });
      notify("success", `${member.username} ${!member.is_active ? "activated" : "disabled"}`);
      await loadAll();
    } catch (err) {
      notify("error", "Update failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTarget || newPassword.length < 8) {
      notify("warning", "Minimum 8 characters required for new password");
      return;
    }
    try {
      await api.patch(`/api/admin/staff/${resetTarget.id}`, { new_password: newPassword });
      notify("success", `Password reset completed for ${resetTarget.username}`);
      setResetTarget(null);
      setNewPassword("");
    } catch (err) {
      notify("error", "Reset failed", err instanceof ApiError ? err.message : undefined);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#091C26]">Staff &amp; Role Management</h1>
          <p className="text-xs sm:text-sm text-[#425864] mt-0.5">
            Create verified accounts, bind doctors to authorized hospital departments, manage active status, and issue password resets.
          </p>
        </div>

        <button
          type="button"
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold text-[#091C26] hover:border-[#075E63] min-h-[40px]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Refresh Roster</span>
        </button>
      </div>

      {/* Create Staff Form */}
      <form onSubmit={handleCreate} className="liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-[#D5DFE5] pb-3">
          <Plus className="h-4 w-4 text-[#075E63]" aria-hidden="true" />
          <h2 className="font-display text-base font-bold text-[#091C26]">Provision New Staff Account</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
          <div>
            <label htmlFor="st-fullname" className="block text-xs font-semibold text-[#091C26] mb-1">Full Name *</label>
            <input
              id="st-fullname"
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Dr. Meera Iyer"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[42px]"
            />
          </div>
          <div>
            <label htmlFor="st-username" className="block text-xs font-semibold text-[#091C26] mb-1">Username *</label>
            <input
              id="st-username"
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="dr.meera"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[42px]"
            />
          </div>
          <div>
            <label htmlFor="st-role" className="block text-xs font-semibold text-[#091C26] mb-1">Assigned Role *</label>
            <select
              id="st-role"
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
              className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[42px]"
            >
              <option value="nurse">Triage Nurse (nurse)</option>
              <option value="doctor">Physician (doctor)</option>
              <option value="reception">Reception Staff (reception)</option>
              <option value="admin">Hospital Admin (admin)</option>
            </select>
          </div>
          <div>
            <label htmlFor="st-id" className="block text-xs font-semibold text-[#091C26] mb-1">Staff ID</label>
            <input
              id="st-id"
              type="text"
              value={staffId}
              onChange={(e) => setStaffId(e.target.value)}
              placeholder="MNX-DOC-215"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[42px]"
            />
          </div>
          <div>
            <label htmlFor="st-email" className="block text-xs font-semibold text-[#091C26] mb-1">Hospital Email</label>
            <input
              id="st-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="meera.iyer@mednex.org"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[42px]"
            />
          </div>
          <div>
            <label htmlFor="st-pw" className="block text-xs font-semibold text-[#091C26] mb-1">Initial Password (8+ chars) *</label>
            <input
              id="st-pw"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 8 characters"
              className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2 text-xs min-h-[42px]"
            />
          </div>
        </div>

        {role === "doctor" && (
          <div className="space-y-1.5">
            <p className="text-xs font-semibold text-[#091C26]">Authorized Departments for Doctor</p>
            <div className="flex flex-wrap gap-2">
              {departments.map((d) => {
                const checked = selectedDepts.includes(d.name);
                return (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => toggleDept(selectedDepts, setSelectedDepts, d.name)}
                    className={`rounded-full px-3 py-1.5 text-xs font-semibold border transition-colors ${
                      checked
                        ? "bg-[#075E63] text-white border-[#075E63]"
                        : "bg-white text-[#425864] border-[#D5DFE5]"
                    }`}
                  >
                    {d.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <button
          type="submit"
          disabled={creating}
          className="rounded-full bg-[#091C26] text-white px-5 py-2.5 text-xs font-semibold hover:bg-[#075E63] min-h-[42px]"
        >
          {creating ? "Creating Account..." : "Create Staff Account"}
        </button>
      </form>

      {/* Staff Roster Table */}
      <section className="liquid-glass-solid rounded-3xl p-5 sm:p-6 space-y-4">
        <h2 className="font-display text-base font-bold text-[#091C26]">Hospital Accounts ({staff.length})</h2>
        {loading ? (
          <TableSkeleton rows={5} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#D5DFE5] text-[11px] uppercase tracking-wider text-[#425864]">
                  <th className="py-3 pr-3">Staff Member</th>
                  <th className="py-3 px-3">Role</th>
                  <th className="py-3 px-3">Authorized Departments</th>
                  <th className="py-3 px-3">Scope</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 pl-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#D5DFE5]/70">
                {staff.map((m) => (
                  <tr key={m.id} className="hover:bg-white/60">
                    <td className="py-3 pr-3">
                      <p className="font-semibold text-[#091C26]">{m.full_name}</p>
                      <p className="text-[11px] text-[#425864]">
                        {m.staff_id || m.username} {m.email ? `· ${m.email}` : ""}
                      </p>
                    </td>
                    <td className="py-3 px-3">
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#EAF6FA] border border-[#80DDD5] px-2.5 py-0.5 font-semibold text-[#075E63] capitalize">
                        <Shield className="h-3 w-3" aria-hidden="true" />
                        {m.role}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-[#425864]">
                      {m.role === "doctor"
                        ? (m.assigned_departments || []).join(", ") || "None assigned"
                        : "Role-wide"}
                    </td>
                    <td className="py-3 px-3">
                      <span className="text-[11px] font-medium text-[#425864]">
                        {m.is_demo_account ? "Synthetic Demo" : "Hospital Staff"}
                      </span>
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`inline-flex items-center gap-1 font-semibold ${
                          m.is_active ? "text-[#075E63]" : "text-red-700"
                        }`}
                      >
                        {m.is_active ? <UserCheck className="h-3.5 w-3.5" /> : <UserX className="h-3.5 w-3.5" />}
                        {m.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td className="py-3 pl-3 text-right space-x-2">
                      {m.role === "doctor" && (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingDoctor(m);
                            setEditDepts(m.assigned_departments || []);
                          }}
                          className="rounded-full border border-[#D5DFE5] bg-white px-3 py-1 font-semibold text-[#091C26] hover:border-[#075E63]"
                        >
                          Departments
                        </button>
                      )}
                      {!m.is_demo_account && (
                        <button
                          type="button"
                          onClick={() => setResetTarget(m)}
                          className="inline-flex items-center gap-1 rounded-full border border-[#D5DFE5] bg-white px-3 py-1 font-semibold text-[#091C26] hover:border-[#075E63]"
                        >
                          <KeyRound className="h-3 w-3" aria-hidden="true" />
                          <span>Reset PW</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleToggleActive(m)}
                        className="rounded-full border border-[#D5DFE5] bg-white px-3 py-1 font-semibold text-[#425864] hover:text-[#091C26]"
                      >
                        {m.is_active ? "Disable" : "Enable"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Edit Doctor Departments Modal */}
      {editingDoctor && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#091C26]/35 backdrop-blur-sm"
        >
          <div className="liquid-glass-solid rounded-3xl max-w-md w-full p-6 space-y-4">
            <h3 className="font-display text-lg font-bold text-[#091C26]">
              Assign Departments — {editingDoctor.full_name}
            </h3>
            <div className="flex flex-wrap gap-2">
              {departments.map((d) => {
                const checked = editDepts.includes(d.name);
                return (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => toggleDept(editDepts, setEditDepts, d.name)}
                    className={`rounded-full px-3.5 py-2 text-xs font-semibold border ${
                      checked
                        ? "bg-[#075E63] text-white border-[#075E63]"
                        : "bg-white text-[#091C26] border-[#D5DFE5]"
                    }`}
                  >
                    {d.name}
                  </button>
                );
              })}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingDoctor(null)}
                className="rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSaveDoctorDepts}
                className="rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold"
              >
                Save Assignments
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Password Reset Modal */}
      {resetTarget && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#091C26]/35 backdrop-blur-sm"
        >
          <form onSubmit={handleResetPassword} className="liquid-glass-solid rounded-3xl max-w-md w-full p-6 space-y-4">
            <h3 className="font-display text-lg font-bold text-[#091C26]">
              Reset Password — {resetTarget.full_name}
            </h3>
            <div>
              <label htmlFor="reset-pw-input" className="block text-xs font-semibold text-[#091C26] mb-1">
                New Password (minimum 8 characters)
              </label>
              <input
                id="reset-pw-input"
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-xl border border-[#D5DFE5] bg-white px-3.5 py-2.5 text-sm"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setResetTarget(null);
                  setNewPassword("");
                }}
                className="rounded-full border border-[#D5DFE5] bg-white px-4 py-2 text-xs font-semibold"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-full bg-[#091C26] text-white px-4 py-2 text-xs font-semibold">
                Apply Password Reset
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
