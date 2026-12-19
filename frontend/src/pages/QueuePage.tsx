import React from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { QueuePanel } from "../components/workspace/QueuePanel";

export const QueuePage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const deptParam = searchParams.get("department") || "All";
  const initialView = searchParams.get("view") === "tv" ? "tv" : "queue";

  const handleViewChange = (next: "queue" | "tv") => {
    const params = new URLSearchParams(searchParams);
    if (next === "tv") params.set("view", "tv");
    else params.delete("view");
    setSearchParams(params, { replace: true });
  };

  return (
    <div className="liquid-glass-solid rounded-[28px] p-4 sm:p-6 w-full max-w-full overflow-hidden">
      <QueuePanel
        initialDeptFilter={deptParam}
        initialView={initialView}
        onViewChange={handleViewChange}
        onInspectAssessment={(pid) =>
          navigate(pid !== null && !Number.isNaN(Number(pid)) ? `/workspace/triage/${pid}` : "/workspace/triage")
        }
        onQueueUpdated={() => {}}
      />
    </div>
  );
};
