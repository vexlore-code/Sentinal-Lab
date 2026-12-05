export interface ScenarioMeta {
  id: string;
  title: string;
  part: 'part1' | 'part2' | 'variant' | 'agentic';
  requirement?: string;
  supports_corrected?: boolean;
  requirements?: string[];
  decisions?: number[];
  counts?: Record<string, any>;
}

export interface SnapshotRun {
  meta: ScenarioMeta;
  incident: any;
  trajectory: any[];
  history: any[];
  pir: string;
  part1_indicator?: any;
  chart?: any;
}

export interface DemoSnapshot {
  generated_by: string;
  services: any[];
  slo_config: any;
  agent_config: any;
  openslo_yaml: string;
  prometheus_rules_yaml: string;
  scenarios: ScenarioMeta[];
  runs: Record<string, SnapshotRun>;
  calibration: any;
  meta_telemetry: any;
  gitops_prs?: any;
}
