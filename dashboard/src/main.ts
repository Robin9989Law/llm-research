import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
  type McpUiHostCapabilities,
  type McpUiHostContext,
} from '@modelcontextprotocol/ext-apps/app-with-deps';

type TabKey = 'overview' | 'stages' | 'precompute' | 'audits' | 'anomalies';
type MatrixViewKey = 'precompute' | 'redline';

interface KnownProjectItem {
  path?: string;
  project_root?: string;
  name?: string;
  label?: string;
}

interface StageMilestone {
  id?: string;
  key?: string;
  label?: string;
  name?: string;
  title?: string;
  status?: string;
  artifact_hint?: string;
  evidence?: string | string[];
}

interface StageStep {
  id?: string | number;
  step?: number;
  label?: string;
  name?: string;
  title?: string;
  status?: string;
  status_label?: string;
  done?: boolean;
  active?: boolean;
  gate?: string;
  evidence?: string[];
  files?: string[];
  signals?: string[];
  note?: string;
  reason?: string;
  milestones?: StageMilestone[];
}

interface ShardItem {
  id?: string;
  shard?: string;
  name?: string;
  status?: string;
  fingerprint?: string;
  input_fingerprint?: string;
  template_sha?: string;
  model_sha?: string;
  reason?: string;
  invalidation_reason?: string;
  rows?: number;
  mtime?: string;
  size_bytes?: number;
  path?: string;
}

interface PrecomputeArm {
  arm?: string;
  name?: string;
  label?: string;
  shards?: ShardItem[];
  cells?: ShardItem[];
}

interface RedlineTile {
  id?: string;
  key?: string;
  label?: string;
  name?: string;
  status?: string;
  count?: number;
  violations?: number;
  warnings?: number;
  detail?: string;
  summary?: string;
}

interface TimelineRun {
  status?: string;
  timestamp?: string;
  date?: string;
  violations?: number;
  warnings?: number;
  returncode?: number;
  summary?: string;
}

interface TimelineRow {
  script?: string;
  name?: string;
  label?: string;
  runs?: TimelineRun[];
  squares?: TimelineRun[];
  pass_rate?: number;
  pass_pct?: number;
}

interface AuditFinding {
  script?: string;
  severity?: string;
  level?: string;
  code?: string;
  message?: string;
  detail?: string;
  file?: string;
  line?: number;
}

interface AuditRunRecord {
  script?: string;
  status?: string;
  returncode?: number;
  timestamp?: string;
  violations?: number;
  warnings?: number;
  author_needed?: number;
  summary?: string;
}

interface AnomalyRecord {
  id?: string;
  timestamp?: string;
  date?: string;
  format?: string;
  anomaly_type?: string;
  type?: string;
  severity?: string;
  status?: string;
  title?: string;
  phenomenon?: string;
  description?: string;
  impact?: string;
  action?: string;
  resolution?: string;
  source?: string;
}

interface DashboardOverview {
  bound?: boolean;
  project_root?: string;
  project_name?: string;
  known_projects?: Array<string | KnownProjectItem>;
  tab?: TabKey;
  updated_at?: string;
  message?: string;
  cards?: {
    stage?: {
      label?: string;
      current_stage?: string | number;
      current_label?: string;
      step_index?: number;
      open_redlines?: number;
      redlines_count?: number;
      milestones_done?: number;
      milestones_total?: number;
      steps?: StageStep[];
      stages_summary?: StageStep[];
      sparkline?: number[];
      series?: number[];
      subtitle?: string;
    };
    precompute?: {
      reusable_items?: number;
      stale_items?: number;
      missing_items?: number;
      locked_items?: number;
      holdout_status?: string;
      holdout_label?: string;
      sparkline?: number[];
      series?: number[];
      saved_note?: string;
    };
    audits?: {
      passed_runs?: number;
      total_runs?: number;
      violations?: number;
      warnings?: number;
      author_needed?: number;
      pass_rate?: number;
      sparkline?: number[];
      series?: number[];
    };
  };
  matrix?: {
    precompute_arms?: PrecomputeArm[];
    redline_grid?: RedlineTile[];
  };
  timeline?: TimelineRow[];
  stages?: StageStep[];
  anomalies?: AnomalyRecord[];
}

interface DetailPayloads {
  stages?: {
    stages?: StageStep[];
    steps?: StageStep[];
    evidence_files?: string[];
    summary?: string;
  };
  precompute?: {
    holdout?: {
      status?: string;
      ledger_path?: string;
      sealed_splits?: string[];
      contamination_events?: number;
      summary?: string;
    };
    items?: Array<ShardItem & { arm?: string }>;
    manifests?: Array<ShardItem & { arm?: string }>;
    entries?: Array<ShardItem & { arm?: string }>;
  };
  audits?: {
    summary?: {
      passed_runs?: number;
      total_runs?: number;
      violations?: number;
      warnings?: number;
      author_needed?: number;
    };
    findings?: AuditFinding[];
    violations?: AuditFinding[];
    warnings?: AuditFinding[];
    author_needed_items?: AuditFinding[];
    runs?: AuditRunRecord[];
  };
  anomalies?: {
    anomalies?: AnomalyRecord[];
    records?: AnomalyRecord[];
    items?: AnomalyRecord[];
  };
}

interface CpuAuditResult {
  script?: string;
  returncode?: number;
  status?: string;
  summary?: string;
  violations?: number;
  warnings?: number;
  author_needed?: number;
  findings?: AuditFinding[];
  parsed?: Record<string, unknown>;
  message?: string;
}

const TAB_ITEMS: Array<{ key: TabKey; label: string }> = [
  { key: 'overview', label: '总览' },
  { key: 'stages', label: '阶段进度' },
  { key: 'precompute', label: '显卡预计算' },
  { key: 'audits', label: '体检明细' },
  { key: 'anomalies', label: '异常记录' },
];

const DEFAULT_STAGE_STEPS: StageStep[] = [
  { step: 1, label: '1 立题查新', status: 'pending' },
  { step: 2, label: '2 跑卡实验', status: 'pending' },
  { step: 3, label: '3 写 .tex 稿', status: 'pending' },
  { step: 4, label: '4 模拟审稿', status: 'pending' },
];

const DEFAULT_REDLINE_TILES: RedlineTile[] = [
  { key: 'isolation', label: '数据隔离', status: 'unknown' },
  { key: 'power', label: '统计功效', status: 'unknown' },
  { key: 'doi', label: '引用/DOI', status: 'unknown' },
  { key: 'svg', label: '图字号/SVG', status: 'unknown' },
  { key: 'consistency', label: '数字一致性', status: 'unknown' },
  { key: 'paper_card', label: '精读卡', status: 'unknown' },
  { key: 'rebuttal', label: 'Rebuttal', status: 'unknown' },
];

const DEFAULT_TIMELINE_SCRIPTS = [
  'audit_dataset.py',
  'audit_stats.py',
  'audit_paper.py',
  'audit_paper_card.py',
  'audit_rebuttal.py',
];

const SVG_NS = 'http://www.w3.org/2000/svg';

const state: {
  overview: DashboardOverview | null;
  details: DetailPayloads;
  activeTab: TabKey;
  matrixView: MatrixViewKey;
  inspectorText: string;
  loading: boolean;
  detailLoading: boolean;
  auditRunning: boolean;
  lastAuditRun: CpuAuditResult | null;
  banner: { kind: 'ok' | 'warn' | 'error'; text: string } | null;
  hostCaps: McpUiHostCapabilities | undefined;
} = {
  overview: null,
  details: {},
  activeTab: 'overview',
  matrixView: 'precompute',
  inspectorText: '悬停或点击上方任意方格，查看指纹、状态或异常详情。',
  loading: true,
  detailLoading: false,
  auditRunning: false,
  lastAuditRun: null,
  banner: null,
  hostCaps: undefined,
};

const app = new App({ name: '科研看板', version: '0.12.0' }, {});

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs?: Record<string, string>,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, v);
    }
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

function svgEl<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs?: Record<string, string>,
): SVGElementTagNameMap[K] {
  const node = document.createElementNS(SVG_NS, tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, v);
    }
  }
  return node;
}

function createLockSvg(size = 11): SVGSVGElement {
  const svg = svgEl('svg', {
    width: String(size),
    height: String(size),
    viewBox: '0 0 16 16',
    fill: 'none',
    'aria-hidden': 'true',
  });
  svg.appendChild(
    svgEl('rect', {
      x: '3',
      y: '7',
      width: '10',
      height: '7',
      rx: '1.5',
      stroke: 'currentColor',
      'stroke-width': '1.5',
    }),
  );
  svg.appendChild(
    svgEl('path', {
      d: 'M5.5 7V5a2.5 2.5 0 0 1 5 0v2',
      stroke: 'currentColor',
      'stroke-width': '1.5',
      'stroke-linecap': 'round',
    }),
  );
  return svg;
}

