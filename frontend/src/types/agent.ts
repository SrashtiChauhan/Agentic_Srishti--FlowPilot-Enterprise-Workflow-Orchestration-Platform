
export type AgentProvider = "ollama" | "huggingface" | "mistral";

export type AgentRiskScore = "low" | "medium" | "high" | "critical";

export type AgentOutputFormat = "text" | "json";

export interface Agent {
  id: string;
  name: string;
  description: string;
  provider: AgentProvider;
  model_name: string;
  system_prompt: string;
  temperature: number;
  tool_bindings: string[];
  risk_score: AgentRiskScore;
  output_format: AgentOutputFormat;
}

export interface AgentInput {
  name: string;
  description?: string;
  provider: AgentProvider;
  model_name: string;
  system_prompt: string;
  temperature: number;
  tool_bindings: string[];
  risk_score: AgentRiskScore;
  output_format: AgentOutputFormat;
}
