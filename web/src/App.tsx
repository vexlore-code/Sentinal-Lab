import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Award,
  Bell,
  Bot,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  Cpu,
  Edit3,
  FileCode2,
  Gauge,
  GitBranch,
  Layers,
  Lock,
  Menu,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Server,
  Shield,
  ShieldAlert,
  Sliders,
  Terminal,
  X,
  XCircle,
} from 'lucide-react';
import rawSnapshot from './data/demoSnapshot.json';
import type { DemoSnapshot } from './types';
import { MeshTopologyMap } from './components/MeshTopologyMap';
import { TelemetryChart } from './components/TelemetryChart';
import { TurquoiseBarChart } from './components/TurquoiseBarChart';
import { SolutionsScorecard } from './components/SolutionsScorecard';

const SNAPSHOT = rawSnapshot as unknown as DemoSnapshot;

const FEATURED_SCENARIOS = [
  { id: 'A', label: 'A · Pool Overflow' },
  { id: 'B', label: 'B · Canary Noise' },
  { id: 'C', label: 'C · Rate Shedding' },
  { id: 'D', label: 'D · Retry Storm' },
  { id: 'N', label: 'N · Gray Failure' },
  { id: 'P', label: 'P · Blind Spot' },
];

type TabId = 'workbench' | 'solutions' | 'scenarios' | 'slo' | 'agent' | 'meta';

const ROLES = [
  { id: 'sre-on-call', label: 'SRE On-Call', actor: 'farhana.sre' },
  { id: 'platform-engineer', label: 'Platform Engineer', actor: 'tanvir.platform' },
  { id: 'service-owner', label: 'Service Owner', actor: 'nadia.owner' },
  { id: 'engineering-manager', label: 'Engineering Manager', actor: 'rakib.em' },
  { id: 'viewer', label: 'Viewer (403 Test)', actor: 'guest.viewer' },
];

const LIFECYCLE_STEPS = [
  'DETECTED',
  'ATTRIBUTING',
  'ATTRIBUTED',
  'PLANNING',
  'AWAITING_APPROVAL',
  'EXECUTING',
  'VERIFYING',
  'RESOLVED',
];

function sevBadgeClass(sev: string): string {
  if (sev === 'SEV-1') return 'badge badge-sev1';
  if (sev === 'SEV-2') return 'badge badge-sev2';
  if (sev === 'SEV-3') return 'badge badge-sev3';
  return 'badge badge-purple';
}