function createBrandSvg(): SVGSVGElement {
  const svg = svgEl('svg', {
    width: '15',
    height: '15',
    viewBox: '0 0 16 16',
    fill: 'none',
    'aria-hidden': 'true',
  });
  svg.appendChild(svgEl('rect', { x: '2', y: '2', width: '5', height: '5', rx: '1.2', fill: 'currentColor' }));
  svg.appendChild(svgEl('rect', { x: '9', y: '2', width: '5', height: '5', rx: '1.2', fill: 'currentColor', opacity: '0.6' }));
  svg.appendChild(svgEl('rect', { x: '2', y: '9', width: '5', height: '5', rx: '1.2', fill: 'currentColor', opacity: '0.6' }));
  svg.appendChild(svgEl('rect', { x: '9', y: '9', width: '5', height: '5', rx: '1.2', fill: 'currentColor', opacity: '0.35' }));
  return svg;
}

function createCardIconSvg(kind: 'stage' | 'gpu' | 'audit'): SVGSVGElement {
  const svg = svgEl('svg', {
    width: '16',
    height: '16',
    viewBox: '0 0 16 16',
    fill: 'none',
    'aria-hidden': 'true',
  });
  if (kind === 'stage') {
    svg.appendChild(
      svgEl('path', {
        d: 'M2.5 11.5L6 8l2.5 2.5L13.5 5',
        stroke: 'currentColor',
        'stroke-width': '1.6',
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      }),
    );
    svg.appendChild(
      svgEl('path', {
        d: 'M10.5 5h3v3',
        stroke: 'currentColor',
        'stroke-width': '1.6',
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      }),
    );
  } else if (kind === 'gpu') {
    svg.appendChild(svgEl('rect', { x: '3', y: '3', width: '10', height: '10', rx: '2', stroke: 'currentColor', 'stroke-width': '1.5' }));
    svg.appendChild(svgEl('rect', { x: '6', y: '6', width: '4', height: '4', rx: '0.8', fill: 'currentColor' }));
  } else {
    svg.appendChild(
      svgEl('path', {
        d: 'M8 2L13.5 4.2v3.6c0 3.2-2.3 5.5-5.5 6.3-3.2-.8-5.5-3.1-5.5-6.3V4.2L8 2z',
        stroke: 'currentColor',
        'stroke-width': '1.5',
        'stroke-linejoin': 'round',
      }),
    );
    svg.appendChild(
      svgEl('path', {
        d: 'M5.8 8.1l1.5 1.5 3-3.1',
        stroke: 'currentColor',
        'stroke-width': '1.5',
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      }),
    );
  }
  return svg;
}

