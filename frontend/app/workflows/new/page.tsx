"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  addEdge,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
  type NodeMouseHandler,
  type ReactFlowInstance,
} from "@xyflow/react";

import WorkflowCanvas from "@/components/workflow/WorkflowCanvas";
import {
  createWorkflow,
  getWorkflow,
  updateWorkflow,
  runWorkflow,
  type WorkflowRunResponse,
} from "@/lib/api";
import NodeInspector from "@/components/workflow/NodeInspector";
import { useWorkflowStore } from "@/store/workflowStore";
import type { WorkflowNodeType } from "@/types/workflow";

const initialNodes: Node[] = [];
const initialEdges: Edge[] = [];

export default function NewWorkflowPage() {
  const updateNodeInStore = useWorkflowStore((state) => state.updateNode);
  const addNodeToStore = useWorkflowStore((state) => state.addNode);
  const setEdgesInStore = useWorkflowStore((state) => state.setEdges);
  const removeNodeFromStore = useWorkflowStore((state) => state.removeNode);
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);
  const [selectedNode, setSelectedNode] = useState<Node | null>(null);
  const [isSaved, setIsSaved] = useState(false);
  const [workflowName, setWorkflowName] = useState("Untitled Workflow");
  const [savedWorkflowId, setSavedWorkflowId] = useState<string | null>(null);
  const [initialInput, setInitialInput] = useState("");
  const [isRunning, setIsRunning] = useState(false);
  const [executionResult, setExecutionResult] =
    useState<WorkflowRunResponse | null>(null);
  const [executionError, setExecutionError] = useState<string | null>(null);
  const [reactFlowInstance, setReactFlowInstance] =
    useState<ReactFlowInstance | null>(null);

  useEffect(() => {
    async function loadWorkflow() {
      const params = new URLSearchParams(window.location.search);
      const workflowId = params.get("workflowId");

      // If a workflow ID is in the URL, load that workflow from the backend.
      if (workflowId) {
        try {
          const response = await getWorkflow(workflowId);

          if (
            !response ||
            response.message === "Workflow not found" ||
            !Array.isArray(response.nodes) ||
            !Array.isArray(response.edges)
          ) {
            throw new Error("The requested workflow could not be found.");
          }

          const loadedNodes: Node[] = response.nodes.map(
            (node: {
              id: string;
              type: WorkflowNodeType;
              title: string;
              subtitle?: string;
              position: { x: number; y: number };
              status:
                | "idle"
                | "running"
                | "completed"
                | "failed"
                | "waiting_approval";
              config?: Record<string, unknown>;
            }) => ({
              id: node.id,
              type: "workflowNode",
              position: node.position,
              data: {
                title: node.title,
                subtitle: node.subtitle,
                type: node.type,
                status: node.status,
                config: node.config ?? {},
              },
            }),
          );

          const loadedEdges: Edge[] = response.edges.map(
            (edge: { id: string; source: string; target: string }) => ({
              id: edge.id,
              source: edge.source,
              target: edge.target,
            }),
          );

          setWorkflowName(response.name);
          setSavedWorkflowId(response.id);
          setNodes(loadedNodes);
          setEdges(loadedEdges);

          // Zustand stores FlowPilot's node format, not React Flow's format.
          useWorkflowStore.getState().setNodes(
            response.nodes.map(
              (node: {
                id: string;
                type: WorkflowNodeType;
                title: string;
                subtitle?: string;
                position: { x: number; y: number };
                status:
                  | "idle"
                  | "running"
                  | "completed"
                  | "failed"
                  | "waiting_approval";
                config?: Record<string, unknown>;
              }) => ({
                id: node.id,
                type: node.type,
                title: node.title,
                subtitle: node.subtitle,
                position: node.position,
                status: node.status,
                config: node.config ?? {},
              }),
            ),
          );

          useWorkflowStore.getState().setEdges(loadedEdges);

          localStorage.setItem(
            "flowpilot-workflow-draft",
            JSON.stringify({
              name: response.name,
              nodes: loadedNodes,
              edges: loadedEdges,
              workflowId: response.id,
            }),
          );

          console.log("Workflow loaded from database:", response);
        } catch (error) {
          console.error("Failed to load workflow from database:", error);
        }

        return;
      }

      // No workflow ID: initialize a fresh workflow.
      setWorkflowName("Untitled Workflow");
      setSavedWorkflowId(null);

      setNodes([]);
      setEdges([]);

      useWorkflowStore.getState().setNodes([]);
      useWorkflowStore.getState().setEdges([]);

      setSelectedNode(null);
    }

    void loadWorkflow();
  }, [setNodes, setEdges]);

  const onNodeClick: NodeMouseHandler = useCallback((_event, node) => {
    setSelectedNode(node);
    console.log("Selected node:", node);
  }, []);

  const onNodesChangeWithStore = useCallback(
    (changes: Parameters<typeof onNodesChange>[0]) => {
      onNodesChange(changes);

      changes.forEach((change) => {
        if (change.type === "remove") {
          removeNodeFromStore(change.id);
        }

        if (change.type === "position" && change.position) {
          updateNodeInStore(change.id, {
            position: {
              x: change.position.x,
              y: change.position.y,
            },
          });
        }
      });
    },
    [onNodesChange, removeNodeFromStore, updateNodeInStore],
  );

  const updateNode = useCallback(
    (nodeId: string, updates: Record<string, unknown>) => {
      updateNodeInStore(nodeId, updates);
      setNodes((currentNodes) =>
        currentNodes.map((node) =>
          node.id === nodeId
            ? {
                ...node,
                data: {
                  ...node.data,
                  ...updates,
                },
              }
            : node,
        ),
      );

      setSelectedNode((currentNode) =>
        currentNode && currentNode.id === nodeId
          ? {
              ...currentNode,
              data: {
                ...currentNode.data,
                ...updates,
              },
            }
          : currentNode,
      );
    },
    [setNodes, updateNodeInStore],
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      setEdges((currentEdges) => {
        const updatedEdges = addEdge(connection, currentEdges);

        setEdgesInStore(
          updatedEdges.map((edge) => ({
            id: edge.id,
            source: edge.source,
            target: edge.target,
          })),
        );

        return updatedEdges;
      });
    },
    [setEdges, setEdgesInStore],
  );
  const onEdgesChangeWithStore = useCallback(
    (changes: Parameters<typeof onEdgesChange>[0]) => {
      onEdgesChange(changes);

      const removedEdgeIds = new Set(
        changes
          .filter((change) => change.type === "remove")
          .map((change) => change.id),
      );

      if (removedEdgeIds.size > 0) {
        setEdgesInStore(
          edges
            .filter((edge) => !removedEdgeIds.has(edge.id))
            .map((edge) => ({
              id: edge.id,
              source: edge.source,
              target: edge.target,
            })),
        );
      }
    },
    [edges, onEdgesChange, setEdgesInStore],
  );

  const saveWorkflow = async () => {
    try {
      const workflowData = {
        name: workflowName,
        description: "Workflow created from FlowPilot editor",
        status: "Draft" as const,
        nodes,
        edges,
      };
      let workflowIdToSave = savedWorkflowId;
      if (workflowIdToSave) {
        const updatedWorkflow = await updateWorkflow(
          workflowIdToSave,
          workflowData,
        );

        console.log("Workflow updated in database:", updatedWorkflow);
      } else {
        const createdWorkflow = await createWorkflow(workflowData);

        setSavedWorkflowId(createdWorkflow.id);
        workflowIdToSave = createdWorkflow.id;
        localStorage.setItem(
          "flowpilot-workflow-draft",
          JSON.stringify({
            nodes,
            edges,
            name: workflowName,
            workflowId: createdWorkflow.id,
          }),
        );

        console.log("Workflow saved to database:", createdWorkflow);
      }

      localStorage.setItem(
        "flowpilot-workflow-draft",
        JSON.stringify({
          nodes,
          edges,
          name: workflowName,
          workflowId: workflowIdToSave ?? undefined,
        }),
      );

      setIsSaved(true);
      setTimeout(() => setIsSaved(false), 2000);
    } catch (error) {
      console.error("Failed to save workflow:", error);
    }
  };

  const handleRunWorkflow = async () => {
    if (!savedWorkflowId) {
      setExecutionError("Please save the workflow before running it.");
      return;
    }

    if (!initialInput.trim()) {
      setExecutionError("Please enter an input before running the workflow.");
      return;
    }

    setIsRunning(true);
    setExecutionError(null);
    setExecutionResult(null);

    try {
      const result = await runWorkflow(savedWorkflowId, initialInput.trim());

      setExecutionResult(result);
      console.log("Workflow execution completed:", result);
    } catch (error) {
      setExecutionError(
        error instanceof Error ? error.message : "Workflow execution failed.",
      );
    } finally {
      setIsRunning(false);
    }
  };

  const addWorkflowNode = (type: WorkflowNodeType, title: string) => {
    if (!reactFlowInstance) {
      return;
    }

    const position = reactFlowInstance.screenToFlowPosition({
      x: window.innerWidth / 2 - 110,
      y: window.innerHeight / 2 - 70,
    });

    const newNode: Node = {
      id: `${type}-${Date.now()}`,
      type: "workflowNode",
      position,
      data: {
        title,
        subtitle: `Configure your ${title.toLowerCase()} node`,
        type,
        status: "idle",
        config: {},
      },
    };

    addNodeToStore({
      id: newNode.id,
      type,
      title,
      subtitle: `Configure your ${title.toLowerCase()} node`,
      position: newNode.position,
      status: "idle",
      config: {},
    });

    setNodes((currentNodes) => [...currentNodes, newNode]);
  };

  return (
    <main className="flex h-screen flex-col overflow-hidden bg-slate-950 text-white">
      {/* Header */}
      <header className="flex min-h-20 shrink-0 items-center justify-between border-b border-slate-800 bg-slate-950 px-6 py-3">
        <div>
          <Link
            href="/"
            className="text-sm text-cyan-400 transition hover:text-cyan-300"
          >
            ← Back to Dashboard
          </Link>

          <h1 className="mt-1 text-lg font-extrabold tracking-tight text-white">
            Create New Workflow
          </h1>
          <input
            type="text"
            value={workflowName}
            onChange={(event) => setWorkflowName(event.target.value)}
            className="mt-2 w-72 rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white outline-none placeholder:text-slate-500 focus:border-cyan-400"
            placeholder="Workflow name"
          />
        </div>

        <button
          onClick={saveWorkflow}
          className="rounded-lg bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
        >
          {isSaved ? "Saved ✓" : "Save Workflow"}
        </button>
      </header>

            {/* Workflow Execution Panel */}
      <section className="shrink-0 border-b border-slate-800 bg-slate-900/70 px-6 py-4">
        <div className="flex flex-wrap items-end gap-4">
          <div className="min-w-64 flex-1">
            <label
              htmlFor="workflow-input"
              className="mb-2 block text-sm font-semibold text-slate-300"
            >
              Workflow Input
            </label>

            <textarea
              id="workflow-input"
              value={initialInput}
              onChange={(event) => setInitialInput(event.target.value)}
              placeholder="Enter the input that should start your workflow..."
              rows={2}
              className="w-full resize-y rounded-lg border border-slate-700 bg-slate-950 px-4 py-3 text-sm text-white outline-none placeholder:text-slate-500 focus:border-cyan-400"
            />
          </div>

          <button
            onClick={handleRunWorkflow}
            disabled={!savedWorkflowId || isRunning}
            className="rounded-lg bg-emerald-500 px-6 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {isRunning ? "Running..." : "▶ Run Workflow"}
          </button>
        </div>

        {executionError && (
          <p className="mt-3 text-sm text-rose-400">
            {executionError}
          </p>
        )}

        {executionResult && (
         <div className="mt-4 max-h-48 overflow-y-auto rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4">
            <p className="text-sm font-semibold text-emerald-400">
              Workflow completed successfully
            </p>

            <p className="mt-2 whitespace-pre-wrap text-sm text-slate-200">
              {executionResult.final_output}
            </p>
          </div>
        )}
      </section>

      {/* Main Workflow Workspace */}
      <div className="flex min-h-0 flex-1">
        {/* Node Sidebar */}
        <aside className="w-64 shrink-0 border-r border-slate-800 bg-slate-900/80 p-5 backdrop-blur-md">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Node Palette
            </p>

            <p className="mt-2 text-xs text-slate-500">
              Add components to build your workflow.
            </p>
          </div>

          <div className="mt-6 space-y-3">
            <button
              onClick={() => addWorkflowNode("trigger", "Trigger")}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-4 py-3 text-left text-sm font-medium transition hover:border-amber-400/50 hover:bg-slate-800"
            >
              <span className="text-amber-400">●</span>
              <span className="ml-3">Trigger</span>
            </button>

            <button
              onClick={() => addWorkflowNode("agent", "AI Agent")}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-4 py-3 text-left text-sm font-medium transition hover:border-cyan-400/50 hover:bg-slate-800"
            >
              <span className="text-cyan-400">●</span>
              <span className="ml-3">AI Agent</span>
            </button>

            <button
              onClick={() => addWorkflowNode("condition", "Condition")}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-4 py-3 text-left text-sm font-medium transition hover:border-purple-400/50 hover:bg-slate-800"
            >
              <span className="text-purple-400">●</span>
              <span className="ml-3">Condition</span>
            </button>

            <button
              onClick={() => addWorkflowNode("hitl", "Approval Request")}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-4 py-3 text-left text-sm font-medium transition hover:border-rose-400/50 hover:bg-slate-800"
            >
              <span className="text-rose-400">●</span>
              <span className="ml-3">HITL Approval</span>
            </button>

            <button
              onClick={() => addWorkflowNode("action", "Action")}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-4 py-3 text-left text-sm font-medium transition hover:border-emerald-400/50 hover:bg-slate-800"
            >
              <span className="text-emerald-400">●</span>
              <span className="ml-3">Action</span>
            </button>
          </div>
        </aside>

        {/* Full Canvas */}
        <section className="relative min-h-0 min-w-0 flex-1 h-full">
          <WorkflowCanvas
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChangeWithStore}
            onEdgesChange={onEdgesChangeWithStore}
            onConnect={onConnect}
            onNodeClick={onNodeClick}
            onInit={setReactFlowInstance}
          />

          {/* Canvas information */}
          <div className="pointer-events-none absolute left-5 top-4 z-10">
            <p className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Workflow Canvas
            </p>

            <p className="mt-1 text-xs text-slate-500">
              {nodes.length} nodes · {edges.length} connections
            </p>
          </div>
        </section>
        <NodeInspector node={selectedNode} onUpdateNode={updateNode} />
      </div>
    </main>
  );
}
