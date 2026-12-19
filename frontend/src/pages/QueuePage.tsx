import React from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { QueuePanel } from "../components/workspace/QueuePanel";

export const QueuePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const deptParam = searchParams.get("department") || "All";

  return (
    <div className="liquid-glass-solid rounded-[28px] p-4 sm:p-6 w-full max-w-full overflow-hidden">
      <QueuePanel
        initialDeptFilter={deptParam}
        onInspectAssessment={(pid) =>
          navigate(pid !== null && !Number.isNaN(Number(pid)) ? `/workspace/triage/${pid}` : "/workspace/triage")
        }
        onQueueUpdated={() => {}}
      />
    </div>
  );
};