function createSparklineSvg(values: number[] | undefined, color: string, uid: string): SVGSVGElement {
  const pts = values && values.length >= 2 ? values : [0, 0, 0, 0, 0, 0];
  const w = 220;
  const h = 36;
  const pad = 3;
  const min = Math.min(...pts);
  const max = Math.max(...pts);
  const span = max - min || 1;

  const coords = pts.map((val, idx) => {
    const x = pad + (idx / Math.max(1, pts.length - 1)) * (w - pad * 2);
    const y = h - pad - ((val - min) / span) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const lineD = `M ${coords.join(' L ')}`;
  const areaD = `${lineD} L ${(w - pad).toFixed(1)},${h} L ${pad.toFixed(1)},${h} Z`;

  const svg = svgEl('svg', {
    class: 'sparkline-box',
    viewBox: `0 0 ${w} ${h}`,
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
  });
  const defs = svgEl('defs');
  const grad = svgEl('linearGradient', { id: `grad-${uid}`, x1: '0', y1: '0', x2: '0', y2: '1' });
  grad.appendChild(svgEl('stop', { offset: '0%', 'stop-color': color, 'stop-opacity': '0.22' }));
  grad.appendChild(svgEl('stop', { offset: '100%', 'stop-color': color, 'stop-opacity': '0.01' }));
  defs.appendChild(grad);
  svg.appendChild(defs);

  svg.appendChild(svgEl('path', { d: areaD, fill: `url(#grad-${uid})` }));
  svg.appendChild(
    svgEl('path', {
      d: lineD,
      fill: 'none',
      stroke: color,
      'stroke-width': '1.7',
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
    }),
  );
  return svg;
}

function extractPayload<T extends object>(result: unknown): T | null {
  if (!result || typeof result !== 'object') return null;
  const rec = result as Record<string, unknown>;
  if (rec.structuredContent && typeof rec.structuredContent === 'object') {
    return rec.structuredContent as T;
  }
  if (Array.isArray(rec.content)) {
    for (const block of rec.content) {
      if (block && typeof block === 'object' && (block as Record<string, unknown>).type === 'text') {
        const txt = (block as Record<string, unknown>).text;
        if (typeof txt === 'string' && txt.trim().startsWith('{')) {
          try {
            return JSON.parse(txt) as T;
          } catch {
            // ignore non-JSON summary text
          }
        }
      }
    }
  }
  return null;
}

function extractErrorText(result: unknown): string {
  if (!result || typeof result !== 'object') return '工具调用返回未知错误。';
  const rec = result as Record<string, unknown>;
  if (Array.isArray(rec.content)) {
    const parts: string[] = [];
    for (const block of rec.content) {
      if (block && typeof block === 'object') {
        const txt = (block as Record<string, unknown>).text;
        if (typeof txt === 'string' && txt.trim()) parts.push(txt.trim());
      }
    }
    if (parts.length > 0) return parts.join(' ');
  }
  return '工具执行失败，请检查工作区路径或服务日志。';
}

function normalizeKnownProjects(
  raw: DashboardOverview['known_projects'],
): Array<{ path: string; label: string }> {
  if (!Array.isArray(raw)) return [];
  const out: Array<{ path: string; label: string }> = [];
  for (const item of raw) {
    if (typeof item === 'string' && item.trim()) {
      const seg = item.split('/').filter(Boolean).pop() || item;
      out.push({ path: item, label: `${seg} (${item})` });
    } else if (item && typeof item === 'object') {
      const p = item.project_root || item.path || '';
      if (p) {
        const name = item.label || item.name || p.split('/').filter(Boolean).pop() || p;
        out.push({ path: p, label: `${name} (${p})` });
      }
    }
  }
  return out;
}

const STATUS_LABEL_WORDS = new Set([
  '未开始',
  '进行中',
  '已完成',
  '已过关',
  '有提醒',
  '待修',
  '通过',
  '部分完成',
]);

function getStageTitle(st: StageStep, idx: number): string {
  if (st.title && !STATUS_LABEL_WORDS.has(st.title.trim())) return st.title;
  if (st.name && !STATUS_LABEL_WORDS.has(st.name.trim())) return st.name;
  if (st.label && !STATUS_LABEL_WORDS.has(st.label.trim())) return st.label;
  return DEFAULT_STAGE_STEPS[idx]?.label || `阶段 ${idx + 1}`;
}

function mapStageStatus(
  st: StageStep,
  idx: number,
  activeIdx = 0,
): { cls: string; text: string; key: 'done' | 'active' | 'fail' | 'pending' } {
  const s = (st.status || '').toLowerCase();
  if (st.done || s === 'done' || s === 'completed' || s === 'pass' || s === 'passed') {
    return { cls: 'ok', text: '已完成', key: 'done' };
  }
  if (
    st.active ||
    s === 'active' ||
    s === 'in_progress' ||
    s === 'running' ||
    s === 'warn' ||
    s === 'partial' ||
    (activeIdx > 0 && idx + 1 === activeIdx)
  ) {
    return { cls: 'accent', text: '进行中', key: 'active' };
  }
  if (s === 'fail' || s === 'failed' || s === 'error') {
    return { cls: 'bad', text: '待修', key: 'fail' };
  }
  return { cls: 'muted', text: '未开始', key: 'pending' };
}

function mapMilestoneStatus(
  status: string | undefined,
): { cls: string; dotCls: string; text: string; key: 'done' | 'warn' | 'fail' | 'pending' } {
  const s = (status || '').toLowerCase();
  if (s === 'done' || s === 'pass' || s === 'passed' || s === 'completed' || s === 'ok') {
    return { cls: 'ok', dotCls: 'ok', text: '已过关', key: 'done' };
  }
  if (s === 'warn' || s === 'warning' || s === 'partial' || s === 'active' || s === 'in_progress') {
    return { cls: 'warn', dotCls: 'warn', text: '有提醒', key: 'warn' };
  }
  if (s === 'fail' || s === 'failed' || s === 'error' || s === 'violation' || s === 'blocked') {
    return { cls: 'bad', dotCls: 'bad', text: '待修', key: 'fail' };
  }
  return { cls: 'muted', dotCls: 'muted', text: '未开始', key: 'pending' };
}

function formatMilestoneEvidence(evidence: string | string[] | undefined): string {
  if (typeof evidence === 'string') return evidence.trim();
  if (Array.isArray(evidence)) {
    return evidence
      .map((item) => String(item).trim())
      .filter(Boolean)
      .join(' · ');
  }
  return '';
}

function extractStagesList(ov: DashboardOverview): StageStep[] {
  const rawDetail = state.details.stages as unknown;
  if (Array.isArray(rawDetail) && rawDetail.length > 0) {
    return rawDetail as StageStep[];
  }
  if (rawDetail && typeof rawDetail === 'object') {
    const rec = rawDetail as Record<string, unknown>;
    const inner = rec.details as Record<string, unknown> | undefined;
    const snap = rec.snapshot as DashboardOverview | undefined;
    const candidates = [
      rec.stages,
      rec.steps,
      inner?.stages,
      inner?.steps,
      snap?.stages,
      snap?.cards?.stage?.steps,
      snap?.cards?.stage?.stages_summary,
    ];
    for (const c of candidates) {
      if (Array.isArray(c) && c.length > 0) return c as StageStep[];
    }
  }
  const ovCandidates = [ov.stages, ov.cards?.stage?.steps, ov.cards?.stage?.stages_summary];
  for (const c of ovCandidates) {
    if (Array.isArray(c) && c.length > 0) return c as StageStep[];
  }
  return DEFAULT_STAGE_STEPS;
}

function computeMilestoneStats(
  ov: DashboardOverview,
  stagesList: StageStep[],
): {
  done: number;
  warn: number;
  fail: number;
  pending: number;
  total: number;
  hasExplicitOrItems: boolean;
  labelText: string;
} {
  const allMilestones = stagesList.flatMap((st) => (Array.isArray(st.milestones) ? st.milestones : []));
  let done = 0;
  let warn = 0;
  let fail = 0;
  let pending = 0;
  for (const m of allMilestones) {
    const k = mapMilestoneStatus(m.status).key;
    if (k === 'done') done += 1;
    else if (k === 'warn') warn += 1;
    else if (k === 'fail') fail += 1;
    else pending += 1;
  }

  const stageCard = ov.cards?.stage;
  const hasCardNums =
    typeof stageCard?.milestones_done === 'number' || typeof stageCard?.milestones_total === 'number';
  const hasItems = allMilestones.length > 0;
  const finalDone = typeof stageCard?.milestones_done === 'number' ? stageCard.milestones_done : done;
  const finalTotal =
    typeof stageCard?.milestones_total === 'number'
      ? stageCard.milestones_total
      : hasItems
        ? allMilestones.length
        : 12;

  const hasExplicitOrItems = hasCardNums || hasItems;
  const labelText = hasExplicitOrItems
    ? `里程碑交付物 ${finalDone} / ${finalTotal} 已过关`
    : `里程碑交付物 0 / ${finalTotal} 待同步`;

  return {
    done: finalDone,
    warn,
    fail,
    pending,
    total: finalTotal,
    hasExplicitOrItems,
    labelText,
  };
}

function mapStatusText(status: string | undefined): { cls: string; text: string } {
  const s = (status || '').toLowerCase();
  if (s === 'reusable' || s === 'pass' || s === 'passed' || s === 'ok' || s === 'clean' || s === 'done' || s === 'completed') {
    return { cls: 'ok', text: s === 'reusable' ? '可复用' : s === 'clean' ? '封存完好' : '通过' };
  }
  if (s === 'warn' || s === 'warning' || s === 'in_progress' || s === 'active' || s === 'running' || s === 'partial') {
    return { cls: 'warn', text: s === 'in_progress' || s === 'active' ? '进行中' : '提醒' };
  }
  if (s === 'stale' || s === 'fail' || s === 'failed' || s === 'violation' || s === 'error' || s === 'holdout_contamination' || s === 'contaminated') {
    return { cls: 'bad', text: s === 'stale' ? '已失效' : s.includes('contam') ? '疑似泄露' : '违规' };
  }
  if (s === 'locked' || s === 'sealed') {
    return { cls: 'muted', text: '盲测封存' };
  }
  if (s === 'author_needed' || s === 'author_input_needed') {
    return { cls: 'warn', text: '待人工补填' };
  }
  return { cls: 'muted', text: '未开始' };
}

function applyContext(ctx: McpUiHostContext | undefined): void {
  if (!ctx) return;
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
}

async function openProject(projectRoot: string): Promise<void> {
  if (!state.hostCaps?.serverTools) {
    state.banner = { kind: 'warn', text: '当前宿主环境未开放服务端工具调用权限。' };
    render();
    return;
  }
  state.loading = true;
  state.banner = null;
  state.details = {};
  state.lastAuditRun = null;
  render();
  try {
    const res = await app.callServerTool({
      name: 'open_research_dashboard',
      arguments: { project_root: projectRoot },
    });
    if (res.isError) {
      state.banner = { kind: 'error', text: extractErrorText(res) };
    } else {
      const payload = extractPayload<DashboardOverview>(res);
      if (payload) {
        state.overview = payload;
        if (payload.tab && TAB_ITEMS.some((t) => t.key === payload.tab)) {
          state.activeTab = payload.tab;
        }
      }
    }
  } catch (err) {
    state.banner = { kind: 'error', text: `切换项目失败：${String(err)}` };
  } finally {
    state.loading = false;
    render();
    if (state.activeTab !== 'overview' && state.overview?.bound !== false) {
      void fetchTabDetail(state.activeTab, true);
    }
  }
}

async function refreshDashboard(): Promise<void> {
  if (!state.hostCaps?.serverTools) return;
  const projectRoot = state.overview?.project_root;
  state.loading = true;
  state.banner = null;
  render();
  try {
    const res = await app.callServerTool({
      name: 'open_research_dashboard',
      arguments: projectRoot ? { project_root: projectRoot } : {},
    });
    if (res.isError) {
      state.banner = { kind: 'error', text: extractErrorText(res) };
    } else {
      const payload = extractPayload<DashboardOverview>(res);
      if (payload) state.overview = payload;
    }
    if (state.activeTab !== 'overview' && state.overview?.bound !== false) {
      await fetchTabDetail(state.activeTab, true);
    }
  } catch (err) {
    state.banner = { kind: 'error', text: `刷新失败：${String(err)}` };
  } finally {
    state.loading = false;
    render();
  }
}

async function fetchTabDetail(tab: TabKey, force = false): Promise<void> {
  if (tab === 'overview') return;
  if (!force && state.details[tab]) return;
  if (!state.hostCaps?.serverTools || !state.overview?.project_root) return;

  state.detailLoading = true;
  render();
  try {
    const res = await app.callServerTool({
      name: 'app_get_dashboard_details',
      arguments: {
        project_root: state.overview.project_root,
        tab,
      },
    });
    if (res.isError) {
      state.banner = { kind: 'error', text: extractErrorText(res) };
    } else {
      const data = extractPayload<Record<string, unknown>>(res);
      if (data) {
        (state.details as Record<string, unknown>)[tab] = data;
      }
    }
  } catch (err) {
    state.banner = { kind: 'error', text: `加载「${tab}」明细失败：${String(err)}` };
  } finally {
    state.detailLoading = false;
    render();
  }
}

async function runHoldoutCheck(): Promise<void> {
  if (!state.hostCaps?.serverTools || !state.overview?.project_root) return;
  state.auditRunning = true;
  state.banner = null;
  render();
  try {
    const res = await app.callServerTool({
      name: 'app_run_cpu_audit',
      arguments: {
        project_root: state.overview.project_root,
        script: 'audit_dataset.py',
        args: { check_holdout: true },
      },
    });
    const data = extractPayload<CpuAuditResult>(res);
    if (res.isError && !data) {
      state.banner = { kind: 'error', text: extractErrorText(res) };
    } else if (data) {
      state.lastAuditRun = data;
      if (data.returncode === 1) {
        state.banner = {
          kind: 'warn',
          text: 'Holdout 账本复检完成（退出码 1）：检测到红线问题，请查看下方报告。',
        };
      } else {
        state.banner = {
          kind: 'ok',
          text: 'Holdout 账本复检完成：状态正常。',
        };
      }
      await fetchTabDetail('audits', true);
    }
  } catch (err) {
    state.banner = { kind: 'error', text: `复检执行异常：${String(err)}` };
  } finally {
    state.auditRunning = false;
    render();
  }
}

async function attachSummaryToContext(): Promise<void> {
  if (!state.hostCaps?.updateModelContext || !state.overview) return;
  const ov = state.overview;
  const stagesList = extractStagesList(ov);
  const msStats = computeMilestoneStats(ov, stagesList);
  const stageLabel =
    ov.cards?.stage?.label ||
    (typeof ov.cards?.stage?.current_stage === 'string' ? ov.cards.stage.current_stage : '') ||
    '未开始';
  const summaryText = [
    `当前科研看板项目：${ov.project_root || '未绑定'}`,
    `阶段：${stageLabel}（${msStats.labelText}）`,
    `预计算：可复用 ${ov.cards?.precompute?.reusable_items ?? 0} / 失效 ${ov.cards?.precompute?.stale_items ?? 0}`,
    `体检：违规 ${ov.cards?.audits?.violations ?? 0} / 提醒 ${ov.cards?.audits?.warnings ?? 0} / 待补填 ${ov.cards?.audits?.author_needed ?? 0}`,
  ].join('；');
  try {
    await app.updateModelContext({
      content: [{ type: 'text', text: summaryText }],
    });
    state.banner = { kind: 'ok', text: '已将当前看板状态附带到下一条对话上下文。' };
  } catch (err) {
    state.banner = { kind: 'error', text: `附带上下文失败：${String(err)}` };
  }
  render();
}

function renderTopbar(ov: DashboardOverview | null): HTMLElement {
  const bar = el('header', { class: 'topbar' });

  const brandGroup = el('div', { class: 'brand-group' });
  const brandPill = el('div', { class: 'brand-pill' });
  const iconBox = el('span', { class: 'brand-icon' });
  iconBox.appendChild(createBrandSvg());
  brandPill.appendChild(iconBox);
  brandPill.appendChild(el('span', undefined, '科研看板'));
  brandGroup.appendChild(brandPill);
  bar.appendChild(brandGroup);

  const tabsPill = el('nav', { class: 'tabs-pill', 'aria-label': '看板视图切换' });
  for (const item of TAB_ITEMS) {
    const isActive = state.activeTab === item.key;
    const btn = el(
      'button',
      {
        type: 'button',
        class: `tab-btn${isActive ? ' active' : ''}`,
      },
      item.label,
    );
    btn.addEventListener('click', () => {
      state.activeTab = item.key;
      render();
      if (item.key !== 'overview' && state.overview?.bound !== false) {
        void fetchTabDetail(item.key);
      }
    });
    tabsPill.appendChild(btn);
  }
  bar.appendChild(tabsPill);

  const actions = el('div', { class: 'actions-group' });
  const known = normalizeKnownProjects(ov?.known_projects);
  const currentRoot = ov?.project_root || '';
  if (known.length > 0 || currentRoot) {
    const select = el('select', { class: 'workspace-select', 'aria-label': '选择科研项目目录' });
    if (!currentRoot) {
      select.appendChild(el('option', { value: '' }, '选择项目目录...'));
    }
    const seen = new Set<string>();
    if (currentRoot) {
      const seg = currentRoot.split('/').filter(Boolean).pop() || currentRoot;
      const opt = el('option', { value: currentRoot }, `${seg} (${currentRoot})`);
      opt.selected = true;
      select.appendChild(opt);
      seen.add(currentRoot);
    }
    for (const kp of known) {
      if (seen.has(kp.path)) continue;
      seen.add(kp.path);
      const opt = el('option', { value: kp.path }, kp.label);
      if (kp.path === currentRoot) opt.selected = true;
      select.appendChild(opt);
    }
    select.addEventListener('change', () => {
      if (select.value) void openProject(select.value);
    });
    actions.appendChild(select);
  }

  if (state.hostCaps?.updateModelContext && ov?.bound !== false && ov?.project_root) {
    const ctxBtn = el('button', { type: 'button', class: 'btn' }, '附带摘要');
    ctxBtn.addEventListener('click', () => {
      void attachSummaryToContext();
    });
    actions.appendChild(ctxBtn);
  }

  const refreshBtn = el('button', { type: 'button', class: 'btn' }, state.loading ? '刷新中...' : '刷新');
  refreshBtn.disabled = state.loading || !state.hostCaps?.serverTools;
  refreshBtn.addEventListener('click', () => {
    void refreshDashboard();
  });
  actions.appendChild(refreshBtn);

  bar.appendChild(actions);
  return bar;
}

function renderEmptyState(ov: DashboardOverview | null): HTMLElement {
  const card = el('section', { class: 'empty-card' });
  const icon = el('div', { class: 'brand-icon' });
  icon.appendChild(createBrandSvg());
  card.appendChild(icon);

  card.appendChild(el('h2', { class: 'empty-title' }, '尚未绑定科研项目工作区'));
  card.appendChild(
    el(
      'p',
      { class: 'empty-desc' },
      ov?.message ||
        '看板不会盲扫主目录或系统敏感路径。请选择下方已登记的科研项目，或在对话中直接告诉我你要查看的项目路径。',
    ),
  );

  const known = normalizeKnownProjects(ov?.known_projects);
  if (known.length > 0) {
    const list = el('div', { class: 'known-projects-list' });
    for (const kp of known) {
      const btn = el('button', { type: 'button', class: 'btn btn-primary' }, kp.label);
      btn.disabled = !state.hostCaps?.serverTools;
      btn.addEventListener('click', () => {
        void openProject(kp.path);
      });
      list.appendChild(btn);
    }
    card.appendChild(list);
  } else {
    card.appendChild(el('div', { class: 'code-tip' }, '在对话中发送：“打开 /你的项目路径 的科研看板”'));
  }

  return card;
}

function renderSummaryCards(ov: DashboardOverview): HTMLElement {
  const grid = el('section', { class: 'cards-grid' });

  // Card 1: 当前阶段与门禁
  const stage = ov.cards?.stage || {};
  const stagesList = extractStagesList(ov);
  const msStats = computeMilestoneStats(ov, stagesList);
  const c1 = el('article', { class: 'card' });
  const c1Head = el('div', { class: 'card-head' });
  c1Head.appendChild(el('span', { class: 'card-title' }, '当前阶段与门禁'));
  const c1Icon = el('span', { class: 'card-badge-icon' });
  c1Icon.appendChild(createCardIconSvg('stage'));
  c1Head.appendChild(c1Icon);
  c1.appendChild(c1Head);

  const stageTitleVal =
    stage.label ||
    (typeof stage.current_stage === 'string' && stage.current_stage.trim() ? stage.current_stage : '') ||
    '未开始';
  c1.appendChild(el('div', { class: 'card-value' }, stageTitleVal));

  const openRedlines = stage.open_redlines ?? stage.redlines_count ?? 0;
  const c1Meta = el('div', { class: 'card-meta' });

  const msDot = el('span', { class: 'dot-stat' });
  const msDotCls =
    msStats.fail > 0
      ? 'bad'
      : msStats.warn > 0
        ? 'warn'
        : msStats.hasExplicitOrItems && msStats.done >= msStats.total && msStats.total > 0
          ? 'ok'
          : msStats.done > 0
            ? 'ok'
            : 'muted';
  msDot.appendChild(el('span', { class: `dot ${msDotCls}` }));
  msDot.appendChild(el('span', undefined, msStats.labelText));
  c1Meta.appendChild(msDot);

  const redDot = el('span', { class: 'dot-stat' });
  redDot.appendChild(el('span', { class: `dot ${openRedlines > 0 ? 'bad' : 'ok'}` }));
  redDot.appendChild(el('span', undefined, openRedlines > 0 ? `未消红线 ${openRedlines} 项` : '当前无未消红线'));
  c1Meta.appendChild(redDot);
  const subNote = stage.subtitle || (stage.current_label && stage.current_label !== stageTitleVal ? stage.current_label : '');
  if (subNote) {
    c1Meta.appendChild(el('span', undefined, subNote));
  }
  c1.appendChild(c1Meta);

  const activeIdx =
    typeof stage.step_index === 'number'
      ? stage.step_index
      : typeof stage.current_stage === 'number'
        ? stage.current_stage
        : 0;
  const dotsRow = el('div', { class: 'stage-dots' });
  stagesList.slice(0, 4).forEach((st, idx) => {
    if (idx > 0) {
      dotsRow.appendChild(el('span', { class: 'stage-arrow', 'aria-hidden': 'true' }, '→'));
    }
    const label = getStageTitle(st, idx);
    const stInfo = mapStageStatus(st, idx, activeIdx);
    const pillCls = `stage-step-pill stage-step-btn${stInfo.key === 'done' ? ' done' : stInfo.key === 'active' ? ' active' : ''}`;
    const btn = el('button', { type: 'button', class: pillCls, title: `${label} · ${stInfo.text}（点击查看阶段明细）` });
    btn.appendChild(el('span', undefined, label));
    const msList = Array.isArray(st.milestones) ? st.milestones : [];
    if (msList.length > 0) {
      const doneCnt = msList.filter((m) => mapMilestoneStatus(m.status).key === 'done').length;
      btn.appendChild(el('span', { class: 'stage-step-count' }, `${doneCnt}/${msList.length}`));
    }
    btn.addEventListener('click', () => {
      state.activeTab = 'stages';
      render();
      if (state.overview?.bound !== false) {
        void fetchTabDetail('stages');
      }
    });
    dotsRow.appendChild(btn);
  });
  c1.appendChild(dotsRow);
  c1.appendChild(createSparklineSvg(stage.sparkline || stage.series, '#2563eb', 'stage'));
  grid.appendChild(c1);

  // Card 2: 显卡预计算与省卡台账
  const pre = ov.cards?.precompute || {};
  const reusable = pre.reusable_items ?? 0;
  const stale = pre.stale_items ?? 0;
  const holdoutStatus = pre.holdout_status || pre.holdout_label || '未登记';
  const c2 = el('article', { class: 'card' });
  const c2Head = el('div', { class: 'card-head' });
  c2Head.appendChild(el('span', { class: 'card-title' }, '显卡预计算与省卡台账'));
  const c2Icon = el('span', { class: 'card-badge-icon' });
  c2Icon.appendChild(createCardIconSvg('gpu'));
  c2Head.appendChild(c2Icon);
  c2.appendChild(c2Head);

  c2.appendChild(el('div', { class: 'card-value' }, `${reusable} 项可复用`));

  const c2Meta = el('div', { class: 'card-meta' });
  const okPre = el('span', { class: 'dot-stat' });
  okPre.appendChild(el('span', { class: 'dot ok' }));
  okPre.appendChild(el('span', undefined, `${reusable} 绿灯复用`));
  c2Meta.appendChild(okPre);

  const badPre = el('span', { class: 'dot-stat' });
  badPre.appendChild(el('span', { class: `dot ${stale > 0 ? 'bad' : 'muted'}` }));
  badPre.appendChild(el('span', undefined, `${stale} 失效重算`));
  c2Meta.appendChild(badPre);
  c2.appendChild(c2Meta);

  const lockRow = el('div', { class: 'card-meta' });
  const holdLower = holdoutStatus.toLowerCase();
  const holdCls = holdLower.includes('contam') ? 'bad' : holdLower.includes('clean') ? 'ok' : 'muted';
  lockRow.appendChild(el('span', { class: `pill ${holdCls}` }, `Holdout 锁：${holdoutStatus}`));
  if (pre.saved_note) {
    lockRow.appendChild(el('span', undefined, pre.saved_note));
  }
  c2.appendChild(lockRow);
  c2.appendChild(createSparklineSvg(pre.sparkline || pre.series, '#16a34a', 'precompute'));
  grid.appendChild(c2);

  // Card 3: 红线体检总览
  const aud = ov.cards?.audits || {};
  const passed = aud.passed_runs ?? 0;
  const total = aud.total_runs ?? 0;
  const viol = aud.violations ?? 0;
  const warn = aud.warnings ?? 0;
  const auth = aud.author_needed ?? 0;
  const c3 = el('article', { class: 'card' });
  const c3Head = el('div', { class: 'card-head' });
  c3Head.appendChild(el('span', { class: 'card-title' }, '红线体检总览'));
  const c3Icon = el('span', { class: 'card-badge-icon' });
  c3Icon.appendChild(createCardIconSvg('audit'));
  c3Head.appendChild(c3Icon);
  c3.appendChild(c3Head);

  c3.appendChild(el('div', { class: 'card-value' }, total > 0 ? `${passed} / ${total} 通过` : '暂无体检记录'));

  const c3Meta = el('div', { class: 'card-meta' });
  const dViol = el('span', { class: 'dot-stat' });
  dViol.appendChild(el('span', { class: `dot ${viol > 0 ? 'bad' : 'muted'}` }));
  dViol.appendChild(el('span', undefined, `${viol} 违规`));
  c3Meta.appendChild(dViol);

  const dWarn = el('span', { class: 'dot-stat' });
  dWarn.appendChild(el('span', { class: `dot ${warn > 0 ? 'warn' : 'muted'}` }));
  dWarn.appendChild(el('span', undefined, `${warn} 提醒`));
  c3Meta.appendChild(dWarn);

  const dAuth = el('span', { class: 'dot-stat' });
  dAuth.appendChild(el('span', { class: `dot ${auth > 0 ? 'warn' : 'muted'}` }));
  dAuth.appendChild(el('span', undefined, `${auth} 待人工补填`));
  c3Meta.appendChild(dAuth);
  c3.appendChild(c3Meta);

  c3.appendChild(createSparklineSvg(aud.sparkline || aud.series, '#2563eb', 'audits'));
  grid.appendChild(c3);

  return grid;
}

function renderMatrixPanel(ov: DashboardOverview): HTMLElement {
  const panel = el('section', { class: 'panel' });
  const head = el('div', { class: 'panel-head' });
  const titleWrap = el('div');
  titleWrap.appendChild(
    el('div', { class: 'panel-title' }, state.matrixView === 'precompute' ? '实验臂 × 分片预计算矩阵' : '红线检查热力格'),
  );
  titleWrap.appendChild(
    el(
      'div',
      { class: 'panel-sub' },
      state.matrixView === 'precompute'
        ? '仅比对输入指纹与文件元信息，Holdout 盲测分片严格封存只读状态。'
        : '覆盖数据隔离、统计功效、引用/DOI、图字号/SVG、数字一致性、精读卡与 Rebuttal。',
    ),
  );
  head.appendChild(titleWrap);

  const toggle = el('div', { class: 'segmented-toggle' });
  const btnPre = el(
    'button',
    { type: 'button', class: `seg-btn${state.matrixView === 'precompute' ? ' active' : ''}` },
    '预计算分片',
  );
  btnPre.addEventListener('click', () => {
    state.matrixView = 'precompute';
    state.inspectorText = '悬停或点击分片方格，查看对应实验臂与指纹状态。';
    render();
  });
  const btnRed = el(
    'button',
    { type: 'button', class: `seg-btn${state.matrixView === 'redline' ? ' active' : ''}` },
    '红线项目',
  );
  btnRed.addEventListener('click', () => {
    state.matrixView = 'redline';
    state.inspectorText = '点击红线项目方格，查看具体检查项状态说明。';
    render();
  });
  toggle.appendChild(btnPre);
  toggle.appendChild(btnRed);
  head.appendChild(toggle);
  panel.appendChild(head);

  const inspector = el('div', { class: 'matrix-inspector' });
  const inspectorLabel = el('span', undefined, state.inspectorText);
  inspector.appendChild(inspectorLabel);

  if (state.matrixView === 'precompute') {
    const arms = ov.matrix?.precompute_arms || [];
    if (arms.length === 0) {
      panel.appendChild(el('div', { class: 'panel-sub' }, '暂未检测到预计算清单或实验臂分片记录。'));
    } else {
      const rowsWrap = el('div', { class: 'matrix-rows' });
      for (const arm of arms) {
        const armName = arm.label || arm.name || arm.arm || '未命名实验臂';
        const row = el('div', { class: 'matrix-row' });
        row.appendChild(el('div', { class: 'matrix-row-label', title: armName }, armName));

        const track = el('div', { class: 'cells-track' });
        const shards = arm.shards || arm.cells || [];
        if (shards.length === 0) {
          track.appendChild(el('span', { class: 'panel-sub' }, '无分片'));
        } else {
          for (const sh of shards) {
            const st = (sh.status || 'missing').toLowerCase();
            const sqCls =
              st === 'reusable' || st === 'pass'
                ? 'sq-reusable'
                : st === 'stale' || st === 'fail'
                  ? 'sq-stale'
                  : st === 'locked' || st === 'sealed'
                    ? 'sq-locked'
                    : 'sq-missing';
            const shardLabel = sh.shard || sh.name || sh.id || '分片';
            const statusText = mapStatusText(st).text;
            const fp = sh.input_fingerprint || sh.fingerprint || '无';
            const reason = sh.invalidation_reason || sh.reason || '';
            const detailStr = `${armName} / ${shardLabel} · 状态：${statusText} · 指纹：${fp}${reason ? ` · 说明：${reason}` : ''}`;

            const cellBtn = el('button', {
              type: 'button',
              class: `sq-cell ${sqCls}`,
              title: detailStr,
              'aria-label': detailStr,
            });
            if (sqCls === 'sq-locked') {
              cellBtn.appendChild(createLockSvg(11));
            }
            const updateInspector = () => {
              state.inspectorText = detailStr;
              inspectorLabel.textContent = detailStr;
            };
            cellBtn.addEventListener('mouseenter', updateInspector);
            cellBtn.addEventListener('click', updateInspector);
            track.appendChild(cellBtn);
          }
        }
        row.appendChild(track);
        rowsWrap.appendChild(row);
      }
      panel.appendChild(rowsWrap);
    }

    const legend = el('div', { class: 'legend-row' });
    const items: Array<{ cls: string; label: string; lock?: boolean }> = [
      { cls: 'sq-reusable', label: '指纹匹配可直接复用' },
      { cls: 'sq-stale', label: '模板/模型变更需重算' },
      { cls: 'sq-missing', label: '未生成' },
      { cls: 'sq-locked', label: 'Holdout 封存锁区', lock: true },
    ];
    for (const lg of items) {
      const span = el('span', { class: 'legend-item' });
      const box = el('span', { class: `legend-box ${lg.cls}` });
      if (lg.lock) box.appendChild(createLockSvg(10));
      span.appendChild(box);
      span.appendChild(el('span', undefined, lg.label));
      legend.appendChild(span);
    }
    inspector.appendChild(legend);
  } else {
    const tiles = ov.matrix?.redline_grid && ov.matrix.redline_grid.length > 0 ? ov.matrix.redline_grid : DEFAULT_REDLINE_TILES;
    const grid = el('div', { class: 'redline-tiles' });
    for (const tile of tiles) {
      const label = tile.label || tile.name || tile.key || tile.id || '检查项';
      const st = (tile.status || 'unknown').toLowerCase();
      const mapped = mapStatusText(st);
      const tileCls =
        mapped.cls === 'ok'
          ? 'tile-pass'
          : mapped.cls === 'warn'
            ? 'tile-warn'
            : mapped.cls === 'bad'
              ? 'tile-fail'
              : st === 'locked'
                ? 'tile-locked'
                : '';

      const btn = el('button', { type: 'button', class: `redline-tile ${tileCls}` });
      const tHead = el('div', { class: 'redline-tile-head' });
      tHead.appendChild(el('span', undefined, label));
      tHead.appendChild(el('span', { class: `pill ${mapped.cls}` }, mapped.text));
      btn.appendChild(tHead);

      const subParts: string[] = [];
      if (typeof tile.violations === 'number') subParts.push(`违规 ${tile.violations}`);
      if (typeof tile.warnings === 'number') subParts.push(`提醒 ${tile.warnings}`);
      if (typeof tile.count === 'number' && subParts.length === 0) subParts.push(`记录 ${tile.count}`);
      const subText = tile.summary || tile.detail || (subParts.length > 0 ? subParts.join(' · ') : '暂无运行记录');
      btn.appendChild(el('div', { class: 'redline-tile-sub' }, subText));

      const detailStr = `${label} · 状态：${mapped.text} · ${subText}`;
      btn.addEventListener('mouseenter', () => {
        state.inspectorText = detailStr;
        inspectorLabel.textContent = detailStr;
      });
      btn.addEventListener('click', () => {
        state.inspectorText = detailStr;
        inspectorLabel.textContent = detailStr;
      });
      grid.appendChild(btn);
    }
    panel.appendChild(grid);
  }

  panel.appendChild(inspector);
  return panel;
}

function renderTimelinePanel(ov: DashboardOverview): HTMLElement {
  const panel = el('section', { class: 'panel' });
  const head = el('div', { class: 'panel-head' });
  head.appendChild(el('div', { class: 'panel-title' }, '红线体检健康时间线'));
  head.appendChild(el('div', { class: 'panel-sub' }, '绿 = 通过 · 黄 = 提醒/待补填 · 红 = 违规'));
  panel.appendChild(head);

  const timelineNote = el('div', { class: 'matrix-inspector' }, '悬停或点击时间线方格，查看对应脚本运行结果摘要。');

  const rawRows: TimelineRow[] =
    ov.timeline && ov.timeline.length > 0
      ? ov.timeline
      : DEFAULT_TIMELINE_SCRIPTS.map((s): TimelineRow => ({ script: s, runs: [] }));
  for (const rowData of rawRows) {
    const scriptName = rowData.label || rowData.name || rowData.script || 'audit.py';
    const runs = rowData.runs || rowData.squares || [];
    const row = el('div', { class: 'timeline-row' });
    row.appendChild(el('div', { class: 'timeline-name', title: scriptName }, scriptName));

    const track = el('div', { class: 'cells-track' });
    if (runs.length === 0) {
      for (let i = 0; i < 6; i += 1) {
        track.appendChild(el('span', { class: 'sq-cell sq-missing', title: `${scriptName} 暂无历史记录` }));
      }
    } else {
      for (const run of runs) {
        const mapped = mapStatusText(run.status);
        const sqCls =
          mapped.cls === 'ok'
            ? 'sq-pass'
            : mapped.cls === 'warn'
              ? 'sq-warn'
              : mapped.cls === 'bad'
                ? 'sq-fail'
                : 'sq-missing';
        const ts = run.timestamp || run.date || '未知时间';
        const info = `${scriptName} (${ts}) · ${mapped.text}${
          run.summary ? ` · ${run.summary}` : ''
        }${typeof run.violations === 'number' ? ` · 违规 ${run.violations}` : ''}${
          typeof run.warnings === 'number' ? ` · 提醒 ${run.warnings}` : ''
        }`;
        const cell = el('button', {
          type: 'button',
          class: `sq-cell ${sqCls}`,
          title: info,
          'aria-label': info,
        });
        cell.addEventListener('mouseenter', () => {
          timelineNote.textContent = info;
        });
        cell.addEventListener('click', () => {
          timelineNote.textContent = info;
        });
        track.appendChild(cell);
      }
    }
    row.appendChild(track);

    let pctText = '--';
    if (typeof rowData.pass_rate === 'number') {
      const pct = rowData.pass_rate <= 1 ? Math.round(rowData.pass_rate * 100) : Math.round(rowData.pass_rate);
      pctText = `${pct}%`;
    } else if (typeof rowData.pass_pct === 'number') {
      pctText = `${Math.round(rowData.pass_pct)}%`;
    } else if (runs.length > 0) {
      const okCount = runs.filter((r) => mapStatusText(r.status).cls === 'ok').length;
      pctText = `${Math.round((okCount / runs.length) * 100)}%`;
    }
    row.appendChild(el('div', { class: 'timeline-pct' }, pctText));
    panel.appendChild(row);
  }

  panel.appendChild(timelineNote);
  return panel;
}

function renderOverviewStageBackbone(ov: DashboardOverview): HTMLElement {
  const stagesList = extractStagesList(ov).slice(0, 4);
  const msStats = computeMilestoneStats(ov, stagesList);
  const stageCard = ov.cards?.stage || {};
  const activeIdx =
    typeof stageCard.step_index === 'number'
      ? stageCard.step_index
      : typeof stageCard.current_stage === 'number'
        ? stageCard.current_stage
        : 0;

  const panel = el('section', { class: 'panel' });
  const head = el('div', { class: 'panel-head' });
  const titleWrap = el('div');
  titleWrap.appendChild(el('div', { class: 'panel-title' }, '四阶段骨干与里程碑门禁'));
  titleWrap.appendChild(
    el('div', { class: 'panel-sub' }, '1 立题查新 → 2 跑卡实验 → 3 写 .tex 稿 → 4 模拟审稿'),
  );
  head.appendChild(titleWrap);

  const rightGroup = el('div', { class: 'actions-group' });
  rightGroup.appendChild(
    el(
      'span',
      {
        class: `pill ${
          msStats.fail > 0
            ? 'bad'
            : msStats.warn > 0
              ? 'warn'
              : msStats.hasExplicitOrItems && msStats.done >= msStats.total && msStats.total > 0
                ? 'ok'
                : 'muted'
        }`,
      },
      msStats.labelText,
    ),
  );
  const detailBtn = el('button', { type: 'button', class: 'btn' }, '阶段明细');
  detailBtn.addEventListener('click', () => {
    state.activeTab = 'stages';
    render();
    if (state.overview?.bound !== false) {
      void fetchTabDetail('stages');
    }
  });
  rightGroup.appendChild(detailBtn);
  head.appendChild(rightGroup);
  panel.appendChild(head);

  const grid = el('div', { class: 'backbone-grid' });
  stagesList.forEach((st, idx) => {
    const title = getStageTitle(st, idx);
    const stInfo = mapStageStatus(st, idx, activeIdx);
    const cardCls = `backbone-mini-card${
      stInfo.key === 'done' ? ' stage-done' : stInfo.key === 'active' ? ' stage-active' : ''
    }`;
    const miniCard = el('div', { class: cardCls });

    const mHead = el('div', { class: 'backbone-mini-head' });
    mHead.appendChild(el('span', { class: 'backbone-mini-title', title }, title));
    mHead.appendChild(el('span', { class: `pill ${stInfo.cls}` }, stInfo.text));
    miniCard.appendChild(mHead);

    const msList = Array.isArray(st.milestones) ? st.milestones : [];
    if (msList.length > 0) {
      const pillsWrap = el('div', { class: 'backbone-mini-milestones' });
      for (const m of msList) {
        const mLabel = m.label || m.name || m.title || '里程碑';
        const mInfo = mapMilestoneStatus(m.status);
        const evText = formatMilestoneEvidence(m.evidence);
        const tipParts = [`${mLabel}：${mInfo.text}`];
        if (m.artifact_hint) tipParts.push(`期望交付物：${m.artifact_hint}`);
        if (evText) tipParts.push(`证据：${evText}`);

        const pill = el('span', { class: 'milestone-mini-pill', title: tipParts.join(' · ') });
        pill.appendChild(el('span', { class: `dot ${mInfo.dotCls}` }));
        pill.appendChild(el('span', { class: 'milestone-mini-label' }, mLabel));
        pillsWrap.appendChild(pill);
      }
      miniCard.appendChild(pillsWrap);
    } else {
      miniCard.appendChild(el('div', { class: 'panel-sub' }, '暂无里程碑门禁明细'));
    }

    grid.appendChild(miniCard);
  });

  panel.appendChild(grid);
  return panel;
}

function renderStagesTab(ov: DashboardOverview): HTMLElement {
  const panel = el('section', { class: 'panel' });
  const stagesList = extractStagesList(ov);
  const msStats = computeMilestoneStats(ov, stagesList);
  const stageCard = ov.cards?.stage || {};
  const activeIdx =
    typeof stageCard.step_index === 'number'
      ? stageCard.step_index
      : typeof stageCard.current_stage === 'number'
        ? stageCard.current_stage
        : 0;

  const head = el('div', { class: 'panel-head' });
  const titleWrap = el('div');
  titleWrap.appendChild(el('div', { class: 'panel-title' }, '科研四阶段骨干与 12 项里程碑交付物门禁'));
  titleWrap.appendChild(
    el('div', { class: 'panel-sub' }, '仅依据仓内实际检测到的产物判定状态，未检测到一律标为“未开始”。'),
  );
  head.appendChild(titleWrap);

  const summaryGroup = el('div', { class: 'stage-group-badges' });
  summaryGroup.appendChild(
    el(
      'span',
      {
        class: `pill ${
          msStats.fail > 0
            ? 'bad'
            : msStats.warn > 0
              ? 'warn'
              : msStats.hasExplicitOrItems && msStats.done >= msStats.total && msStats.total > 0
                ? 'ok'
                : 'muted'
        }`,
      },
      msStats.labelText,
    ),
  );
  if (msStats.warn > 0) {
    summaryGroup.appendChild(el('span', { class: 'pill warn' }, `有提醒 ${msStats.warn} 项`));
  }
  if (msStats.fail > 0) {
    summaryGroup.appendChild(el('span', { class: 'pill bad' }, `待修 ${msStats.fail} 项`));
  }
  head.appendChild(summaryGroup);
  panel.appendChild(head);

  if (state.detailLoading && !state.details.stages) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '正在加载阶段与里程碑明细...'));
    return panel;
  }

  // 4-Stage Backbone Stepper
  const stepper = el('div', { class: 'backbone-stepper', 'aria-label': '科研四阶段骨干' });
  stagesList.slice(0, 4).forEach((st, idx) => {
    if (idx > 0) {
      stepper.appendChild(el('span', { class: 'stage-arrow', 'aria-hidden': 'true' }, '→'));
    }
    const title = getStageTitle(st, idx);
    const stInfo = mapStageStatus(st, idx, activeIdx);
    const nodeCls = `stepper-node${
      stInfo.key === 'done' ? ' stage-done' : stInfo.key === 'active' ? ' stage-active' : ''
    }`;
    const node = el('span', { class: nodeCls });
    node.appendChild(el('span', undefined, title));
    const msList = Array.isArray(st.milestones) ? st.milestones : [];
    if (msList.length > 0) {
      const doneCnt = msList.filter((m) => mapMilestoneStatus(m.status).key === 'done').length;
      node.appendChild(el('span', { class: 'stage-step-count' }, `${doneCnt}/${msList.length}`));
    }
    stepper.appendChild(node);
  });
  panel.appendChild(stepper);

  // Grouped Stage Cards with 2-4 Milestone Deliverable Gates inside each group
  const list = el('div', { class: 'stage-groups-list' });
  stagesList.forEach((st, idx) => {
    const title = getStageTitle(st, idx);
    const stInfo = mapStageStatus(st, idx, activeIdx);
    const cardCls = `stage-group-card${
      stInfo.key === 'done' ? ' stage-done' : stInfo.key === 'active' ? ' stage-active' : ''
    }`;
    const groupCard = el('article', { class: cardCls });

    const groupHead = el('div', { class: 'stage-group-head' });
    const groupTitleWrap = el('div', { class: 'stage-group-title-wrap' });
    groupTitleWrap.appendChild(el('div', { class: 'stage-group-title' }, title));
    if (st.gate || st.note || st.reason) {
      groupTitleWrap.appendChild(el('div', { class: 'panel-sub' }, st.gate || st.note || st.reason || ''));
    }
    groupHead.appendChild(groupTitleWrap);

    const badges = el('div', { class: 'stage-group-badges' });
    const msList = Array.isArray(st.milestones) ? st.milestones : [];
    if (msList.length > 0) {
      const doneCnt = msList.filter((m) => mapMilestoneStatus(m.status).key === 'done').length;
      badges.appendChild(el('span', { class: 'chip' }, `已过关 ${doneCnt} / ${msList.length}`));
    }
    badges.appendChild(el('span', { class: `pill ${stInfo.cls}` }, stInfo.text));
    groupHead.appendChild(badges);
    groupCard.appendChild(groupHead);

    if (msList.length > 0) {
      const msGrid = el('div', { class: 'milestones-grid' });
      for (const m of msList) {
        const mLabel = m.label || m.name || m.title || '未命名里程碑';
        const mInfo = mapMilestoneStatus(m.status);
        const msCard = el('div', { class: `milestone-card ms-${mInfo.key}` });

        const msHead = el('div', { class: 'milestone-head' });
        msHead.appendChild(el('span', { class: 'milestone-label' }, mLabel));
        msHead.appendChild(el('span', { class: `pill ${mInfo.cls}` }, mInfo.text));
        msCard.appendChild(msHead);

        if (m.artifact_hint) {
          msCard.appendChild(el('div', { class: 'milestone-hint' }, `期望交付物：${m.artifact_hint}`));
        }

        const evText = formatMilestoneEvidence(m.evidence);
        if (evText) {
          msCard.appendChild(el('div', { class: 'milestone-evidence' }, `仓内证据：${evText}`));
        } else {
          msCard.appendChild(el('div', { class: 'milestone-evidence empty' }, '暂未检测到对应交付物证据'));
        }

        msGrid.appendChild(msCard);
      }
      groupCard.appendChild(msGrid);
    } else {
      groupCard.appendChild(el('div', { class: 'panel-sub' }, '该阶段暂未上报里程碑交付物门禁明细'));
    }

    const ev = st.evidence || st.files || st.signals || [];
    if (ev.length > 0) {
      const chips = el('div', { class: 'evidence-chips' });
      for (const f of ev) {
        chips.appendChild(el('span', { class: 'chip' }, f));
      }
      groupCard.appendChild(chips);
    }

    list.appendChild(groupCard);
  });

  panel.appendChild(list);
  return panel;
}

