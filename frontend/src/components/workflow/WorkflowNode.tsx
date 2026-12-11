"use client";

import {
  Handle,
  NodeResizer,
  Position,
  type Node,
  type NodeProps,
} from "@xyflow/react";

type WorkflowNodeData = {
  title: string;
  subtitle?: string;
  type: string;
  status: "idle" | "running" | "completed" | "failed" | "waiting_approval";
  riskAssessment?: {
    level: "low" | "medium" | "high" | "critical" | "unknown";
    score: number;
    reason: string;
  };
};

type WorkflowNodeType = Node<WorkflowNodeData>;

const nodeStyles: Record<string, string> = {
  trigger: "border-amber-400/60 shadow-amber-500/10",
  agent: "border-cyan-400/60 shadow-cyan-500/10",
  condition: "border-purple-400/60 shadow-purple-500/10",
  hitl: "border-rose-400/60 shadow-rose-500/10",
  action: "border-emerald-400/60 shadow-emerald-500/10",
};

const badgeStyles: Record<string, string> = {
  trigger: "bg-amber-400/10 text-amber-400",
  agent: "bg-cyan-400/10 text-cyan-400",
  condition: "bg-purple-400/10 text-purple-400",
  hitl: "bg-rose-400/10 text-rose-400",
  action: "bg-emerald-400/10 text-emerald-400",
};

const statusStyles: Record<
  WorkflowNodeData["status"],
  { label: string; className: string }
> = {
  idle: {
    label: "Idle",
    className: "text-slate-500",
  },
  running: {
    label: "Running",
    className: "text-cyan-400 animate-pulse",
  },
  completed: {
    label: "Completed",
    className: "text-emerald-400",
  },
  failed: {
    label: "Failed",
    className: "text-red-400",
  },
  waiting_approval: {
    label: "Waiting Approval",
    className: "text-rose-400 animate-pulse",
  },
};

const riskStyles: Record<
  NonNullable<WorkflowNodeData["riskAssessment"]>["level"],
  string
> = {
  low: "bg-emerald-400/10 text-emerald-400 border-emerald-400/30",
  medium: "bg-yellow-400/10 text-yellow-400 border-yellow-400/30",
  high: "bg-orange-400/10 text-orange-400 border-orange-400/30",
  critical: "bg-red-400/10 text-red-400 border-red-400/30",
  unknown: "bg-slate-400/10 text-slate-400 border-slate-400/30",
};

export default function WorkflowNode({
  data,
  selected,
}: NodeProps<WorkflowNodeType>) {
  const nodeType = data.type ?? "action";
  const status = statusStyles[data.status];

  return (
    <>
      <NodeResizer
        minWidth={220}
        minHeight={140}
        isVisible={selected}
        lineClassName="!border-cyan-400/50"
        handleClassName="!h-2 !w-2 !border-cyan-400 !bg-slate-950"
      />

      <div
        className={`h-full min-w-56 rounded-xl border bg-slate-900/95 p-4 shadow-lg backdrop-blur-md ${
          nodeStyles[nodeType] ?? nodeStyles.action
        }`}
      >
        <Handle
          type="target"
          position={Position.Top}
          className="!h-2 !w-2 !border-0 !bg-slate-400"
        />

        <div
          className={`mb-3 inline-flex rounded-md px-2 py-1 text-[10px] font-bold uppercase tracking-wider ${
            badgeStyles[nodeType] ?? badgeStyles.action
          }`}
        >
          {nodeType}
        </div>

        <h3 className="text-sm font-semibold text-slate-100">{data.title}</h3>

        <p className="mt-1 text-xs text-slate-400">
          {data.subtitle ?? "Workflow node"}
        </p>

        <div className="mt-3 border-t border-slate-800 pt-3 space-y-2">
          <span className={`block font-mono text-[11px] ${status.className}`}>
            Status: {status.label}
          </span>

          {data.riskAssessment && (
            <div
              title={data.riskAssessment.reason}
              className={`inline-flex items-center gap-2 rounded-md border px-2 py-1 text-[10px] font-semibold uppercase tracking-wide ${
                riskStyles[data.riskAssessment.level]
              }`}
            >
              <span>Risk: {data.riskAssessment.level}</span>
              <span>{data.riskAssessment.score}/100</span>
            </div>
          )}
        </div>

        <Handle
          type="source"
          position={Position.Bottom}
          className="!h-2 !w-2 !border-0 !bg-slate-400"
        />
      </div>
    </>
  );
}
