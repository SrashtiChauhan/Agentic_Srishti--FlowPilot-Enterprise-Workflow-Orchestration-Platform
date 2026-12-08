
"use client";

import { useRef, useState } from "react";

import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
  type OnConnect,
  type OnEdgesChange,
  type OnNodesChange,
  type NodeMouseHandler,
  type ReactFlowInstance,
} from "@xyflow/react";

import "@xyflow/react/dist/style.css";
import WorkflowNode from "./WorkflowNode";

const nodeTypes = {
  workflowNode: WorkflowNode,
};

interface WorkflowCanvasProps {
  nodes: Node[];
  edges: Edge[];
  onNodesChange: OnNodesChange;
  onEdgesChange: OnEdgesChange;
  onConnect: OnConnect;
  onNodeClick: NodeMouseHandler;
  onInit?: (instance: ReactFlowInstance) => void;
}

export default function WorkflowCanvas({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  onConnect,
  onNodeClick,
  onInit,
}: WorkflowCanvasProps) {
  const [canvasHeight, setCanvasHeight] = useState(600);

  const resizeStartY = useRef(0);
  const resizeStartHeight = useRef(600);

  const handlePointerDown = (
    event: React.PointerEvent<HTMLDivElement>
  ) => {
    resizeStartY.current = event.clientY;
    resizeStartHeight.current = canvasHeight;

    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (
    event: React.PointerEvent<HTMLDivElement>
  ) => {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;

    const difference = resizeStartY.current - event.clientY;

    const newHeight = resizeStartHeight.current + difference;

    setCanvasHeight(Math.min(Math.max(newHeight, 400), 1200));
  };

  const handlePointerUp = (
    event: React.PointerEvent<HTMLDivElement>
  ) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  };

  return (
    <div
      style={{ height: `${canvasHeight}px` }}
      className="relative h-full min-h-[600px] w-full rounded-xl border border-slate-700"
    >
      {/* Top resize handle */}
      <div
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        className="absolute left-0 top-0 z-30 h-2 w-full cursor-ns-resize"
        style={{ touchAction: "none" }}
        title="Drag up or down to resize canvas"
      />

      <div className="h-full min-h-[400px] w-full">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onNodeClick={onNodeClick}
          onInit={onInit}
          nodeTypes={nodeTypes}
          fitView
          colorMode="dark"
        >
          <Background gap={20} size={1} />
          <Controls position="bottom-left" />
          <MiniMap
            className="!bg-slate-900 !border !border-slate-700"
            nodeColor="#475569"
            maskColor="rgba(2, 6, 23, 0.7)"
          />
        </ReactFlow>
      </div>
    </div>
  );
}