function renderPrecomputeTab(): HTMLElement {
  const panel = el('section', { class: 'panel' });
  const head = el('div', { class: 'panel-head' });
  head.appendChild(el('div', { class: 'panel-title' }, '显卡预计算清单与指纹台账'));
  head.appendChild(el('div', { class: 'panel-sub' }, '只读输入指纹、文件体积、行数与修改时间，不读取样本正文或标签。'));
  panel.appendChild(head);

  if (state.detailLoading && !state.details.precompute) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '正在加载预计算明细...'));
    return panel;
  }

  const pre = state.details.precompute;
  if (pre?.holdout) {
    const hStatus = pre.holdout.status || '未登记';
    const hLower = hStatus.toLowerCase();
    const bannerCls = hLower.includes('contam') ? 'error' : hLower.includes('clean') ? 'ok' : 'warn';
    const hBanner = el('div', { class: `status-banner ${bannerCls}` });
    hBanner.appendChild(
      el(
        'span',
        undefined,
        `Holdout 盲测账本状态：${hStatus}${pre.holdout.summary ? ` · ${pre.holdout.summary}` : ''}`,
      ),
    );
    if (pre.holdout.ledger_path) {
      hBanner.appendChild(el('span', { class: 'mono' }, pre.holdout.ledger_path));
    }
    panel.appendChild(hBanner);
  }

  const rows = pre?.items || pre?.manifests || pre?.entries || [];
  if (rows.length === 0) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '当前工作区暂未发现预计算清单条目。'));
    return panel;
  }

  const wrap = el('div', { class: 'table-wrap' });
  const table = el('table');
  const thead = el('thead');
  const headTr = el('tr');
  for (const col of ['实验臂 / 分片', '状态', '输入指纹', '行数 / 大小', '失效原因 / 说明']) {
    headTr.appendChild(el('th', undefined, col));
  }
  thead.appendChild(headTr);
  table.appendChild(thead);

  const tbody = el('tbody');
  for (const r of rows) {
    const tr = el('tr');
    const armLabel = [r.arm, r.shard || r.name || r.path].filter(Boolean).join(' / ') || '未命名';
    tr.appendChild(el('td', { class: 'mono' }, armLabel));

    const stTd = el('td');
    const mapped = mapStatusText(r.status);
    stTd.appendChild(el('span', { class: `pill ${mapped.cls}` }, mapped.text));
    tr.appendChild(stTd);

    const fp = r.input_fingerprint || r.fingerprint || r.template_sha || r.model_sha || '-';
    tr.appendChild(el('td', { class: 'mono' }, fp));

    const statParts: string[] = [];
    if (typeof r.rows === 'number') statParts.push(`${r.rows} 行`);
    if (typeof r.size_bytes === 'number') statParts.push(`${(r.size_bytes / 1024).toFixed(1)} KB`);
    tr.appendChild(el('td', undefined, statParts.join(' · ') || '-'));

    tr.appendChild(el('td', undefined, r.invalidation_reason || r.reason || '-'));
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  wrap.appendChild(table);
  panel.appendChild(wrap);
  return panel;
}