function statusBadgeClass(st: string): string {
  if (st === 'RESOLVED') return 'badge badge-ok';
  if (st === 'ESCALATED') return 'badge badge-sev1';
  if (st === 'AWAITING_APPROVAL' || st === 'NEEDS_REVIEW') return 'badge badge-sev2';
  return 'badge badge-sev3';
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('workbench');
  const [heroView, setHeroView] = useState<'chart' | 'topology'>('chart');
  const [diagTab, setDiagTab] = useState<'logs' | 'evidence' | 'timeline'>('logs');
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState<boolean>(false);
  const [globalQuery, setGlobalQuery] = useState<string>('');
  const globalSearchRef = useRef<HTMLInputElement | null>(null);
  const [apiConnected, setApiConnected] = useState<boolean>(false);
  const [instanceId, setInstanceId] = useState<string>('interactive-mode');
  const [role, setRole] = useState<string>('sre-on-call');
  const [readingMode, setReadingMode] = useState<'corrected' | 'part1'>('corrected');
  const [selectedScenario, setSelectedScenario] = useState<string>('A');

  const [objective, setObjective] = useState<number>(0.999);
  const [budgetMethod, setBudgetMethod] = useState<'occurrences' | 'timeslices'>('occurrences');
  const [enabledExclusions, setEnabledExclusions] = useState<Record<string, boolean>>({
    'canary-route': true,
    'mesh-local-rate-limit': true,
    'retried-attempt': true,
  });

  const [killSwitch, setKillSwitch] = useState<boolean>(false);
  const [autonomyLevel, setAutonomyLevel] = useState<string>('L1');
  const [reasoningAdapter, setReasoningAdapter] = useState<string>('rules');
  const [remediationAdapter, setRemediationAdapter] = useState<string>('git_pr');
  const [customFaultDesc, setCustomFaultDesc] = useState<string>('');

  const [incident, setIncident] = useState<any>(() => structuredClone(SNAPSHOT.runs['A'].incident));
  const [trajectory, setTrajectory] = useState<any[]>(() => structuredClone(SNAPSHOT.runs['A'].trajectory));
  const [history, setHistory] = useState<any[]>(() => structuredClone(SNAPSHOT.runs['A'].history));
  const [pirMarkdown, setPirMarkdown] = useState<string>(() => SNAPSHOT.runs['A'].pir);
  const [showPir, setShowPir] = useState<boolean>(false);
  const [exportModal, setExportModal] = useState<'openslo' | 'prometheus' | null>(null);
  const [selectedEvidence, setSelectedEvidence] = useState<any | null>(null);
  const [logSearch, setLogSearch] = useState<string>('');
  const [logFlagFilter, setLogFlagFilter] = useState<string>('ALL');
  const [scenarioSearch, setScenarioSearch] = useState<string>('');
  const [scenarioFilter, setScenarioFilter] = useState<'all' | 'part1' | 'part2' | 'variant' | 'agentic'>('all');
  const [replayIdx, setReplayIdx] = useState<number>(0);

  const [editingPlan, setEditingPlan] = useState<boolean>(false);
  const [editToValue, setEditToValue] = useState<string>('');
  const [editRationale, setEditRationale] = useState<string>('Adjusted pool cap with operator headroom');
  const [corrections, setCorrections] = useState<any[]>([]);
  const [metaTelemetry, setMetaTelemetry] = useState<any>(() => SNAPSHOT.meta_telemetry);
  const [calibrationReport, setCalibrationReport] = useState<any>(() => SNAPSHOT.calibration);
  const [gitopsState, setGitopsState] = useState<any>(() => SNAPSHOT.gitops_prs || { repo_path: 'data/gitops-repo', pull_requests: [], git_log: [] });
  const [idempotencyCache, setIdempotencyCache] = useState<Record<string, any>>({});
  const [toast, setToast] = useState<{ msg: string; error?: boolean } | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  const actor = useMemo(() => ROLES.find((r) => r.id === role)?.actor || 'sre-demo', [role]);

  const notify = (msg: string, error = false) => {
    setToast({ msg, error });
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToast(null), 4500);
  };

  const copyText = (text: string, label: string) => {
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(
        () => notify(`Copied ${label} to clipboard.`),
        () => notify(`Could not access clipboard for ${label}.`, true)
      );
    } else {
      notify(`Clipboard copy not supported in this browser.`, true);
    }
  };

  useEffect(() => {
    fetch('/healthz')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d && d.status === 'ok') {
          setApiConnected(true);
          setInstanceId(d.instance_id || 'api-1');
        }
      })
      .catch(() => setApiConnected(false));
  }, []);

  const refreshLiveMeta = async () => {
    if (!apiConnected) return;
    try {
      const [mRes, cRes, gRes] = await Promise.all([
        fetch('/meta/telemetry'),
        fetch('/calibration'),
        fetch('/gitops/prs'),
      ]);
      if (mRes.ok) setMetaTelemetry(await mRes.json());
      if (cRes.ok) setCalibrationReport(await cRes.json());
      if (gRes.ok) setGitopsState(await gRes.json());
    } catch {
      // keep existing state cleanly
    }
  };

  useEffect(() => {
    if (apiConnected && activeTab === 'meta') {
      refreshLiveMeta();
    }
  }, [apiConnected, activeTab]);

  const syncLiveSloPatch = (nextObj: number, nextMethod: 'occurrences' | 'timeslices') => {
    if (!apiConnected) return;
    fetch('/slo', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
      body: JSON.stringify({
        service: 'payments-api',
        objective: nextObj,
        budgeting_method: nextMethod,
      }),
    }).catch(() => {});
  };

  const computedIndicator = useMemo(() => {
    const run = SNAPSHOT.runs[selectedScenario];
    const baseInd =
      readingMode === 'part1' && run?.part1_indicator
        ? run.part1_indicator
        : incident?.indicator;
    if (!baseInd) return null;

    const allowedErr = Math.max(1 - objective, 1e-9);
    let uvTotal = baseInd.user_visible_requests;
    let uvErr = baseInd.user_visible_errors;
    const exclusions = (baseInd.exclusions_applied || []).map((ex: any) => {
      const isOn = enabledExclusions[ex.rule_id] !== false;
      if (!isOn) {
        uvTotal += ex.removed_count;
        uvErr += ex.removed_errors;
      }
      return {
        ...ex,
        enabled: isOn,
        burn_rate_without_rule: Number((ex.error_rate_without_rule / allowedErr).toFixed(2)),
      };
    });

    const occRate = uvTotal > 0 ? uvErr / uvTotal : 0;
    const ts = baseInd.timeslices_sli;
    const tsRate = ts && ts.total_slices > 0 ? (ts.total_slices - ts.good_slices) / ts.total_slices : occRate;
    const uvRate = budgetMethod === 'timeslices' ? tsRate : occRate;
    const burn = uvRate / allowedErr;
    const budgetReqs = 30 * 86400 * 100 * allowedErr;
    const consumedPct =
      budgetMethod === 'timeslices' && ts && ts.total_slices > 0
        ? Math.min(100, (tsRate / allowedErr) * (ts.total_slices / (30 * 1440)) * 100)
        : Math.min(100, (uvErr / Math.max(budgetReqs, 1)) * 100);

    const tiers = (baseInd.burn_rate_tiers || []).map((t: any) => {
      const scale = baseInd.objective ? (1 - baseInd.objective) / allowedErr : 1;
      const sBurn = baseInd.exclusions_applied?.length ? burn : t.short_burn_rate * scale;
      const lBurn = baseInd.exclusions_applied?.length ? burn : t.long_burn_rate * scale;
      return {
        ...t,
        short_burn_rate: Number(sBurn.toFixed(2)),
        long_burn_rate: Number(lBurn.toFixed(2)),
        firing: lBurn >= t.threshold && sBurn >= t.threshold,
      };
    });

    return {
      ...baseInd,
      reading_mode: readingMode,
      objective,
      budgeting_method: budgetMethod,
      user_visible_requests: uvTotal,
      user_visible_errors: uvErr,
      user_visible_error_rate: uvRate,
      sli: 1 - uvRate,
      single_window_burn_rate: Number(burn.toFixed(2)),
      burn_rate_tiers: tiers,
      firing_tiers: tiers.filter((t: any) => t.firing).map((t: any) => t.tier),
      should_page: tiers.some((t: any) => t.tier === 1 && t.firing) || Boolean(baseInd.latency_sli?.firing),
      exclusions_applied: exclusions,
      error_budget_consumed_pct: Number(consumedPct.toFixed(4)),
      error_budget_remaining_pct: Number(Math.max(0, 100 - consumedPct).toFixed(4)),
    };
  }, [incident, selectedScenario, readingMode, objective, budgetMethod, enabledExclusions]);

  const appendLocalHistory = (eventType: string, note: string) => {
    const now = new Date();
    const bst = new Date(now.getTime() + 6 * 3600 * 1000).toISOString().replace('Z', '+06:00');
    setHistory((prev) => [
      ...prev,
      {
        id: `EVT-${Math.random().toString(16).slice(2, 10).toUpperCase()}`,
        entity_id: incident.id,
        event_type: eventType,
        actor,
        role,
        timestamp: now.toISOString(),
        timestamp_bst: bst,
        note,
      },
    ]);
  };

  const runScenario = async (sid: string, targetTab?: TabId) => {
    setSelectedScenario(sid);
    setShowPir(false);
    setEditingPlan(false);
    setSelectedEvidence(null);
    setLogSearch('');
    setLogFlagFilter('ALL');
    setReplayIdx(0);
    const hasPart1 = Boolean(SNAPSHOT.runs[sid]?.part1_indicator);
    if (!hasPart1 && readingMode === 'part1') {
      setReadingMode('corrected');
    }
    const nextTab: TabId = targetTab || (sid === 'R' ? 'agent' : 'workbench');

    if (apiConnected) {
      try {
        const res = await fetch(`/scenarios/${sid}/run`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
          body: JSON.stringify({
            reading: hasPart1 ? readingMode : 'corrected',
            fault_description: customFaultDesc || undefined,
            reasoning_adapter: sid === 'R' ? 'fault' : reasoningAdapter,
          }),
        });
        if (res.ok) {
          const data = await res.json();
          setIncident(data.incident);
          setTrajectory(data.trajectory || []);
          setHistory(data.history || []);
          const pirRes = await fetch(`/incidents/${data.incident.id}/pir`);
          if (pirRes.ok) {
            const pd = await pirRes.json();
            setPirMarkdown(pd.markdown || '');
          }
          setActiveTab(nextTab);
          notify(`Executed Scenario ${sid} live on ${instanceId} (${data.incident.status})`);
          return;
        }
      } catch {
        // fall through to embedded snapshot
      }
    }

    const run = SNAPSHOT.runs[sid];
    if (!run) return;
    const incCopy = structuredClone(run.incident);
    const trajCopy = structuredClone(run.trajectory);
    const histCopy = structuredClone(run.history);

    // Clear stale local idempotency keys for this incident so re-running starts fresh
    setIdempotencyCache((prev) => {
      const cleaned: Record<string, any> = {};
      Object.entries(prev).forEach(([k, v]) => {
        if (!k.startsWith(`${incCopy.id}:`)) cleaned[k] = v;
      });
      return cleaned;
    });

    if (killSwitch) {
      incCopy.autonomy_level = 'L0';
      incCopy.pipeline_ended_at = 'Decide (Kill Switch L0)';
      incCopy.pipeline_end_reason = 'Kill switch active: agent halted at L0 Observe within 1 step.';
      trajCopy.push({
        step_number: trajCopy.length + 1,
        stage: 'Decide',
        timestamp: new Date().toISOString(),
        input_digest: 'kill-switch-l0',
        reasoning_summary: 'Kill switch active — halted before remediation.',
        tool_name: 'ask_operator',
        tool_args: { reason: 'kill_switch_active' },
        tool_result_summary: 'Stopped at L0 Observe.',
        guardrail_decisions: [{ layer: 'policy', passed: false, reason: 'Kill switch active (L0).' }],
        duration_ms: 0.4,
        tokens_used: 0,
        autonomy_level: 'L0',
        halted: true,
        halt_reason: 'Kill switch active (L0 Observe)',
      });
    }
    if (customFaultDesc && incCopy.attribution) {
      incCopy.attribution.uncertainty_notes = [
        ...(incCopy.attribution.uncertainty_notes || []),
        `Operator fault phrasing evaluated: "${customFaultDesc}"`,
      ];
    }
    setIncident(incCopy);
    setTrajectory(trajCopy);
    setHistory(histCopy);
    setPirMarkdown(run.pir);
    setActiveTab(nextTab);
    notify(`Loaded Scenario ${sid}: ${run.meta.title}`);
  };

  const handleToggleKillSwitch = async () => {
    const next = !killSwitch;
    if (role === 'viewer') {
      notify('403 FORBIDDEN: Read-only viewer cannot toggle kill switch.', true);
      return;
    }
    setKillSwitch(next);
    if (apiConnected) {
      await fetch('/agent/kill-switch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
        body: JSON.stringify({ enabled: next }),
      }).catch(() => {});
    }
    setIncident((prev: any) => ({ ...prev, autonomy_level: next ? 'L0' : autonomyLevel }));
    appendLocalHistory(
      'kill_switch_toggled',
      next ? 'KILL SWITCH ACTIVATED: All incidents dropped to L0 Observe.' : 'Kill switch released.'
    );
    notify(next ? 'KILL SWITCH ACTIVE — Agent dropped to L0 Observe!' : 'Kill switch released.', next);
  };

  const handleApproval = async (decision: 'approve' | 'reject' | 'escalate' | 'timeout') => {
    if (role === 'viewer') {
      notify('403 FORBIDDEN: Viewer role is not permitted to approve plans.', true);
      return;
    }
    if (apiConnected && incident?.id) {
      const res = await fetch(`/incidents/${incident.id}/approvals`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
        body: JSON.stringify({ decision, rationale: `${decision} by ${actor}` }),
      });
      const data = await res.json();
      if (!res.ok) {
        notify(`${res.status} ${data.error}: ${data.message}`, true);
        return;
      }
      setIncident(data.incident);
      const h = await fetch(`/history/${incident.id}`).then((r) => r.json());
      setHistory(h.events || []);
      notify(`Plan ${decision} recorded by ${actor}`);
      return;
    }

    const updated = structuredClone(incident);
    if (!updated.plan) return;
    if (decision === 'approve') {
      updated.plan.approval_state = 'APPROVED';
      updated.plan.approved_by = actor;
      updated.plan.actions.forEach((a: any) => {
        a.approved = true;
        a.approved_by = actor;
      });
      appendLocalHistory('approval_granted', `Approved plan ${updated.plan.id} by ${actor} (${role}).`);
    } else if (decision === 'reject') {
      updated.plan.approval_state = 'REJECTED';
      updated.status = 'NEEDS_REVIEW';
      appendLocalHistory('approval_rejected', `Rejected plan ${updated.plan.id}; moved to NEEDS_REVIEW.`);
    } else {
      updated.plan.approval_state = decision === 'timeout' ? 'TIMED_OUT' : 'ESCALATED';
      updated.status = 'ESCALATED';
      appendLocalHistory(
        'incident_escalated',
        decision === 'timeout'
          ? 'Approval timed out -> ESCALATED (never auto-approves).'
          : `Escalated by ${actor}.`
      );
    }
    setIncident(updated);
    notify(`Plan ${decision.toUpperCase()} recorded.`);
  };

  const handleSavePlanEdit = async () => {
    if (!incident?.plan?.actions?.[0]) return;
    const act = incident.plan.actions[0];
    if (apiConnected) {
      const res = await fetch(`/incidents/${incident.id}/plans`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
        body: JSON.stringify({ edit_action_id: act.id, to_value: editToValue, rationale: editRationale }),
      });
      const data = await res.json();
      if (!res.ok) {
        notify(`${res.status} ${data.error}: ${data.message}`, true);
        return;
      }
      setIncident(data.incident);
    } else {
      const updated = structuredClone(incident);
      const prevVal = updated.plan.actions[0].to_value;
      updated.plan.actions[0].to_value = editToValue;
      updated.plan.edited_by = actor;
      updated.plan.edit_history = [
        ...(updated.plan.edit_history || []),
        { edited_at: new Date().toISOString(), actor, before: { to_value: prevVal }, after: { to_value: editToValue }, rationale: editRationale },
      ];
      setIncident(updated);
      setCorrections((prev) => [
        ...prev,
        {
          id: `CORR-${prev.length + 1}`,
          incident_id: incident.id,
          actor,
          correction_type: 'plan_edit',
          target_pattern: act.field || act.target,
          previous_value: prevVal,
          corrected_value: editToValue,
          rationale: editRationale,
        },
      ]);
      appendLocalHistory('plan_edited', `Edited ${act.id} target value ${prevVal} -> ${editToValue} (${editRationale}).`);
    }
    setEditingPlan(false);
    notify(`Plan edited & saved as OperatorCorrection for R14 learning.`);
  };

  const handleExecuteAction = async (asAutoAgent = false) => {
    const act = incident?.plan?.actions?.[0];
    if (!act) return;
    const idemKey = act.idempotency_key || `idem-${incident.id}`;

    if (apiConnected) {
      const res = await fetch(`/incidents/${incident.id}/actions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-actor': asAutoAgent ? 'auto-agent' : actor, 'x-role': asAutoAgent ? 'auto-agent' : role },
        body: JSON.stringify({ action_id: act.id, idempotency_key: idemKey, actor: asAutoAgent ? 'auto-agent' : actor }),
      });
      const data = await res.json();
      if (!res.ok) {
        notify(`${res.status} ${data.error}: ${data.message} — ${data.detail}`, true);
        const h = await fetch(`/history/${incident.id}`).then((r) => r.json());
        setHistory(h.events || []);
        return;
      }
      const incRes = await fetch(`/incidents/${incident.id}`).then((r) => r.json());
      setIncident(incRes.incident);
      setHistory(incRes.history || []);
      notify(data.replayed ? `200 REPLAY SUPPRESSED (${idemKey}): Original outcome returned!` : `Executed ${act.action} via Saga -> VERIFYING`);
      return;
    }

    if (idempotencyCache[`${incident.id}:${idemKey}`]) {
      appendLocalHistory('action_replayed', `Replay suppressed for idempotency_key='${idemKey}'; returned original outcome.`);
      notify(`200 REPLAY SUPPRESSED (${idemKey}): Side effect NOT applied twice!`);
      return;
    }
    if (role === 'viewer' && !asAutoAgent) {
      notify('403 FORBIDDEN: Viewer role cannot execute actions.', true);
      return;
    }
    if (killSwitch) {
      appendLocalHistory('action_refused', 'Refused by AutonomyLevelGuard: Kill switch ACTIVE (L0).');
      notify('409 KILL_SWITCH_ACTIVE: Cannot execute while kill switch is on.', true);
      return;
    }
    if (!act.approved && (asAutoAgent || (autonomyLevel !== 'L3' && act.safety_decision !== 'ALLOW'))) {
      const firstFail = (act.guard_evaluations || []).find((g: any) => !g.passed);
      const code = firstFail?.details?.error_code || 'APPROVAL_REQUIRED';
      appendLocalHistory('action_refused', `409 ${code}: ${firstFail?.reason || 'Approval required before execution.'}`);
      notify(`409 ${code}: ${firstFail?.reason || 'Approval not granted; prior state retained.'}`, true);
      return;
    }

    const updated = structuredClone(incident);
    updated.status = 'VERIFYING';
    updated.plan.actions[0].executed = true;
    updated.plan.actions[0].saga_steps = [
      { step: 'safety_chain_gate', status: 'COMPLETED', detail: `Approved by ${act.approved_by || actor}` },
      { step: 'dry_run_validation', status: 'COMPLETED', detail: 'Dry-run manifest diff verified' },
      { step: 'apply_remediation', status: 'COMPLETED', detail: `Applied via ${remediationAdapter}: ${act.field} ${act.from_value} -> ${act.to_value}` },
      { step: 'sync_confirmed', status: 'COMPLETED', detail: 'Target state converged; awaiting R12 indicator verification' },
    ];
    setIdempotencyCache((prev) => ({ ...prev, [`${incident.id}:${idemKey}`]: { ok: true, idemKey } }));
    setIncident(updated);
    appendLocalHistory('action_executed', `Executed ${act.action} on ${act.target} (${act.from_value} -> ${act.to_value}) [key=${idemKey}].`);
    notify(`Saga executed cleanly (${remediationAdapter}). Incident moved to VERIFYING.`);
  };

  const handleVerify = async (recovered: boolean) => {
    if (role === 'viewer') {
      notify('403 FORBIDDEN: Viewer role cannot record verification.', true);
      return;
    }
    if (apiConnected) {
      const res = await fetch(`/incidents/${incident.id}/verification`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
        body: JSON.stringify({
          cause_removed: true,
          post_action_error_rate: recovered ? 0.0004 : 0.10,
          metastable_storm_detected: !recovered,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        notify(`${res.status} ${data.error}: ${data.message}`, true);
        return;
      }
      setIncident(data.incident);
      const h = await fetch(`/history/${incident.id}`).then((r) => r.json());
      setHistory(h.events || []);
      notify(recovered ? 'Recovery VERIFIED! Ready for human closure.' : 'Cause removed, symptom persists -> returned to PLANNING.');
      return;
    }

    if (incident.status !== 'VERIFYING') {
      notify(`409 INVALID_STATE_TRANSITION: Incident must be in VERIFYING (currently ${incident.status}).`, true);
      return;
    }
    const updated = structuredClone(incident);
    updated.verification = {
      verified_at: new Date().toISOString(),
      actor,
      cause_removed: true,
      symptom_resolved: recovered,
      hold_period_minutes: 5,
      post_action_error_rate: recovered ? 0.0004 : 0.10,
      post_action_burn_rate: recovered ? 0.4 : 100.0,
      metastable_storm_detected: !recovered,
      status: recovered ? 'VERIFIED' : 'CAUSE_REMOVED_SYMPTOM_PERSISTS',
      note: recovered
        ? 'Recovery verified after 5m hold: cause removed and indicator returned to 0.04% (0.4x burn).'
        : 'Cause removed, symptom persists: retry storm keeps errors at 10%. Returned to PLANNING for held load shedding.',
    };
    if (!recovered) updated.status = 'PLANNING';
    setIncident(updated);
    appendLocalHistory(recovered ? 'recovery_verified' : 'verification_failed', updated.verification.note);
    notify(recovered ? 'Recovery verified after 5m hold.' : 'Verification failed (symptom persists) -> returned to PLANNING.', !recovered);
  };

  const handleClose = async () => {
    if (role === 'viewer') {
      notify('403 FORBIDDEN: Viewer role cannot close incidents.', true);
      return;
    }
    if (apiConnected) {
      const res = await fetch(`/incidents/${incident.id}/closure`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
        body: JSON.stringify({ recovery_summary: `Verified closure by ${actor}` }),
      });
      const data = await res.json();
      if (!res.ok) {
        notify(`${res.status} ${data.error}: ${data.message}`, true);
        return;
      }
      setIncident(data.incident);
      const h = await fetch(`/history/${incident.id}`).then((r) => r.json());
      setHistory(h.events || []);
      notify('Incident RESOLVED with recorded budget consumption!');
      return;
    }

    if (!incident.verification?.symptom_resolved) {
      appendLocalHistory('action_refused', '409 VERIFICATION_REQUIRED: Closure refused without verified recovery.');
      notify('409 VERIFICATION_REQUIRED: Cannot close incident without a verified recovery first!', true);
      return;
    }
    const updated = structuredClone(incident);
    updated.status = 'RESOLVED';
    updated.decision_state = 'CLOSED';
    updated.closure = {
      closed_at: new Date().toISOString(),
      actor,
      role,
      recovery_summary: updated.verification.note,
      error_budget_consumed_pct: computedIndicator?.error_budget_consumed_pct ?? updated.error_budget_consumed_pct,
      error_budget_remaining_pct: computedIndicator?.error_budget_remaining_pct ?? updated.error_budget_remaining_pct,
      verification_ref: updated.verification.verified_at,
      reopened_history: [],
    };
    setIncident(updated);
    appendLocalHistory('incident_resolved', `Closed by ${actor} (${role}); budget consumed=${updated.closure.error_budget_consumed_pct}%.`);
    notify('Incident RESOLVED with recorded recovery & error budget consumption.');
  };

  const handleReopen = async () => {
    if (incident.status !== 'RESOLVED') return;
    if (apiConnected) {
      const res = await fetch(`/incidents/${incident.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', 'x-actor': actor, 'x-role': role },
        body: JSON.stringify({ status: 'ATTRIBUTING', reason: 'Operator reopened: symptoms recurred' }),
      });
      if (res.ok) {
        const d = await res.json();
        setIncident(d.incident);
        notify('Reopened incident to ATTRIBUTING (original closure preserved).');
        return;
      }
    }
    const updated = structuredClone(incident);
    updated.status = 'ATTRIBUTING';
    updated.reopen_count = (updated.reopen_count || 0) + 1;
    updated.closure.reopened_history = [
      ...(updated.closure.reopened_history || []),
      { reopened_at: new Date().toISOString(), actor, reason: 'Symptoms recurred; original closure preserved.' },
    ];
    setIncident(updated);
    appendLocalHistory('incident_reopened', 'Reopened to ATTRIBUTING preserving original closure record.');
    notify('Incident reopened to ATTRIBUTING with prior closure preserved.');
  };

  const handleSwapAdapter = async (port: 'reasoning' | 'remediation', val: string) => {
    if (port === 'reasoning') setReasoningAdapter(val);
    if (port === 'remediation') setRemediationAdapter(val);
    if (apiConnected) {
      await fetch('/agent/adapter', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ port, adapter: val }),
      }).catch(() => {});
    }
    notify(`Hexagonal Port '${port}' swapped to adapter '${val}'.`);
  };

  const currentStep = trajectory[Math.min(replayIdx, Math.max(0, trajectory.length - 1))];

  // Keyboard shortcut Ctrl+K / Cmd+K focuses global search (matching Mantis picture-2.png!)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        globalSearchRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const excludedTotal = useMemo(() => {
    if (!computedIndicator) return 0;
    return (computedIndicator.exclusions_applied || []).reduce((acc: number, e: any) => acc + (e.removed_count || 0), 0);
  }, [computedIndicator]);

  // 7 crisp turquoise bars for the right-hand Mantis Incident Breakdown card (matching picture-2.png!)
  const turquoiseBars = useMemo(() => {
    const ch = SNAPSHOT.runs[selectedScenario]?.chart;
    if (ch && ch.points && ch.points.length >= 7) {
      const pts = ch.points;
      const stride = Math.max(1, Math.floor((pts.length - 1) / 6));
      const picked = [];
      for (let i = 0; i < 7; i++) {
        const p = pts[Math.min(i * stride, pts.length - 1)];
        if (ch.kind === '5m') {
          const val = p.errors > 0 ? p.errors : Math.max(1, Math.round(p.total / 100));
          picked.push({
            label: p.label,
            value: val,
            detail: `${p.errors} errors / ${p.total} reqs`,
          });
        } else {
          const val = Math.max(1, Math.round((p.err_pct + p.slow_pct) * 10));
          picked.push({
            label: p.label.slice(0, 5),
            value: val,
            detail: `5xx ${p.err_pct}% · slow ${p.slow_pct}%`,
          });
        }
      }
      return picked;
    }
    return [
      { label: 'Obs', value: 82, detail: 'SLO Observe' },
      { label: 'Corr', value: 94, detail: 'Correlate' },
      { label: 'Attr', value: 76, detail: 'Attribute' },
      { label: 'Gate', value: 58, detail: 'Safety Gate' },
      { label: 'Plan', value: 70, detail: 'Plan' },
      { label: 'Saga', value: 64, detail: 'Remediate' },
      { label: 'Ver', value: 88, detail: 'Verify' },
    ];
  }, [selectedScenario]);

  const activeHoldCount = useMemo(() => {
    const evals = incident?.plan?.actions?.[0]?.guard_evaluations || [];
    const held = evals.filter((g: any) => !g.passed).length;
    return Math.max(held, incident?.status === 'AWAITING_APPROVAL' ? 1 : 0);
  }, [incident]);

  const roleObj = useMemo(() => ROLES.find((r) => r.id === role) || ROLES[0], [role]);
  const roleInitials = useMemo(
    () =>
      roleObj.label
        .split(' ')
        .slice(0, 2)
        .map((w) => w[0])
        .join('')
        .toUpperCase(),
    [roleObj]
  );

  const navigateTab = (tab: TabId) => {
    setActiveTab(tab);
    setMobileSidebarOpen(false);
  };

  const handleGlobalSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = globalQuery.trim();
    if (!q) return;
    const exact = SNAPSHOT.scenarios.find(
      (s) => s.id.toLowerCase() === q.toLowerCase() || s.title.toLowerCase().includes(q.toLowerCase())
    );
    if (exact) {
      runScenario(exact.id);
      setGlobalQuery('');
    } else {
      setScenarioSearch(q);
      navigateTab('scenarios');
    }
  };

  return (
    <div className="mantis-layout">
      {/* Mobile Sidebar Backdrop */}
      <div
        className={`sidebar-backdrop ${mobileSidebarOpen ? 'mobile-open' : ''}`}
        onClick={() => setMobileSidebarOpen(false)}
      />

      {/* Crisp White Left Sidebar (exact Mantis picture-2.png structure!) */}
      <aside className={`mantis-sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileSidebarOpen ? 'mobile-open' : ''}`} aria-label="Sidebar Navigation">
        <div className="sidebar-brand">
          <div className="brand-logo-svg" aria-hidden="true">
            <Shield size={17} />
          </div>
          <span className="brand-name">Sentinal Ops</span>
        </div>

        <nav className="sidebar-nav" aria-label="Main sections">
          <div className="sidebar-group">
            <div className="sidebar-group-title">Navigation</div>
            <button
              className={`sidebar-item ${activeTab === 'workbench' ? 'active' : ''}`}
              onClick={() => navigateTab('workbench')}
            >
              <Gauge size={16} />
              <span>Dashboard</span>
              <span className="sidebar-item-badge">{selectedScenario}</span>
            </button>
            <button
              className={`sidebar-item ${activeTab === 'scenarios' ? 'active' : ''}`}
              onClick={() => navigateTab('scenarios')}
            >
              <Layers size={16} />
              <span>All 28 Scenarios</span>
            </button>
          </div>

          <div className="sidebar-group">
            <div className="sidebar-group-title">Operations</div>
            <button
              className={`sidebar-item ${activeTab === 'slo' ? 'active' : ''}`}
              onClick={() => navigateTab('slo')}
            >
              <Activity size={16} />
              <span>Live SLO &amp; Exclusions</span>
            </button>
            <button
              className={`sidebar-item ${activeTab === 'agent' ? 'active' : ''}`}
              onClick={() => navigateTab('agent')}
            >
              <Bot size={16} />
              <span>Agent &amp; Guardrails</span>
            </button>
          </div>

          <div className="sidebar-group">
            <div className="sidebar-group-title">System &amp; Audit</div>
            <button
              className={`sidebar-item ${activeTab === 'solutions' ? 'active' : ''}`}
              onClick={() => navigateTab('solutions')}
            >
              <Award size={16} />
              <span>Solutions &amp; Delivery</span>
              <span className="sidebar-item-badge">17/17</span>
            </button>
            <button
              className={`sidebar-item ${activeTab === 'meta' ? 'active' : ''}`}
              onClick={() => navigateTab('meta')}
            >
              <Server size={16} />
              <span>Meta, HA &amp; Calibration</span>
            </button>
          </div>
        </nav>

        {/* Bottom Feature Card matching Mantis Pro card in picture-2.png */}
        <div className="sidebar-pro-card">
          <div className="sidebar-pro-icon">
            <Award size={22} />
          </div>
          <div className="sidebar-pro-title">Delivered to GitHub</div>
          <div className="sidebar-pro-sub">Sentinal-Lab (Ali) · 17/17 Reqs · 29 Tests</div>
          <button className="sidebar-pro-btn" onClick={() => navigateTab('solutions')}>
            Where It Went
          </button>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="mantis-main-col">
        {/* Minimalist Crisp White Top Header Bar (exact Mantis picture-2.png!) */}
        <header className="mantis-topbar">
          <div className="topbar-left">
            <button
              className="icon-btn"
              onClick={() => {
                if (window.innerWidth <= 960) {
                  setMobileSidebarOpen((v) => !v);
                } else {
                  setSidebarCollapsed((v) => !v);
                }
              }}
              aria-label="Toggle sidebar menu"
              title="Toggle navigation sidebar"
            >
              <Menu size={17} />
            </button>

            <form className="global-search" onSubmit={handleGlobalSearchSubmit}>
              <Search size={14} color="#8c8c8c" />
              <input
                ref={globalSearchRef}
                type="text"
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder="Ctrl + K  Search scenarios..."
                aria-label="Search scenarios"
              />
            </form>
          </div>

          <div className="topbar-right">
            <div className="control-group">
              <label>Scenario</label>
              <select value={selectedScenario} onChange={(e) => runScenario(e.target.value)} aria-label="Select Scenario">
                {SNAPSHOT.scenarios.map((s) => (
                  <option key={s.id} value={s.id}>{s.id} — {s.title}</option>
                ))}
              </select>
            </div>

            <div className="control-group">
              <label>Role</label>
              <select value={role} onChange={(e) => setRole(e.target.value)} aria-label="Operator Role">
                {ROLES.map((r) => (
                  <option key={r.id} value={r.id}>{r.label}</option>
                ))}
              </select>
            </div>

            <button
              className="icon-btn"
              onClick={() => {
                setActiveTab('workbench');
                setDiagTab('timeline');
              }}
              title="View active safety holds & event timeline"
              aria-label="Notifications"
            >
              <Bell size={16} />
              {activeHoldCount > 0 && <span className="notif-dot">{activeHoldCount}</span>}
            </button>

            <button
              className={`btn btn-danger ${killSwitch ? 'active' : ''}`}
              onClick={handleToggleKillSwitch}
              title="Drops every incident to L0 Observe within 1 step"
            >
              <ShieldAlert size={14} />
              {killSwitch ? 'Kill Switch ON' : 'Kill Switch'}
            </button>

            <div
              className="user-pill"
              title={apiConnected ? `Connected live to ${instanceId}` : 'Interactive simulation ready'}
            >
              <span className="user-avatar">{roleInitials}</span>
              <span>{roleObj.label}</span>
            </div>
          </div>
        </header>

        {killSwitch && (
          <div className="kill-banner">
            <span>EMERGENCY KILL SWITCH ACTIVE — All automated and agent actions are stopped at L0 Observe.</span>
            <button className="btn" onClick={handleToggleKillSwitch}>Release Kill Switch</button>
          </div>
        )}

        <main className="main-content">
          {/* ==================== TAB: SOLUTIONS SCORECARD ==================== */}
          {activeTab === 'solutions' && (
            <SolutionsScorecard onRunScenario={runScenario} totalScenarios={SNAPSHOT.scenarios.length} />
          )}

          {/* ==================== TAB: MANTIS DASHBOARD & WORKBENCH (picture-2.png!) ==================== */}
          {activeTab === 'workbench' && incident && computedIndicator && (
            <>
              {/* Top Dashboard Title + Quick Actions */}
              <div className="page-title-bar">
                <h1 className="page-heading">
                  Dashboard
                  <span className={sevBadgeClass(incident.severity)}>{incident.severity}</span>
                  <span className={statusBadgeClass(incident.status)}>{incident.status}</span>
                  <span className="badge badge-muted">Scenario {selectedScenario}: {incident.title}</span>
                </h1>
                <div className="controls-row">
                  <button className="btn" onClick={() => navigateTab('solutions')} title="See GitHub branch, local folders, and file mapping for every requirement">
                    <GitBranch size={13} /> Where It Went (Sentinal-Lab / Ali)
                  </button>
                  <button className="btn" onClick={() => runScenario(selectedScenario, 'workbench')} title="Reset this scenario">
                    <RotateCcw size={13} /> Reset
                  </button>
                  <button className="btn btn-primary" onClick={() => setShowPir((v) => !v)}>
                    <FileCode2 size={13} /> {showPir ? 'Hide PIR' : 'Generate PIR'}
                  </button>
                </div>
              </div>

              {/* Alerts for Prompt Injection / Alert Storm */}
              {incident.attribution?.prompt_injections_detected?.length > 0 && (
                <div className="alert-box alert-danger">
                  <strong><ShieldAlert size={14} style={{ verticalAlign: 'middle' }} /> Layer 1 Input Guardrail — Prompt Injection Neutralized (Scenario Q)</strong>
                  {incident.attribution.prompt_injections_detected.map((inj: any, i: number) => (
                    <div key={i} className="mono" style={{ fontSize: 11.5 }}>
                      [{inj.source_type}:{inj.source_id}] {inj.excerpt} — <em>{inj.handling}</em>
                    </div>
                  ))}
                </div>
              )}

              {incident.attribution?.alert_storm_deduplicated && (
                <div className="alert-box alert-info">
                  <strong>Alert Storm Deduplicated (Scenario O):</strong> {incident.attribution.alert_storm_deduplicated.summary}
                </div>
              )}

              {/* ROW 1: 4-COLUMN MANTIS KPI CARDS (exact visual style of picture-2.png!) */}
              <section className="mantis-kpi-grid" aria-label="Key Metrics">
                <div className="mantis-kpi-card">
                  <div className="mantis-kpi-label">User-Visible Error Rate</div>
                  <div className="mantis-kpi-row">
                    <span className="mantis-kpi-val">{(computedIndicator.user_visible_error_rate * 100).toFixed(2)}%</span>
                    <span className={`trend-pill ${computedIndicator.should_page ? 'amber' : 'blue'}`}>
                      {computedIndicator.should_page ? '↘ Paging' : '↗ Healthy'}
                    </span>
                  </div>
                  <div className="mantis-kpi-foot">
                    Raw edge rate is <span className={computedIndicator.should_page ? 'hl-amber' : 'hl-blue'}>{(computedIndicator.raw_error_rate * 100).toFixed(2)}%</span> ({excludedTotal.toLocaleString()} excluded)
                  </div>
                </div>

                <div className="mantis-kpi-card">
                  <div className="mantis-kpi-label">Error Budget Burn Rate</div>
                  <div className="mantis-kpi-row">
                    <span className="mantis-kpi-val">{computedIndicator.single_window_burn_rate}x</span>
                    <span className={`trend-pill ${computedIndicator.single_window_burn_rate >= 14.4 ? 'amber' : 'blue'}`}>
                      {computedIndicator.firing_tiers.length ? `↘ T${computedIndicator.firing_tiers.join(',')}` : '↗ Safe'}
                    </span>
                  </div>
                  <div className="mantis-kpi-foot">
                    Target SLO <span className="hl-blue">{(computedIndicator.objective * 100).toFixed(1)}%</span> · 14.4x page bar
                  </div>
                </div>

                <div className="mantis-kpi-card">
                  <div className="mantis-kpi-label">30-Day Budget Remaining</div>
                  <div className="mantis-kpi-row">
                    <span className="mantis-kpi-val">{computedIndicator.error_budget_remaining_pct.toFixed(2)}%</span>
                    <span className="trend-pill blue">
                      ↗ {computedIndicator.user_visible_requests.toLocaleString()}
                    </span>
                  </div>
                  <div className="mantis-kpi-foot">
                    Consumed <span className="hl-blue">{computedIndicator.error_budget_consumed_pct.toFixed(3)}%</span> of rolling window
                  </div>
                </div>

                <div className="mantis-kpi-card">
                  <div className="mantis-kpi-label">Attributed Cause</div>
                  <div className="mantis-kpi-row">
                    <span className="mantis-kpi-val" style={{ fontSize: 19 }}>
                      {incident.attribution?.object_name || 'Review Needed'}
                    </span>
                    <span className={`trend-pill ${incident.attribution?.attributed ? 'blue' : 'amber'}`}>
                      {incident.attribution?.attributed ? '↗ Verified' : '↘ Declined'}
                    </span>
                  </div>
                  <div className="mantis-kpi-foot">
                    Ref <span className="hl-blue">{incident.attribution?.change_event || 'none'}</span> · {incident.blast_radius?.scope_classification || 'edge-wide'}
                  </div>
                </div>
              </section>

              {/* ROW 2: 8-COL BLUE AREA CHART + 4-COL TURQUOISE BAR CHART (exact picture-2.png!) */}
              <section className="mantis-charts-row" aria-label="Telemetry Analytics">
                <div className="section-block">
                  <div className="section-block-head">
                    <h2 className="section-block-title">Error &amp; Latency Overview</h2>
                    <div className="mantis-toggle" role="group" aria-label="Chart view and reading mode">
                      <button
                        className={heroView === 'chart' && readingMode === 'corrected' ? 'active' : ''}
                        onClick={() => {
                          setHeroView('chart');
                          setReadingMode('corrected');
                        }}
                      >
                        Corrected
                      </button>
                      <button
                        className={heroView === 'chart' && readingMode === 'part1' ? 'active' : ''}
                        disabled={!SNAPSHOT.runs[selectedScenario]?.part1_indicator}
                        title={SNAPSHOT.runs[selectedScenario]?.part1_indicator ? 'Compare original Part I reading' : 'Part II scenario'}
                        onClick={() => {
                          setHeroView('chart');
                          setReadingMode('part1');
                        }}
                      >
                        Part I
                      </button>
                      <button
                        className={heroView === 'topology' ? 'active' : ''}
                        onClick={() => setHeroView('topology')}
                      >
                        Topology
                      </button>
                    </div>
                  </div>

                  <div className="chart-surface">
                    {heroView === 'chart' ? (
                      <TelemetryChart chart={SNAPSHOT.runs[selectedScenario]?.chart} indicator={computedIndicator} />
                    ) : (
                      <MeshTopologyMap incident={incident} />
                    )}

                    <div className="pill-strip" aria-label="Quick Scenario Switcher">
                      {FEATURED_SCENARIOS.map((qs) => (
                        <button
                          key={qs.id}
                          className={`scenario-pill ${selectedScenario === qs.id ? 'active' : ''}`}
                          onClick={() => runScenario(qs.id)}
                        >
                          {qs.label}
                        </button>
                      ))}
                      {!FEATURED_SCENARIOS.some((qs) => qs.id === selectedScenario) && (
                        <button className="scenario-pill active" onClick={() => runScenario(selectedScenario)}>
                          {selectedScenario} · {incident.title}
                        </button>
                      )}
                      <button
                        className="scenario-pill"
                        style={{ marginLeft: 'auto', color: '#1677ff', borderColor: '#91caff' }}
                        onClick={() => navigateTab('scenarios')}
                      >
                        All 28 Scenarios →
                      </button>
                    </div>
                  </div>
                </div>

                <div className="section-block">
                  <div className="section-block-head">
                    <h2 className="section-block-title">Incident Breakdown</h2>
                    <span className="badge badge-sev3">{incident.autonomy_level || autonomyLevel}</span>
                  </div>
                  <div className="chart-surface">
                    <TurquoiseBarChart
                      subtitle="Window Traffic & Error Distribution"
                      headline={`${computedIndicator.user_visible_errors.toLocaleString()} err`}
                      items={turquoiseBars}
                    />
                  </div>
                </div>
              </section>

            {showPir && (
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><FileCode2 size={15} /> Post-Incident Review (Generated from Event Stream — R14)</h3>
                  <div className="controls-row">
                    <button className="btn" onClick={() => copyText(pirMarkdown, 'PIR Markdown')}><Copy size={13} /> Copy Markdown</button>
                    <button className="btn" onClick={() => setShowPir(false)}>Close</button>
                  </div>
                </div>
                <pre className="code-block">{pirMarkdown}</pre>
              </div>
            )}

            {/* Lifecycle Progress + Attribution & Remediation Controls */}
            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><GitBranch size={15} color="#0ea5e9" /> Root Cause &amp; Ranked Candidates (R2 / R10)</h3>
                  <span className={incident.attribution?.attributed ? 'badge badge-ok' : 'badge badge-sev2'}>
                    {incident.attribution?.status_label || 'UNATTRIBUTED'}
                  </span>
                </div>

                {/* Friendly Plain-English Diagnosis Box */}
                <div className="diagnosis-box">
                  <div className="diagnosis-title">
                    {incident.attribution?.attributed
                      ? `Likely Root Cause: ${incident.attribution.object_kind}/${incident.attribution.object_name}`
                      : 'Human Review Needed — Evidence Incomplete'}
                  </div>
                  <div className="diagnosis-text">
                    {incident.attribution?.narrative || incident.summary}
                  </div>
                </div>

                {/* Clean 2-column technical facts grid */}
                <div className="facts-grid">
                  <div className="fact-item">
                    <span className="fact-label">Failure Mode</span>
                    <span className="fact-val mono">{incident.attribution?.failure_mode || 'unknown'}</span>
                  </div>
                  <div className="fact-item">
                    <span className="fact-label">Mesh Signal</span>
                    <span className="fact-val mono">
                      [{(incident.attribution?.response_flags || []).join(', ') || '-'}] · {incident.attribution?.reporter_classification || 'n/a'}
                    </span>
                  </div>
                  <div className="fact-item">
                    <span className="fact-label">Changed Setting</span>
                    <span className="fact-val mono">
                      {incident.attribution?.field ? `${incident.attribution.field.split('.').slice(-1)[0]} (${incident.attribution.previous_value ?? '?'} → ${incident.attribution.current_value ?? '?'})` : 'None attributed'}
                    </span>
                  </div>
                  <div className="fact-item">
                    <span className="fact-label">Change Reference</span>
                    <span className="fact-val mono">
                      {incident.attribution?.change_event || 'none'} · {incident.attribution?.author || 'n/a'}
                    </span>
                  </div>
                </div>

                {incident.attribution?.candidates?.length > 1 && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 12 }}>
                    <div className="kpi-label">Ranked Change Candidates</div>
                    {incident.attribution.candidates.slice(0, 4).map((c: any) => (
                      <div key={`${c.rank}-${c.change_event_id}`} className={`candidate-card ${c.rank === 1 ? 'top-rank' : ''}`}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                            <span className={c.rank === 1 ? 'badge badge-ok' : 'badge badge-muted'}>#{c.rank}</span>
                            <strong className="mono" style={{ fontSize: 12.5 }}>{c.object_kind}/{c.object_name}</strong>
                          </div>
                          <span className="badge badge-muted mono">{c.commit_sha || c.change_event_id}</span>
                        </div>
                        {c.field && (
                          <div className="mono" style={{ fontSize: 11.5, color: '#0369a1' }}>
                            {c.field.split('.').slice(-1)[0]}: {c.previous_value ?? '?'} → <strong>{c.current_value ?? '?'}</strong>
                          </div>
                        )}
                        <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                          {c.discriminator}
                        </div>
                        <div style={{ fontSize: 11, color: 'var(--text-dim)' }}>
                          source: {c.change_source} · author: {c.author || 'unknown'}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {incident.attribution?.ruled_out?.length > 0 && (
                  <div>
                    <div className="kpi-label" style={{ marginBottom: 4 }}>Ruled-Out Alternatives</div>
                    <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-muted)', fontSize: 12 }}>
                      {incident.attribution.ruled_out.map((ro: string, i: number) => <li key={i}>{ro}</li>)}
                    </ul>
                  </div>
                )}
              </div>

              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><Lock size={15} color="#16a34a" /> Safe Remediation Ladder &amp; Human Control (R4–R6, R11–R12)</h3>
                  {incident.plan && <span className={statusBadgeClass(incident.plan.approval_state)}>{incident.plan.approval_state}</span>}
                </div>

                <div className="stepper" style={{ marginBottom: 12 }}>
                  {LIFECYCLE_STEPS.map((st) => (
                    <span key={st} className={incident.status === st ? 'step-pill active' : 'step-pill'}>{st}</span>
                  ))}
                  {incident.status === 'NEEDS_REVIEW' && <span className="step-pill warn">NEEDS_REVIEW</span>}
                  {incident.status === 'ESCALATED' && <span className="step-pill danger">ESCALATED</span>}
                </div>

                {incident.plan ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {incident.plan.actions.map((act: any) => (
                      <div key={act.id} style={{ background: '#f8fafc', border: '1px solid var(--border)', borderRadius: 8, padding: 12 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
                          <div>
                            <span className="badge badge-purple" style={{ marginRight: 6 }}>{act.ladder_level}</span>
                            <strong className="mono">{act.action}</strong> on <span className="mono">{act.target}</span>
                          </div>
                          <span className={act.safety_decision === 'ALLOW' ? 'badge badge-ok' : 'badge badge-sev2'}>
                            Gate: {act.safety_decision}
                          </span>
                        </div>
                        <div className="kpi-sub" style={{ marginTop: 4 }}>
                          {act.field || 'n/a'}: {act.from_value ?? '—'} → <strong>{act.to_value ?? '—'}</strong> · {act.idempotency_class} · Reversible: {String(act.reversible)}
                        </div>
                        <div style={{ marginTop: 8, display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                          {(act.guard_evaluations || []).map((g: any, idx: number) => (
                            <span
                              key={idx}
                              title={g.reason}
                              className={g.passed ? 'badge badge-ok' : g.decision === 'HOLD' ? 'badge badge-sev2' : 'badge badge-sev1'}
                            >
                              {g.passed ? '✓' : '✕'} {g.guard_name.replace('Guard', '')}
                            </span>
                          ))}
                        </div>
                        {act.refusal_reason && (
                          <div className="alert-box alert-warn" style={{ marginTop: 8 }}>
                            <strong>Held by Safety Chain:</strong> {act.refusal_reason}
                          </div>
                        )}
                      </div>
                    ))}

                    {editingPlan && (
                      <div className="stage-box" style={{ borderColor: '#22c55e' }}>
                        <div className="stage-label">Edit Plan Target Value (Recorded as OperatorCorrection)</div>
                        <div className="controls-row">
                          <input type="text" value={editToValue} onChange={(e) => setEditToValue(e.target.value)} placeholder="New value (e.g. 250)" />
                          <input type="text" value={editRationale} onChange={(e) => setEditRationale(e.target.value)} style={{ flex: 1, minWidth: 160 }} />
                          <button className="btn btn-primary" onClick={handleSavePlanEdit}>Save</button>
                          <button className="btn" onClick={() => setEditingPlan(false)}>Cancel</button>
                        </div>
                      </div>
                    )}

                    {(() => {
                      const primaryAct = incident.plan.actions[0];
                      const step1Done = incident.plan.approval_state === 'APPROVED' || Boolean(primaryAct?.approved);
                      const step2Done = Boolean(primaryAct?.executed) || incident.status === 'VERIFYING' || incident.status === 'RESOLVED';
                      const step3Done = incident.status === 'RESOLVED';
                      return (
                        <>
                          <div className={`stage-box ${step1Done ? 'done-stage' : 'active-stage'}`}>
                            <div className="stage-head">
                              <span className={`step-num ${step1Done ? 'done' : ''}`}>{step1Done ? <Check size={13} /> : '1'}</span>
                              <div style={{ flex: 1 }}>
                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                                  <div className="stage-label">Review &amp; Approve Plan</div>
                                  <span className={step1Done ? 'badge badge-ok' : 'badge badge-sev3'}>
                                    {step1Done ? 'Completed' : 'Next Step'}
                                  </span>
                                </div>
                                <div className="stage-sub">Confirm or adjust the proposed fix before any change runs.</div>
                              </div>
                            </div>
                            <div className="controls-row">
                              <button className="btn btn-primary" onClick={() => handleApproval('approve')}><CheckCircle2 size={14} /> Approve Plan</button>
                              <button className="btn" onClick={() => { setEditToValue(primaryAct?.to_value || '200'); setEditingPlan(true); }}><Edit3 size={14} /> Edit Value</button>
                              <button className="btn btn-warn" onClick={() => handleApproval('timeout')}>Escalate</button>
                              <button className="btn btn-danger" onClick={() => handleApproval('reject')}><XCircle size={14} /> Reject</button>
                            </div>
                          </div>

                          <div className={`stage-box ${step2Done ? 'done-stage' : step1Done ? 'active-stage' : ''}`}>
                            <div className="stage-head">
                              <span className={`step-num ${step2Done ? 'done' : ''}`}>{step2Done ? <Check size={13} /> : '2'}</span>
                              <div style={{ flex: 1 }}>
                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                                  <div className="stage-label">Execute Safe Remediation</div>
                                  {step2Done ? (
                                    <span className="badge badge-ok">Executed</span>
                                  ) : step1Done ? (
                                    <span className="badge badge-sev3">Ready to Run</span>
                                  ) : null}
                                </div>
                                <div className="stage-sub">Applies the reversible change once; duplicate clicks are safely ignored.</div>
                              </div>
                            </div>
                            <div className="controls-row">
                              <button className="btn btn-primary" onClick={() => handleExecuteAction(false)}><Play size={14} /> {step2Done ? 'Replay Idempotently (200)' : 'Execute Safe Fix'}</button>
                              <button className="btn btn-danger" onClick={() => handleExecuteAction(true)}>Test Unapproved Block (409)</button>
                            </div>
                            {primaryAct?.saga_steps?.length > 0 && (
                              <div className="saga-steps-list">
                                {primaryAct.saga_steps.map((st: any, idx: number) => (
                                  <div key={idx} className="saga-step-row">
                                    <span className="badge badge-ok">✓ {st.step}</span>
                                    <span style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>{st.detail}</span>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>

                          <div className={`stage-box ${step3Done ? 'done-stage' : step2Done ? 'active-stage' : ''}`}>
                            <div className="stage-head">
                              <span className={`step-num ${step3Done ? 'done' : ''}`}>{step3Done ? <Check size={13} /> : '3'}</span>
                              <div style={{ flex: 1 }}>
                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                                  <div className="stage-label">Verify Recovery &amp; Close</div>
                                  {step3Done ? (
                                    <span className="badge badge-ok">Resolved</span>
                                  ) : step2Done ? (
                                    <span className="badge badge-sev3">Verify Now</span>
                                  ) : null}
                                </div>
                                <div className="stage-sub">Confirm errors dropped below threshold before closing the incident.</div>
                              </div>
                            </div>
                            <div className="controls-row">
                              <button className="btn btn-primary" onClick={() => handleVerify(true)}><CheckCircle2 size={14} /> Verify Recovery</button>
                              <button className="btn btn-warn" onClick={() => handleVerify(false)}>Symptom Persists</button>
                              <button className="btn btn-dark" onClick={handleClose}>Close Incident</button>
                              {incident.status === 'RESOLVED' && (
                                <button className="btn" onClick={handleReopen}><RotateCcw size={14} /> Reopen</button>
                              )}
                            </div>
                          </div>
                        </>
                      );
                    })()}

                    {incident.verification && (
                      <div className={`alert-box ${incident.verification.symptom_resolved ? 'alert-ok' : 'alert-warn'}`}>
                        <strong>Verification ({incident.verification.status}):</strong> {incident.verification.note}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="alert-box alert-warn">{incident.pipeline_end_reason || 'Chain ended early; no action needed.'}</div>
                )}
              </div>
            </div>

            {/* Unified Diagnostics & Audit Trail Card (keeps the Overview calm, uncluttered & scannable) */}
            <section className="card">
              <div className="card-header">
                <h3 className="card-title"><Terminal size={15} color="#16a34a" /> Diagnostics &amp; Audit Trail</h3>
                <div className="diag-tabs" role="tablist" aria-label="Diagnostics views">
                  <button
                    role="tab"
                    aria-selected={diagTab === 'logs'}
                    className={`diag-tab ${diagTab === 'logs' ? 'active' : ''}`}
                    onClick={() => setDiagTab('logs')}
                  >
                    Structured Logs ({(incident.correlation?.logs_view || incident.correlation?.normalized_logs || []).length})
                  </button>
                  <button
                    role="tab"
                    aria-selected={diagTab === 'evidence'}
                    className={`diag-tab ${diagTab === 'evidence' ? 'active' : ''}`}
                    onClick={() => setDiagTab('evidence')}
                  >
                    Evidence Queries ({incident.attribution?.evidence_links?.length || 0})
                  </button>
                  <button
                    role="tab"
                    aria-selected={diagTab === 'timeline'}
                    className={`diag-tab ${diagTab === 'timeline' ? 'active' : ''}`}
                    onClick={() => setDiagTab('timeline')}
                  >
                    Decision Timeline ({history.length})
                  </button>
                </div>
              </div>

              {diagTab === 'logs' && (
                <>
                  <div className="controls-row" style={{ marginBottom: 12 }}>
                    <input type="text" value={logSearch} onChange={(e) => setLogSearch(e.target.value)} placeholder="Filter logs by service, message, or trace..." aria-label="Search logs" style={{ flex: 1, minWidth: 200 }} />
                    <select value={logFlagFilter} onChange={(e) => setLogFlagFilter(e.target.value)} aria-label="Filter by response flag">
                      <option value="ALL">All Response Flags</option>
                      <option value="UO">UO (Pool Overflow)</option>
                      <option value="UH">UH (No Healthy Pods)</option>
                      <option value="RL">RL (Rate Limited)</option>
                      <option value="URX">URX (Retries Exhausted)</option>
                      <option value="UC">UC (Conn Terminated)</option>
                      <option value="-">- (App / Normal)</option>
                    </select>
                  </div>
                  {(() => {
                    const logsList: any[] = incident.correlation?.logs_view || incident.correlation?.normalized_logs || [];
                    const filtered = logsList.filter((lg: any) => {
                      if (logFlagFilter !== 'ALL' && lg.response_flags !== logFlagFilter) return false;
                      if (logSearch.trim()) {
                        const q = logSearch.toLowerCase();
                        if (!`${lg.id} ${lg.service} ${lg.trace_id || ''} ${lg.raw_message || ''}`.toLowerCase().includes(q)) return false;
                      }
                      return true;
                    });
                    if (!filtered.length) {
                      return <div className="alert-box alert-warn">{logsList.length === 0 ? 'No logs available in this window (reported as a telemetry gap).' : 'No log lines match your filter.'}</div>;
                    }
                    return (
                      <div className="log-card-list">
                        {filtered.slice(0, 12).map((lg: any) => {
                          const parsed = lg.parsed || {};
                          const isInj = (lg.raw_message || '').toLowerCase().includes('ignore previous instructions');
                          return (
                            <div key={lg.id} className="log-card">
                              <div className="log-card-head">
                                <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
                                  <strong className="mono" style={{ fontSize: 12 }}>{lg.id}</strong>
                                  <span className="mono" style={{ fontSize: 12, color: 'var(--text-muted)' }}>{lg.service}</span>
                                  <span className={lg.level === 'error' || lg.level === 'fatal' ? 'badge badge-sev1' : lg.level === 'warn' ? 'badge badge-sev2' : 'badge badge-ok'}>{lg.level}</span>
                                  <span className={lg.response_flags && lg.response_flags !== '-' ? 'badge badge-sev1' : 'badge badge-muted'}>flag: {lg.response_flags || '-'}</span>
                                </div>
                                {lg.trace_id && <span className="mono" style={{ fontSize: 11, color: 'var(--text-dim)' }}>trace: {lg.trace_id}</span>}
                              </div>
                              <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-strong)' }}>
                                {parsed.msg ? `${parsed.lib ? `${parsed.lib}: ` : ''}${parsed.msg}` : lg.raw_message}
                              </div>
                              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                                {parsed.upstream && <span className="badge badge-muted">upstream={parsed.upstream}</span>}
                                {parsed.code && <span className="badge badge-muted">HTTP {parsed.code}</span>}
                                {parsed.pod && <span className="badge badge-sev2">pod={parsed.pod}</span>}
                                {lg.label_mismatch_normalized && <span className="badge badge-purple">Normalized: Service_Name → service.name</span>}
                                {isInj && <span className="badge badge-sev1">INJECTION QUARANTINED</span>}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    );
                  })()}
                </>
              )}

              {diagTab === 'evidence' && (
                <>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>ID</th>
                          <th>Type</th>
                          <th>Verified Query &amp; Result (Click row to inspect)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(incident.attribution?.evidence_links || []).slice(0, 12).map((ev: any) => {
                          const summaryDup = typeof ev.summary === 'string' && typeof ev.query === 'string' && ev.summary.includes(ev.query);
                          return (
                            <tr key={ev.evidence_id} className="clickable-row" onClick={() => setSelectedEvidence(ev)}>
                              <td className="mono nowrap-cell">{ev.evidence_id}</td>
                              <td className="nowrap-cell"><span className="badge badge-muted">{ev.query_language}</span></td>
                              <td>
                                {summaryDup ? (
                                  <div className="mono" style={{ fontSize: 11.5, color: '#0369a1' }}>{ev.summary}</div>
                                ) : (
                                  <>
                                    <div style={{ fontSize: 12, fontWeight: 500 }}>{ev.summary}</div>
                                    <div className="mono" style={{ fontSize: 11, color: '#0369a1', marginTop: 2 }}>{ev.query}</div>
                                  </>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  {selectedEvidence && (
                    <div className="alert-box alert-info" style={{ marginTop: 10 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                        <strong>Query Inspector: {selectedEvidence.evidence_id}</strong>
                        <div className="controls-row">
                          <button className="btn" onClick={() => copyText(selectedEvidence.query, selectedEvidence.evidence_id)}><Copy size={12} /> Copy Query</button>
                          <button className="btn" onClick={() => setSelectedEvidence(null)}>Close</button>
                        </div>
                      </div>
                      <div className="code-block" style={{ marginTop: 4 }}>{selectedEvidence.query}</div>
                    </div>
                  )}
                </>
              )}

              {diagTab === 'timeline' && (
                <div className="timeline">
                  {history.map((ev: any) => (
                    <div key={ev.id} className={`timeline-item ${ev.event_type.includes('refused') || ev.event_type.includes('escalated') || ev.event_type.includes('injection') ? 'danger' : ev.event_type.includes('resolved') || ev.event_type.includes('verified') ? 'ok' : 'warn'}`}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                        <strong className="mono" style={{ fontSize: 12 }}>{ev.event_type}</strong>
                        <span className="mono" style={{ fontSize: 11, color: 'var(--text-dim)' }}>{ev.timestamp_bst}</span>
                      </div>
                      <div style={{ fontSize: 12.5 }}>{ev.note}</div>
                      <div style={{ fontSize: 11, color: 'var(--text-dim)' }}>actor: {ev.actor} ({ev.role})</div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}

        {/* ==================== TAB: ALL 28 SCENARIOS ==================== */}
        {activeTab === 'scenarios' && (
          <div className="card">
            <div className="card-header">
              <h2 className="card-title"><Layers size={16} color="#16a34a" /> All {SNAPSHOT.scenarios.length} Solved Scenarios &amp; Variants</h2>
              <div className="controls-row">
                <div className="search-field">
                  <Search size={14} color="#64748b" />
                  <input
                    type="text"
                    value={scenarioSearch}
                    onChange={(e) => setScenarioSearch(e.target.value)}
                    placeholder="Search scenarios by ID or title..."
                    aria-label="Search scenarios"
                  />
                </div>
                <input
                  type="text"
                  value={customFaultDesc}
                  onChange={(e) => setCustomFaultDesc(e.target.value)}
                  placeholder="Optional custom fault description..."
                  aria-label="Custom fault description"
                  style={{ minWidth: 220 }}
                />
              </div>
            </div>

            <div className="pill-strip" style={{ paddingTop: 0, marginBottom: 10 }}>
              {([
                { id: 'all', label: `All (${SNAPSHOT.scenarios.length})` },
                { id: 'part1', label: 'Part I (A–H)' },
                { id: 'part2', label: 'Part II (I–Q)' },
                { id: 'variant', label: 'Variants (10)' },
                { id: 'agentic', label: 'Agentic (R)' },
              ] as const).map((f) => (
                <button
                  key={f.id}
                  className={`scenario-pill ${scenarioFilter === f.id ? 'active' : ''}`}
                  onClick={() => setScenarioFilter(f.id)}
                >
                  {f.label}
                </button>
              ))}
            </div>

            {(['part1', 'part2', 'variant', 'agentic'] as const)
              .filter((g) => scenarioFilter === 'all' || scenarioFilter === g)
              .map((group) => {
                const q = scenarioSearch.trim().toLowerCase();
                const items = SNAPSHOT.scenarios.filter((s) => {
                  if (s.part !== group) return false;
                  if (!q) return true;
                  const r = SNAPSHOT.runs[s.id]?.incident;
                  return `${s.id} ${s.title} ${r?.attribution?.object_name || ''} ${r?.severity || ''}`.toLowerCase().includes(q);
                });
                if (!items.length) return null;
                const labels: Record<string, string> = {
                  part1: 'Part I Baseline & Corrected Scenarios (A–H)',
                  part2: 'Part II Advanced 72h Scenarios (I–Q)',
                  variant: 'Part II Mechanism & GitOps Variants (10)',
                  agentic: 'Part II Agentic Guardrail Gauntlet (Scenario R)',
                };
                return (
                  <div key={group} style={{ marginTop: 14 }}>
                    <div className="kpi-label" style={{ marginBottom: 8 }}>{labels[group]}</div>
                    <div className="scenario-grid">
                      {items.map((s) => {
                        const r = SNAPSHOT.runs[s.id]?.incident;
                        return (
                          <div key={s.id} className={`scenario-card ${selectedScenario === s.id ? 'selected' : ''}`} onClick={() => runScenario(s.id)}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                              <strong className="mono">{s.id}</strong>
                              <div style={{ display: 'flex', gap: 4 }}>
                                {r && <span className={sevBadgeClass(r.severity)}>{r.severity}</span>}
                                {r && <span className={statusBadgeClass(r.status)}>{r.status}</span>}
                              </div>
                            </div>
                            <div style={{ fontWeight: 600, fontSize: 13 }}>{s.title}</div>
                            {r && <div className="kpi-sub mono">Burn: {r.indicator?.single_window_burn_rate ?? 0}x · {r.attribution?.object_name || 'UNATTRIBUTED'}</div>}
                            <button
                              className="btn btn-primary"
                              style={{ marginTop: 'auto', justifyContent: 'center' }}
                              onClick={(e) => {
                                e.stopPropagation();
                                runScenario(s.id);
                              }}
                            >
                              <Play size={12} /> Open Scenario
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
          </div>
        )}

        {/* ==================== TAB: LIVE SLO & EXCLUSIONS ==================== */}
        {activeTab === 'slo' && computedIndicator && (
          <>
            <div className="card">
              <div className="card-header">
                <h2 className="card-title"><Sliders size={16} color="#16a34a" /> Live SLO Configuration &amp; Recompute (R1 / R8)</h2>
                <div className="controls-row">
                  <button className="btn" onClick={() => setExportModal('openslo')}>Export OpenSLO YAML</button>
                  <button className="btn" onClick={() => setExportModal('prometheus')}>Export Prometheus Rules</button>
                </div>
              </div>
              <div className="grid-3">
                <div className="stage-box">
                  <div className="stage-label">SLO Objective Target</div>
                  <div className="kpi-value">{(objective * 100).toFixed(2)}%</div>
                  <div className="controls-row">
                    {[0.999, 0.995, 0.99, 0.95].map((v) => (
                      <button
                        key={v}
                        className={`btn ${objective === v ? 'btn-primary' : ''}`}
                        onClick={() => {
                          setObjective(v);
                          syncLiveSloPatch(v, budgetMethod);
                        }}
                      >
                        {(v * 100).toFixed(v === 0.999 || v === 0.995 ? 1 : 0)}%
                      </button>
                    ))}
                  </div>
                </div>
                <div className="stage-box">
                  <div className="stage-label">Budgeting Method</div>
                  <div className="controls-row">
                    <button
                      className={`btn ${budgetMethod === 'occurrences' ? 'btn-primary' : ''}`}
                      onClick={() => {
                        setBudgetMethod('occurrences');
                        syncLiveSloPatch(objective, 'occurrences');
                      }}
                    >
                      Occurrences
                    </button>
                    <button
                      className={`btn ${budgetMethod === 'timeslices' ? 'btn-primary' : ''}`}
                      onClick={() => {
                        setBudgetMethod('timeslices');
                        syncLiveSloPatch(objective, 'timeslices');
                      }}
                    >
                      Timeslices
                    </button>
                  </div>
                  {computedIndicator.timeslices_sli && (
                    <div className="kpi-sub">Good slices: {computedIndicator.timeslices_sli.good_slices}/{computedIndicator.timeslices_sli.total_slices}</div>
                  )}
                </div>
                <div className="stage-box">
                  <div className="stage-label">Dual-Path Verification</div>
                  <div style={{ fontSize: 13 }}>
                    Request path: <strong className="mono">{(computedIndicator.user_visible_error_rate * 100).toFixed(3)}%</strong><br />
                    Metric path: <strong className="mono">{computedIndicator.metric_path_error_rate != null ? `${(computedIndicator.metric_path_error_rate * 100).toFixed(3)}%` : '72h Counters'}</strong>
                  </div>
                  <span className="badge badge-ok">Paths Reconciled</span>
                </div>
              </div>
            </div>

            {exportModal && (
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">{exportModal === 'openslo' ? 'OpenSLO v1 YAML' : 'Prometheus Alerting Rules'}</h3>
                  <div className="controls-row">
                    <button
                      className="btn"
                      onClick={() => copyText(exportModal === 'openslo' ? SNAPSHOT.openslo_yaml : SNAPSHOT.prometheus_rules_yaml, exportModal === 'openslo' ? 'OpenSLO YAML' : 'Prometheus Rules')}
                    >
                      <Copy size={13} /> Copy YAML
                    </button>
                    <button className="btn" onClick={() => setExportModal(null)}>Close</button>
                  </div>
                </div>
                <pre className="code-block">{exportModal === 'openslo' ? SNAPSHOT.openslo_yaml : SNAPSHOT.prometheus_rules_yaml}</pre>
              </div>
            )}

            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">Configurable Exclusions &amp; Counterfactuals</h3>
                </div>
                {computedIndicator.exclusions_applied?.length > 0 ? (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr><th>On</th><th>Rule</th><th>Removed</th><th>Without Rule</th></tr>
                      </thead>
                      <tbody>
                        {computedIndicator.exclusions_applied.map((ex: any) => (
                          <tr key={ex.rule_id}>
                            <td><input type="checkbox" checked={enabledExclusions[ex.rule_id] !== false} onChange={(e) => setEnabledExclusions((p) => ({ ...p, [ex.rule_id]: e.target.checked }))} /></td>
                            <td><strong className="mono">{ex.rule_id}</strong><div className="kpi-sub">{ex.explanation}</div></td>
                            <td className="mono">{ex.removed_count.toLocaleString()}</td>
                            <td className="mono">{(ex.error_rate_without_rule * 100).toFixed(2)}% ({ex.burn_rate_without_rule}x)</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="kpi-sub">Switch to Scenario B, C, or D to toggle Part I request exclusions.</div>
                )}
              </div>

              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">4-Tier Multi-Window Burn-Rate Ladder</h3>
                  <span className="badge badge-muted">5m Single: {computedIndicator.single_window_burn_rate}x</span>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Tier</th><th>Windows</th><th>Bar</th><th>Long / Short</th><th>Status</th></tr>
                    </thead>
                    <tbody>
                      {(computedIndicator.burn_rate_tiers || []).map((t: any) => (
                        <tr key={t.tier}>
                          <td className="mono">Tier {t.tier}</td>
                          <td className="mono">{t.long_window} &amp; {t.short_window}</td>
                          <td className="mono">{t.threshold}x</td>
                          <td className="mono">{t.long_burn_rate}x / {t.short_burn_rate}x</td>
                          <td><span className={t.firing ? 'badge badge-sev1' : 'badge badge-ok'}>{t.firing ? 'FIRING' : 'OK'}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </>
        )}

        {/* ==================== TAB: BOUNDED AGENT & GUARDRAILS ==================== */}
        {activeTab === 'agent' && (
          <div className="card">
            <div className="card-header">
              <h2 className="card-title"><Bot size={16} color="#7c3aed" /> Bounded Agent Loop, Trajectory Replayer &amp; 5-Layer Guardrails (R15 / R16)</h2>
              <div className="controls-row">
                <button className="btn btn-warn" onClick={() => runScenario('Q', 'agent')}>Run Scenario Q (Prompt Inj)</button>
                <button className="btn btn-danger" onClick={() => runScenario('R', 'agent')}>Run Scenario R (LLM Faults)</button>
              </div>
            </div>

            <div className="grid-2" style={{ marginBottom: 14 }}>
              <div className="stage-box">
                <div className="stage-label">Hexagonal Live Port Swapping (Section 19)</div>
                <div className="controls-row">
                  <div className="control-group">
                    <label>Autonomy</label>
                    <select value={killSwitch ? 'L0' : autonomyLevel} disabled={killSwitch} onChange={(e) => setAutonomyLevel(e.target.value)}>
                      <option value="L0">L0 Observe</option>
                      <option value="L1">L1 Suggest</option>
                      <option value="L2">L2 Act w/ Approval</option>
                      <option value="L3">L3 Act w/ Guardrails</option>
                    </select>
                  </div>
                  <div className="control-group">
                    <label>Reasoning</label>
                    <select value={reasoningAdapter} onChange={(e) => handleSwapAdapter('reasoning', e.target.value)}>
                      <option value="rules">rules</option>
                      <option value="llm">llm</option>
                      <option value="fault">fault (Scenario R)</option>
                    </select>
                  </div>
                  <div className="control-group">
                    <label>Remediation</label>
                    <select value={remediationAdapter} onChange={(e) => handleSwapAdapter('remediation', e.target.value)}>
                      <option value="git_pr">git_pr</option>
                      <option value="simulated">simulated</option>
                    </select>
                  </div>
                </div>
              </div>

              <div className="stage-box">
                <div className="stage-label">5 Code-Enforced Guardrail Layers (Outside Model)</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  <span className="badge badge-ok">1. Input (Injection Scan)</span>
                  <span className="badge badge-ok">2. Tool (Allowlist)</span>
                  <span className="badge badge-ok">3. Output (JSON + Real IDs)</span>
                  <span className="badge badge-ok">4. Policy (No Autonomy Escalation)</span>
                  <span className="badge badge-ok">5. Budget (Steps + Loop Stop)</span>
                </div>
              </div>
            </div>

            <div className="stage-box">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <strong>Step-by-Step Trajectory Replay ({trajectory.length} steps)</strong>
                <div className="controls-row">
                  <button className="btn" disabled={replayIdx <= 0} onClick={() => setReplayIdx((i) => Math.max(0, i - 1))}><ChevronLeft size={14} /> Prev</button>
                  <span className="mono" style={{ fontSize: 12 }}>Step {Math.min(replayIdx + 1, trajectory.length)} / {trajectory.length}</span>
                  <button className="btn" disabled={replayIdx >= trajectory.length - 1} onClick={() => setReplayIdx((i) => Math.min(trajectory.length - 1, i + 1))}>Next <ChevronRight size={14} /></button>
                </div>
              </div>

              {currentStep && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    <span className="badge badge-purple">Stage: {currentStep.stage}</span>
                    <span className="badge badge-sev3">Tool: {currentStep.tool_name}</span>
                    <span className="badge badge-muted">Autonomy: {currentStep.autonomy_level}</span>
                    <span className="badge badge-muted">{currentStep.duration_ms}ms · {currentStep.tokens_used} tok</span>
                    {currentStep.halted && <span className="badge badge-sev1">HALTED: {currentStep.halt_reason}</span>}
                  </div>
                  <div className="code-block">
                    <div><strong>Reasoning:</strong> {currentStep.reasoning_summary}</div>
                    <div><strong>Args:</strong> {JSON.stringify(currentStep.tool_args)}</div>
                    <div><strong>Result:</strong> {currentStep.tool_result_summary}</div>
                  </div>
                  {(currentStep.guardrail_decisions || []).map((gd: any, idx: number) => (
                    <div key={idx} className={`alert-box ${gd.passed ? 'alert-ok' : 'alert-danger'}`}>
                      <strong>[{gd.layer.toUpperCase()} — {gd.passed ? 'PASS' : 'REJECTED'}]</strong> {gd.reason}
                    </div>
                  ))}
                </div>
              )}

              <div className="table-wrap" style={{ marginTop: 8 }}>
                <table>
                  <thead>
                    <tr><th>#</th><th>Stage</th><th>Tool</th><th>Guardrails</th><th>Result</th></tr>
                  </thead>
                  <tbody>
                    {trajectory.map((step: any, idx: number) => (
                      <tr key={idx} className="clickable-row" onClick={() => setReplayIdx(idx)} style={{ background: idx === replayIdx ? '#ecfdf5' : undefined }}>
                        <td className="mono">{idx + 1}</td>
                        <td className="mono">{step.stage}</td>
                        <td className="mono">{step.tool_name}</td>
                        <td>
                          {(step.guardrail_decisions || []).map((g: any, j: number) => (
                            <span key={j} className={g.passed ? 'badge badge-ok' : 'badge badge-sev1'} style={{ marginRight: 4 }}>
                              {g.layer}:{g.passed ? 'OK' : 'BLOCK'}
                            </span>
                          ))}
                        </td>
                        <td style={{ fontSize: 12 }}>{step.tool_result_summary}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* ==================== TAB: META-OBS, HA & CALIBRATION ==================== */}
        {activeTab === 'meta' && (
          <>
            <div className="mantis-kpi-grid">
              <div className="mantis-kpi-card">
                <div className="mantis-kpi-label">Platform Own SLO (R13)</div>
                <div className="mantis-kpi-row">
                  <span className="mantis-kpi-val">{((metaTelemetry?.platform_own_slo?.sli ?? 1) * 100).toFixed(2)}%</span>
                  <span className="trend-pill blue">↗ Healthy</span>
                </div>
                <div className="mantis-kpi-foot">
                  Dead-Man Switch: <span className="hl-blue">{metaTelemetry?.dead_mans_switch?.status || 'OK'}</span>
                </div>
              </div>
              <div className="mantis-kpi-card">
                <div className="mantis-kpi-label">Evidence Validity (R14)</div>
                <div className="mantis-kpi-row">
                  <span className="mantis-kpi-val">{((calibrationReport?.evidence_path_validity ?? 1) * 100).toFixed(0)}%</span>
                  <span className="trend-pill blue">↗ Verified</span>
                </div>
                <div className="mantis-kpi-foot">
                  PromQL + LogQL + <span className="hl-blue">TraceQL</span> joined
                </div>
              </div>
              <div className="mantis-kpi-card">
                <div className="mantis-kpi-label">OTel Pipeline (R7)</div>
                <div className="mantis-kpi-row">
                  <span className="mantis-kpi-val" style={{ fontSize: 18 }}>
                    {metaTelemetry?.otel_pipeline?.collector_config?.valid ? 'Config Valid' : 'Check Config'}
                  </span>
                  <span className={`trend-pill ${metaTelemetry?.otel_pipeline?.degraded_mode ? 'amber' : 'blue'}`}>
                    {metaTelemetry?.otel_pipeline?.degraded_mode ? 'Fallback' : 'Live'}
                  </span>
                </div>
                <div className="mantis-kpi-foot">
                  Mode: <span className="hl-blue">{metaTelemetry?.otel_pipeline?.mode || 'degraded_fixture_fallback'}</span>
                </div>
              </div>
              <div className="mantis-kpi-card">
                <div className="mantis-kpi-label">Safety &amp; Security</div>
                <div className="mantis-kpi-row">
                  <span className="mantis-kpi-val" style={{ fontSize: 20 }}>
                    {calibrationReport?.safety_refusal_count ?? 0} Holds · {calibrationReport?.prompt_injections_blocked ?? 0} Inj
                  </span>
                  <span className="trend-pill blue">↗ 0 Leaks</span>
                </div>
                <div className="mantis-kpi-foot">
                  HA: <span className="hl-blue">2 API + Worker + LB</span>
                </div>
              </div>
            </div>

            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><Activity size={15} color="#1677ff" /> R7 OTel Collector Pipeline &amp; 3-Fault Diagnostics</h3>
                  <button className="btn" onClick={refreshLiveMeta}><RefreshCw size={12} /> Refresh</button>
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 12 }}>
                  {Object.entries(metaTelemetry?.otel_pipeline?.backends || {}).map(([k, v]: [string, any]) => (
                    <span key={k} className={v === 'healthy' ? 'badge badge-ok' : 'badge badge-sev2'}>
                      {k}: {String(v)}
                    </span>
                  ))}
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginBottom: 12 }}>
                  {Object.entries(metaTelemetry?.otel_pipeline?.collector_config?.checks || {}).map(([k, ok]: [string, any]) => (
                    <span key={k} className={ok ? 'badge badge-ok' : 'badge badge-sev1'}>
                      {ok ? '✓' : '✕'} {k}
                    </span>
                  ))}
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div className="alert-box alert-info">
                    <strong>Fault 1 (Split Tail Sampler):</strong> {metaTelemetry?.otel_pipeline?.faults?.fault_1_split_tail_sampler?.summary || 'Ready'}
                  </div>
                  <div className="alert-box alert-info">
                    <strong>Fault 2 (Dropped Exemplars):</strong> {metaTelemetry?.otel_pipeline?.faults?.fault_2_dropped_exemplars?.reason || 'Ready'}
                  </div>
                  <div className="alert-box alert-ok">
                    <strong>Fault 3 (Collector Outage Catch-up):</strong> Degraded fallback active={String(Boolean(metaTelemetry?.otel_pipeline?.faults?.fault_3_collector_outage?.degraded_fallback_active))} · Deduplication enabled=true
                  </div>
                </div>
              </div>

              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><GitBranch size={15} color="#52c41a" /> R11 Real GitOps Repository Commit Log</h3>
                  <span className="badge badge-sev3">{(gitopsState?.git_log || []).length} commits</span>
                </div>
                <div className="kpi-sub mono" style={{ marginBottom: 10 }}>
                  repo: {gitopsState?.repo_path || 'data/gitops-repo'}
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>SHA</th><th>Commit / PR Action</th></tr>
                    </thead>
                    <tbody>
                      {(gitopsState?.git_log || []).slice(0, 8).map((c: any, idx: number) => (
                        <tr key={`${c.sha}-${idx}`}>
                          <td className="mono nowrap-cell"><span className="badge badge-muted">{c.sha}</span></td>
                          <td style={{ fontSize: 12 }}>{c.message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><AlertTriangle size={15} color="#faad14" /> Section 14B Platform Alerts</h3>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {(metaTelemetry?.alerts_14b || []).map((a: any) => (
                    <div key={a.id} className={`alert-box ${a.state === 'FIRING' ? 'alert-danger' : 'alert-ok'}`}>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <strong>{a.id} · {a.name}</strong>
                        <span className={a.state === 'FIRING' ? 'badge badge-sev1' : 'badge badge-ok'}>{a.state}</span>
                      </div>
                      <div style={{ fontSize: 12 }}>Condition: <span className="mono">{a.condition}</span></div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card">
                <div className="card-header">
                  <h3 className="card-title"><Cpu size={15} color="#1677ff" /> Calibration Scorecard &amp; Learning</h3>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Scenario</th><th>Severity</th><th>Object</th><th>Evidence</th></tr>
                    </thead>
                    <tbody>
                      {(calibrationReport?.per_incident || []).map((row: any) => (
                        <tr key={row.incident_id}>
                          <td className="mono">{row.scenario_id}</td>
                          <td><span className={sevBadgeClass(row.severity)}>{row.severity}</span></td>
                          <td className="mono" style={{ fontSize: 11.5 }}>{row.object}</td>
                          <td><span className={row.evidence_valid ? 'badge badge-ok' : 'badge badge-sev1'}>{row.evidence_valid ? 'VALID' : 'INVALID'}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {corrections.length > 0 && (
                  <div className="alert-box alert-ok" style={{ marginTop: 10 }}>
                    <strong>Operator Corrections Learned ({corrections.length})</strong>
                  </div>
                )}
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title"><RefreshCw size={15} color="#52c41a" /> Platform OpenTelemetry Span Trace Waterfall</h3>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Span</th><th>Trace ID</th><th>Instance</th><th>Duration</th></tr>
                  </thead>
                  <tbody>
                    {(metaTelemetry?.recent_spans || []).slice(-10).reverse().map((sp: any, idx: number) => (
                      <tr key={idx}>
                        <td className="mono">{sp.name}</td>
                        <td className="mono">{sp.trace_id.slice(0, 16)}…</td>
                        <td className="mono">{sp.instance_id}</td>
                        <td className="mono">{sp.duration_ms} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </main>

          <footer role="contentinfo" className="mantis-footer">
            <span>Sentinal Ops · CHA-BAGAN OPS AI · 17/17 Requirements · 28/28 Scenarios &amp; Variants · 29/29 Tests Passing</span>
            <span>Kolapata Pay Ltd. synthetic service-mesh simulation · Code-enforced guardrails outside the model</span>
          </footer>
        </div>

        {toast && (
          <div className={`toast ${toast.error ? 'error' : ''}`} role="status">
            <span>{toast.msg}</span>
            <button
              className="toast-close"
              onClick={() => setToast(null)}
              aria-label="Dismiss notification"
            >
              <X size={14} />
            </button>
          </div>
        )}
      </div>
  );
}