function renderAuditsTab(): HTMLElement {
  const panel = el('section', { class: 'panel' });
  const head = el('div', { class: 'panel-head' });
  const titleWrap = el('div');
  titleWrap.appendChild(el('div', { class: 'panel-title' }, '红线体检明细与待人工补填'));
  titleWrap.appendChild(el('div', { class: 'panel-sub' }, '仅允许白名单只读检查；退出码 1 表示正常检出红线问题。'));
  head.appendChild(titleWrap);

  const runBtn = el(
    'button',
    { type: 'button', class: 'btn btn-primary' },
    state.auditRunning ? '复检中...' : '就地复检 Holdout 账本',
  );
  runBtn.disabled = state.auditRunning || !state.hostCaps?.serverTools || !state.overview?.project_root;
  runBtn.addEventListener('click', () => {
    void runHoldoutCheck();
  });
  head.appendChild(runBtn);
  panel.appendChild(head);

  if (state.lastAuditRun) {
    const ar = state.lastAuditRun;
    const isRed = ar.returncode === 1;
    const box = el('div', { class: 'detail-item' });
    const boxHead = el('div', { class: 'detail-item-head' });
    boxHead.appendChild(el('strong', undefined, `最近一次即时复检：${ar.script || 'audit_dataset.py'}`));
    boxHead.appendChild(
      el(
        'span',
        { class: `pill ${isRed ? 'bad' : 'ok'}` },
        `returncode: ${ar.returncode ?? 0} (${isRed ? '检出红线' : '通过'})`,
      ),
    );
    box.appendChild(boxHead);
    if (ar.summary || ar.message) {
      box.appendChild(el('div', { class: 'panel-sub' }, ar.summary || ar.message || ''));
    }
    panel.appendChild(box);
  }

  if (state.detailLoading && !state.details.audits) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '正在加载体检明细...'));
    return panel;
  }

  const ad = state.details.audits;
  const allFindings: AuditFinding[] = [
    ...(ad?.findings || []),
    ...(ad?.violations || []).map((v) => ({ ...v, severity: v.severity || 'violation' })),
    ...(ad?.warnings || []).map((w) => ({ ...w, severity: w.severity || 'warning' })),
    ...(ad?.author_needed_items || []).map((a) => ({ ...a, severity: a.severity || 'author_needed' })),
  ];

  if (allFindings.length === 0) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '暂未发现违规、提醒或 AUTHOR_INPUT_NEEDED 待人工补填条目。'));
  } else {
    const list = el('div', { class: 'detail-list' });
    for (const f of allFindings) {
      const item = el('div', { class: 'detail-item' });
      const itemHead = el('div', { class: 'detail-item-head' });
      const left = [f.script, f.code].filter(Boolean).join(' · ') || '体检条目';
      itemHead.appendChild(el('span', { class: 'mono' }, left));
      const mapped = mapStatusText(f.severity || f.level);
      itemHead.appendChild(el('span', { class: `pill ${mapped.cls}` }, mapped.text));
      item.appendChild(itemHead);

      item.appendChild(el('div', undefined, f.message || f.detail || '无详细描述'));
      if (f.file) {
        const loc = typeof f.line === 'number' ? `${f.file}:${f.line}` : f.file;
        item.appendChild(el('div', { class: 'mono' }, loc));
      }
      list.appendChild(item);
    }
    panel.appendChild(list);
  }

  const runs = ad?.runs || [];
  if (runs.length > 0) {
    const wrap = el('div', { class: 'table-wrap' });
    const table = el('table');
    const thead = el('thead');
    const htr = el('tr');
    for (const col of ['脚本', '状态', '退出码', '违规 / 提醒', '时间 / 摘要']) {
      htr.appendChild(el('th', undefined, col));
    }
    thead.appendChild(htr);
    table.appendChild(thead);

    const tbody = el('tbody');
    for (const run of runs) {
      const tr = el('tr');
      tr.appendChild(el('td', { class: 'mono' }, run.script || '-'));
      const stTd = el('td');
      const mapped = mapStatusText(run.status);
      stTd.appendChild(el('span', { class: `pill ${mapped.cls}` }, mapped.text));
      tr.appendChild(stTd);
      tr.appendChild(el('td', { class: 'mono' }, run.returncode !== undefined ? String(run.returncode) : '-'));
      tr.appendChild(el('td', undefined, `${run.violations ?? 0} / ${run.warnings ?? 0}`));
      tr.appendChild(el('td', undefined, [run.timestamp, run.summary].filter(Boolean).join(' · ') || '-'));
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    panel.appendChild(wrap);
  }

  return panel;
}

function renderAnomaliesTab(ov: DashboardOverview): HTMLElement {
  const panel = el('section', { class: 'panel' });
  const head = el('div', { class: 'panel-head' });
  head.appendChild(el('div', { class: 'panel-title' }, '实验异常与翻车记录'));
  head.appendChild(el('div', { class: 'panel-sub' }, '兼容解析 YAML 异常单与 [ANOMALY LOG] 7 字段记录块。'));
  panel.appendChild(head);

  if (state.detailLoading && !state.details.anomalies) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '正在加载异常记录...'));
    return panel;
  }

  const ad = state.details.anomalies;
  const items = ad?.anomalies || ad?.records || ad?.items || ov.anomalies || [];
  if (items.length === 0) {
    panel.appendChild(el('div', { class: 'panel-sub' }, '当前工作区暂无异常记录。'));
    return panel;
  }

  const list = el('div', { class: 'detail-list' });
  for (const itemData of items) {
    const item = el('div', { class: 'detail-item' });
    const itemHead = el('div', { class: 'detail-item-head' });
    const title = itemData.title || itemData.anomaly_type || itemData.type || itemData.id || '异常记录';
    itemHead.appendChild(el('strong', undefined, title));

    const badgeGroup = el('div', { class: 'actions-group' });
    if (itemData.format) badgeGroup.appendChild(el('span', { class: 'chip' }, itemData.format));
    const mapped = mapStatusText(itemData.status || itemData.severity || 'warn');
    badgeGroup.appendChild(el('span', { class: `pill ${mapped.cls}` }, itemData.status || mapped.text));
    itemHead.appendChild(badgeGroup);
    item.appendChild(itemHead);

    const phenom = itemData.phenomenon || itemData.description;
    if (phenom) {
      item.appendChild(el('div', undefined, `现象：${phenom}`));
    }
    if (itemData.impact) {
      item.appendChild(el('div', { class: 'panel-sub' }, `可信度影响：${itemData.impact}`));
    }
    const action = itemData.action || itemData.resolution;
    if (action) {
      item.appendChild(el('div', { class: 'panel-sub' }, `处置动作：${action}`));
    }
    const meta = [itemData.timestamp || itemData.date, itemData.source].filter(Boolean).join(' · ');
    if (meta) {
      item.appendChild(el('div', { class: 'mono' }, meta));
    }
    list.appendChild(item);
  }
  panel.appendChild(list);
  return panel;
}

function render(): void {
  const root = document.getElementById('app');
  if (!root) return;
  root.replaceChildren();

  const ov = state.overview;
  root.appendChild(renderTopbar(ov));

  if (state.banner) {
    const b = el('div', { class: `status-banner ${state.banner.kind}` });
    b.appendChild(el('span', undefined, state.banner.text));
    const closeBtn = el('button', { type: 'button', class: 'btn' }, '关闭');
    closeBtn.addEventListener('click', () => {
      state.banner = null;
      render();
    });
    b.appendChild(closeBtn);
    root.appendChild(b);
  }

  if (state.loading && !ov) {
    const loadingCard = el('section', { class: 'empty-card' });
    loadingCard.appendChild(el('h2', { class: 'empty-title' }, '正在连接科研看板...'));
    loadingCard.appendChild(el('p', { class: 'empty-desc' }, '正在同步当前项目阶段、预计算指纹与红线体检状态。'));
    root.appendChild(loadingCard);
    return;
  }

  if (!ov || ov.bound === false) {
    root.appendChild(renderEmptyState(ov));
    return;
  }

  const strip = el('div', { class: 'status-strip' });
  strip.appendChild(el('span', { class: 'mono' }, `工作区：${ov.project_root || ov.project_name || '已连接'}`));
  if (ov.updated_at) {
    strip.appendChild(el('span', undefined, `更新于 ${ov.updated_at}`));
  }
  root.appendChild(strip);

  if (state.activeTab === 'overview') {
    root.appendChild(renderSummaryCards(ov));
    root.appendChild(renderOverviewStageBackbone(ov));
    root.appendChild(renderMatrixPanel(ov));
    root.appendChild(renderTimelinePanel(ov));
  } else if (state.activeTab === 'stages') {
    root.appendChild(renderStagesTab(ov));
  } else if (state.activeTab === 'precompute') {
    root.appendChild(renderPrecomputeTab());
  } else if (state.activeTab === 'audits') {
    root.appendChild(renderAuditsTab());
  } else if (state.activeTab === 'anomalies') {
    root.appendChild(renderAnomaliesTab(ov));
  }
}

// Register all handlers BEFORE app.connect() so no notification is missed.
app.ontoolinput = (params) => {
  state.loading = true;
  state.banner = null;
  const args = params.arguments as Record<string, unknown> | undefined;
  const reqTab = args?.tab;
  if (typeof reqTab === 'string' && TAB_ITEMS.some((t) => t.key === reqTab)) {
    state.activeTab = reqTab as TabKey;
  }
  render();
};

app.ontoolresult = (result) => {
  state.loading = false;
  if (result.isError) {
    state.banner = { kind: 'error', text: extractErrorText(result) };
    render();
    return;
  }
  const payload = extractPayload<DashboardOverview>(result);
  if (payload) {
    state.overview = payload;
    state.details = {};
    if (payload.tab && TAB_ITEMS.some((t) => t.key === payload.tab)) {
      state.activeTab = payload.tab;
    }
  }
  render();
  if (state.activeTab !== 'overview' && state.overview?.bound !== false) {
    void fetchTabDetail(state.activeTab, true);
  }
};

app.ontoolcancelled = (params) => {
  state.loading = false;
  state.detailLoading = false;
  state.auditRunning = false;
  state.banner = {
    kind: 'warn',
    text: params.reason ? `操作已取消：${params.reason}` : '当前工具调用已取消。',
  };
  render();
};

app.onhostcontextchanged = (ctx) => {
  applyContext(ctx);
};

async function boot(): Promise<void> {
  render();
  try {
    await app.connect();
    state.hostCaps = app.getHostCapabilities();
    applyContext(app.getHostContext());
    render();
  } catch (err) {
    state.loading = false;
    state.banner = { kind: 'error', text: `MCP App 初始化失败：${String(err)}` };
    render();
  }
}

void boot();
