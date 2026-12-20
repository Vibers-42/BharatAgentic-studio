// The visual agent builder. Drag sources and tools onto the canvas (or click to add), connect them to the
// Agent by drawing a line, configure blocks, save/load agents, and run a question. Everything is checked
// and executed by the api (POST /pipeline/validate, /pipeline/run); blocks light up from the api's own
// Server-Sent Events as they arrive. Nothing here simulates a run.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addEdge, Background, Controls, MiniMap, ReactFlow, ReactFlowProvider, useEdgesState, useNodesState, useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api } from "../api.js";
import Icon from "../Icon.jsx";
import VersionsButton from "./Versions.jsx"; // Task 2
import ShareButton from "./SharePanel.jsx"; // Task 1
import { runPipeline } from "../sse.js";
import ConfigPanel from "./ConfigPanel.jsx";
import DesignDialog, { DesignNotes } from "./DesignDialog.jsx";
import {
  applyEvent, autoLayout, defaultCanvas, edgesWithActivity, errorsByNode, fromGraph, newNode, NODE_KINDS, PALETTE, targetHandle, toGraph,
} from "./graphModel.js";
import PipelineNode, { kindLabel } from "./PipelineNode.jsx";
import { t, useLang } from "../i18n/index.js";
import RunConsole from "./RunConsole.jsx";

const nodeTypes = { pipeline: PipelineNode };
const DRAG_TYPE = "application/x-bharat-node";
const NO_ERRORS = { byNode: {}, general: [] };
// Palette hints: "builder.hints.pdf" etc.

function BuilderInner({ project }) {
  useLang(); // re-render when the language changes
  const start = useMemo(() => defaultCanvas(), []);
  const flow = useReactFlow();
  const [nodes, setNodes, onNodesChange] = useNodesState(start.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(start.edges);
  const [selectedId, setSelectedId] = useState(null);
  const [graphId, setGraphId] = useState(null);
  const [name, setName] = useState("My agent");
  const [savedJson, setSavedJson] = useState(null);
  const [saved, setSaved] = useState([]);
  const [models, setModels] = useState([]);
  const [tools, setTools] = useState(null);
  const [sources, setSources] = useState([]);   // the project's knowledge registry
  const [meta, setMeta] = useState(null);       // the opened agent: creator, can_edit
  const [errors, setErrors] = useState(NO_ERRORS);
  const [toast, setToast] = useState(null);
  const [statuses, setStatuses] = useState({});
  const [toolActivity, setToolActivity] = useState({});
  const [question, setQuestion] = useState("");
  const [chat, setChat] = useState([]); // the test chat: finished turns of this canvas, so follow-ups work
  const [streamed, setStreamed] = useState("");
  const [result, setResult] = useState(null);
  const [log, setLog] = useState([]);
  const [runTools, setRunTools] = useState([]);
  const [approvals, setApprovals] = useState([]);  // risky tool calls waiting for (or given) the user's decision
  const [runError, setRunError] = useState("");
  const [busy, setBusy] = useState(false);
  const [panel, setPanel] = useState("inspect");
  const [designing, setDesigning] = useState(false);   // the "generate from a description" dialog is open
  const [design, setDesign] = useState(null);          // notes about the last generated agent
  const [designSeed, setDesignSeed] = useState("");     // an example picked on the start card, prefilled in the dialog
  const [heroHidden, setHeroHidden] = useState(false);  // the start card was dismissed
  const questionRef = useRef(null);
  const runAbort = useRef(null);  // Stop: cancels the streaming run (the api stops when the stream closes)
  const canvasRef = useRef(null);

  // Fit the drawing to the canvas whenever the canvas gets a new size: when the builder is first shown
  // (it starts hidden if the app opens on another screen), when the window is resized, or on rotation.
  useEffect(() => {
    if (!canvasRef.current) return undefined;
    let last = { w: 0, h: 0 };
    const ro = new ResizeObserver(([e]) => {
      const { width: w, height: h } = e.contentRect;
      if (w > 0 && h > 0 && (Math.abs(w - last.w) > 40 || Math.abs(h - last.h) > 40)) {
        last = { w, h };
        requestAnimationFrame(() => flow.fitView({ padding: 0.15, maxZoom: 1 }));
      }
    });
    ro.observe(canvasRef.current);
    return () => ro.disconnect();
  }, [flow]);

  const say = useCallback((text, tone = "ok") => setToast({ text, tone, id: Date.now() }), []);
  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  const refreshSaved = useCallback(() => {
    api(`/graphs?project_id=${project.id}&archived=true`).then(setSaved).catch(() => {});
  }, [project.id]);
  const refreshSources = useCallback(() => api(`/projects/${project.id}/sources`).then(setSources).catch(() => setSources([])),
    [project.id]);
  useEffect(() => {
    refreshSaved();
    api("/models").then((d) => setModels(d.models)).catch(() => {});
    // Built-in MCP servers, then the ones added to this project (every call to those waits for approval).
    Promise.all([
      api("/tools").catch(() => ({ mcp_servers: [{ name: "orders-db", ok: false, error: t("builder.noApi"), tools: [] }] })),
      api(`/projects/${project.id}/mcp-servers`).catch(() => []),
    ]).then(([builtIn, added]) => setTools({ ...builtIn, mcp_servers: [...(builtIn.mcp_servers || []), ...added.map((s) => ({
      name: s.server, label: s.name, external: true, ok: !s.last_error, error: s.last_error,
      tools: s.tools.map((x) => ({ ...x, read_only: false })) }))] }));
  }, [refreshSaved, project.id]);
  useEffect(() => { refreshSources(); }, [refreshSources]);
  // Contributors and managers edit; viewers (and contributors on someone else's agent) open and run saved agents.
  const canEdit = graphId ? !!meta?.can_edit : project.can_contribute;

  const graph = () => toGraph(nodes, edges);
  const currentJson = JSON.stringify(toGraph(nodes, edges)) + name;
  const dirty = savedJson !== currentJson;
  const modelLabel = Object.fromEntries(models.map((m) => [m.key, m.label]));

  // Status, validation marks, source contents and tool results are layered onto the nodes for display only.
  const byId = Object.fromEntries(sources.map((s) => [s.id, s]));
  const shownNodes = nodes.map((n) => {
    const src = byId[n.data.config.source_ref];
    return {
      ...n,
      data: {
        ...n.data, status: statuses[n.id], invalid: errors.byNode[n.id],
        source: src ? { chunks: src.chunk_count, files: 1, file: src.title, file_names: [src.title], status: src.status } : null,
        tool: toolActivity[n.id], modelLabel: modelLabel[n.data.config.model],
      },
    };
  });
  const shownEdges = edgesWithActivity(edges, statuses);
  const selected = nodes.find((n) => n.id === selectedId) || null;
  const agentId = nodes.find((n) => n.data.type === "agent")?.id;
  const agent = nodes.find((n) => n.id === agentId);

  // A line into the Agent always enters the side that matches the block (sources left, tools right).
  const onConnect = useCallback((c) => {
    const typeOf = (id) => nodes.find((n) => n.id === id)?.data.type;
    const into = typeOf(c.target) === "agent" ? { targetHandle: targetHandle(typeOf(c.source)) } : {};
    setEdges((es) => addEdge({ ...c, ...into, id: `${c.source}->${c.target}` }, es));
  }, [setEdges, nodes]);

  function tidy() {
    setNodes((ns) => autoLayout(ns));
    setTimeout(() => flow.fitView({ padding: 0.15, duration: 300 }), 50);
  }

  // Dropped blocks go where they were dropped; clicked blocks go to the next free place in their column
  // (sources left of the Agent, tools right of it), and the view is fitted so the new block is visible.
  function addNode(kind, position) {
    const node = newNode(kind, nodes, position ? { x: position.x - 100, y: position.y - 30 } : null);
    setNodes((ns) => [...ns, node]);
    setSelectedId(node.id);
    setPanel("inspect");
    if (!position) setTimeout(() => flow.fitView({ padding: 0.15, maxZoom: 1, duration: 250 }), 50);
  }

  function onDrop(e) {
    e.preventDefault();
    const kind = e.dataTransfer.getData(DRAG_TYPE);
    if (!NODE_KINDS[kind]) return;
    addNode(kind, flow.screenToFlowPosition({ x: e.clientX, y: e.clientY }));
  }

  function updateConfig(config) {
    setNodes((ns) => ns.map((n) => (n.id === selectedId ? { ...n, data: { ...n.data, config } } : n)));
  }

  function setConnected(on) {
    if (!selectedId || !agentId) return;
    setEdges((es) => (on
      ? addEdge({ id: `${selectedId}->${agentId}`, source: selectedId, target: agentId, targetHandle: targetHandle(selected?.data.type) }, es)
      : es.filter((e) => !(e.source === selectedId && e.target === agentId))));
  }

  function removeSelected() {
    setNodes((ns) => ns.filter((n) => n.id !== selectedId));
    setEdges((es) => es.filter((e) => e.source !== selectedId && e.target !== selectedId));
    setSelectedId(null);
  }

  async function validate(quiet) {
    try {
      const data = await api(`/pipeline/validate?project_id=${project.id}`, { method: "POST", body: graph() });
      setErrors(errorsByNode(data.errors || []));
      if (!quiet) say(data.valid ? t("builder.valid") : t("builder.problemsFound", { n: data.errors.length }), data.valid ? "ok" : "err");
      return data.valid === true;
    } catch (err) {
      say(err.message, "err");
      return false;
    }
  }

  async function save() {
    try {
      const data = graphId
        ? await api(`/graphs/${graphId}`, { method: "PUT", body: { name, graph: graph() } })
        : await api("/graphs", { method: "POST", body: { project_id: project.id, name, graph: graph() } });
      setErrors(NO_ERRORS);
      if (!graphId) setMeta({ can_edit: true });
      setGraphId(data.id);
      setSavedJson(currentJson);
      say(graphId ? t("builder.saved", { name }) : t("builder.savedNew", { id: data.id, project: project.name }));
      refreshSaved();
    } catch (err) {
      if (err.status === 422) {
        setErrors(errorsByNode(err.data?.detail?.errors || []));
        say(t("builder.notSavedFix"), "err");
      } else say(t("builder.notSaved", { error: err.message }), "err");
    }
  }

  async function duplicate() {
    try {
      const r = await api(`/graphs/${graphId}/duplicate`, { method: "POST" });
      refreshSaved();
      await load(r.id);
      say(t("builder.duplicated", { name: r.name }));
    } catch (err) { say(err.message, "err"); }
  }

  async function archive(on) {
    try {
      await api(`/graphs/${graphId}/archive`, { method: "POST", body: { archived: on } });
      setMeta((m) => ({ ...m, archived: on }));
      refreshSaved();
      say(on ? t("builder.archived", { name }) : t("builder.restored", { name }));
    } catch (err) { say(err.message, "err"); }
  }

  function resetRun() {
    setStatuses({});
    setToolActivity({});
    setResult(null);
    setStreamed("");
    setLog([]);
    setRunTools([]);
    setApprovals([]);
    setRunError("");
  }

  async function load(id) {
    if (!id) return;
    try {
      const raw = await api(`/graphs/${id}`);
      const g = fromGraph(raw);
      const label = raw.meta?.name || `Agent ${id}`;
      setMeta(raw.meta || null);
      setNodes(g.nodes);
      setEdges(g.edges);
      setGraphId(Number(id));
      setName(label);
      setSavedJson(JSON.stringify(toGraph(g.nodes, g.edges)) + label);
      setErrors(NO_ERRORS);
      setSelectedId(null);
      setDesign(null);
      resetRun();
      setChat([]);
      setTimeout(() => flow.fitView({ padding: 0.15, maxZoom: 1, duration: 300 }), 50);
      say(t("builder.opened", { name: label }));
    } catch (err) {
      say(t("builder.openFailed", { id, error: err.message }), "err");
    }
  }

  function startNew() {
    const g = defaultCanvas();
    setNodes(g.nodes);
    setEdges(g.edges);
    setGraphId(null);
    setMeta(null);
    setName("My agent");
    setSavedJson(null);
    setErrors(NO_ERRORS);
    setSelectedId(null);
    setDesign(null);
    resetRun();
    setChat([]);
    setTimeout(() => flow.fitView({ padding: 0.15, maxZoom: 1, duration: 300 }), 50);
  }

  // A generated agent replaces the canvas as a new, unsaved agent; its notes show beside the canvas.
  function applyDesign(data) {
    const g = fromGraph(data.graph);
    refreshSources();  // the design may reuse sources added since the builder opened (another tab, the API)
    setNodes(g.nodes);
    setEdges(g.edges);
    setGraphId(null);
    setMeta(null);
    setName(data.name || "My agent");
    setSavedJson(null);
    setErrors(NO_ERRORS);
    setSelectedId(null);
    resetRun();
    setChat([]);
    setDesign(data);
    setDesigning(false);
    setPanel("inspect");
    // Fit once the new blocks are drawn, and again after React Flow has measured them (sizes arrive a moment later).
    setTimeout(() => flow.fitView({ padding: 0.15, maxZoom: 1, duration: 300 }), 50);
    setTimeout(() => flow.fitView({ padding: 0.15, maxZoom: 1, duration: 300 }), 400);
    say(t("builder.designed", { name: data.name, model: data.generation.label.split(":")[0], s: (data.generation.ms / 1000).toFixed(1) }));
  }

  function askSuggested(q) {
    setQuestion(q);
    openRun();
  }

  async function run(e) {
    e?.preventDefault();
    if (busy || !question.trim()) return;
    resetRun();
    setPanel("run");
    if (canEdit && !(await validate(true))) {
      setRunError(t("builder.notValid"));
      return;
    }
    setBusy(true);
    const t0 = performance.now();
    const asked = question;
    let final = null;
    let tools = [];
    const history = chat.flatMap((c) => [{ role: "user", text: c.question.slice(0, 1500) }, { role: "assistant", text: (c.result.answer || "").slice(0, 1500) }]).slice(-8);
    try {
      // Editors run the canvas as drawn (unsaved edits included) inside this project; everyone else runs the
      // saved agent. The api decides from its own records which sources each may search.
      const body = canEdit
        ? { question, history, graph: graph(), ...(graphId ? { graph_id: graphId } : { project_id: project.id }) }
        : { question, history, graph_id: graphId };
      runAbort.current = new AbortController();
      await runPipeline(body, (ev) => {
        if (ev.type !== "token") setLog((l) => [...l, { t: performance.now() - t0, ev }]);
        setStatuses((s) => applyEvent(s, ev));
        if (ev.type === "token") setStreamed((t) => t + ev.text);
        if (ev.type === "token_reset") setStreamed("");
        if (ev.type === "tool_call") {
          setToolActivity((a) => ({ ...a, [ev.node_id]: { tool: ev.tool, pending: true } }));
          setRunTools((t) => [...t, { node_id: ev.node_id, tool: ev.tool, args: ev.args, pending: true }]);
        }
        if (ev.type === "tool_result") {
          tools = [...tools, ev];
          setToolActivity((a) => ({ ...a, [ev.node_id]: ev }));
          setRunTools((t) => [...t.filter((x) => !(x.pending && x.node_id === ev.node_id)), ev]);
        }
        if (ev.type === "approval_required") setApprovals((a) => [...a, { ask: ev, decision: null }]);
        if (ev.type === "approval_result") setApprovals((a) => a.map((x) => (x.ask.approval_id === ev.approval_id ? { ...x, decision: ev.decision } : x)));
        if (ev.type === "result") { setResult(ev); final = ev; }
        if (ev.type === "error") setRunError(ev.code === "access_revoked" ? t("builder.revoked") : `${ev.stage}: ${ev.message}`);
      }, runAbort.current.signal);
    } catch (err) {
      setRunError(err.name === "AbortError" ? t("builder.stopped") : err.message);
    } finally {
      setBusy(false);
    }
    if (final) { // the answer moves into the test chat; the canvas keeps this run's block statuses and log
      setChat((c) => [...c, { question: asked, result: final, tools }]);
      setResult(null);
      setStreamed("");
      setRunTools([]);
      setQuestion("");
    }
  }

  function openRun() {
    setPanel("run");
    setTimeout(() => questionRef.current?.focus(), 30);
  }

  // A fresh, untouched canvas invites the headline feature: describe the assistant and let it be built.
  const showHero = !heroHidden && !graphId && !design && canEdit && project.can_contribute && nodes.length === 5;

  const problemCount = errors.general.length + Object.values(errors.byNode).reduce((n, m) => n + m.length, 0);
  const agentModel = agent ? models.find((m) => m.key === (agent.data.config.model || "groq")) : null;
  const agentInfo = agent ? `${t("builder.runsOn", { model: agentModel?.label || agent.data.config.model })}${agent.data.config.local_only ? ` · ${t("projects.localOnly")}` : ""}` : "";

  return (
    <section className="builder" aria-label={t("builder.label")}>
      <header className="builder-bar">
        <div className="builder-title">
          <input className="title-input" value={name} onChange={(e) => setName(e.target.value)} aria-label={t("builder.name")} maxLength={80} />
          <span className={`pill ${graphId ? (dirty ? "warn" : "ok") : "idle"}`}>
            {graphId ? (dirty && canEdit ? t("builder.unsaved") : `${t("builder.savedPill")} · #${graphId}`) : t("builder.notSavedPill")}
          </span>
          {!canEdit && <span className="pill idle" title={t("builder.readOnlyHint")}>{t("builder.readOnly")}</span>}
        </div>
        <div className="builder-actions">
          <select className="select-sm" value="" onChange={(e) => load(e.target.value)} aria-label={t("builder.openSaved")}>
            <option value="">{t("builder.openAgent")}</option>
            {saved.map((s) => <option key={s.id} value={s.id}>#{s.id} · {s.name} ({s.created_by_name}){s.archived ? ` · ${t("builder.archivedTag")}` : ""}</option>)}
          </select>
          <button className="btn magic" onClick={() => { setDesignSeed(""); setDesigning(true); }} disabled={!project.can_contribute}
            title={project.can_contribute ? t("builder.genHint") : t("builder.onlyContrib")}>
            <Icon name="sparkle" size={15} /> <span className="hide-sm">{t("builder.generate")}</span>
          </button>
          <button className="btn ghost" onClick={startNew} title={t("builder.newHint")}><Icon name="newfile" size={15} /> <span className="hide-sm">{t("builder.new")}</span></button>
          <button className="btn ghost" onClick={tidy} title={t("builder.tidyHint")}><Icon name="builder" size={15} /> <span className="hide-sm">{t("builder.tidy")}</span></button>
          <button className="btn ghost" onClick={() => validate(false)} title={t("builder.validateHint")}><Icon name="validate" size={15} /> <span className="hide-sm">{t("builder.validate")}</span></button>
          <button className="btn" onClick={save} disabled={!canEdit || (graphId && !dirty)} title={canEdit ? "" : t("builder.onlyCreatorSave")}><Icon name="save" size={15} /> {graphId ? t("common.save") : t("builder.saveAgent")}</button>
          <VersionsButton graphId={graphId} canEdit={canEdit} dirty={dirty}
            onRestored={async (n) => { await load(graphId); say(t("builder.rolledBack", { n })); }} />{/* Task 2 */}
          <ShareButton graphId={graphId} canEdit={canEdit} dirty={dirty} />{/* Task 1 */}
          {graphId && project.can_contribute && (
            <button className="btn ghost" onClick={duplicate} title={t("builder.duplicateHint")}><Icon name="newfile" size={15} /> <span className="hide-sm">{t("builder.duplicate")}</span></button>)}
          {graphId && canEdit && (
            <button className="btn ghost" onClick={() => archive(!meta?.archived)} title={meta?.archived ? t("builder.restoreHint") : t("builder.archiveHint")}>
              <Icon name={meta?.archived ? "refresh" : "trash"} size={15} /> <span className="hide-sm">{meta?.archived ? t("builder.restore") : t("builder.archive")}</span></button>)}
          <button className="btn primary" onClick={openRun}><Icon name="play" size={14} /> {t("db.run")}</button>
        </div>
      </header>

      <div className="builder-body">
        <aside className="palette" aria-label={t("builder.palette")}>
          <div className="section-label">{t("builder.sources")}</div>
          {PALETTE.filter((k) => NODE_KINDS[k].group === "source").map((k) => <PaletteItem key={k} kind={k} onAdd={addNode} />)}
          <div className="section-label">{t("status.tools")}</div>
          {PALETTE.filter((k) => NODE_KINDS[k].group === "tool").map((k) => <PaletteItem key={k} kind={k} onAdd={addNode} />)}
          <p className="palette-tip"><Icon name="info" size={14} /><span>{t("builder.tip")}</span></p>
        </aside>

        <div className="canvas-wrap">
          {problemCount > 0 && (
            <div className="canvas-banner" role="alert">
              <Icon name="alert" size={15} />
              <span><b>{t("builder.problems", { n: problemCount })}</b> · {[...errors.general, ...Object.entries(errors.byNode).map(([id, m]) => `${id}: ${m[0]}`)][0]}</span>
              <button className="btn ghost sm" onClick={() => setErrors(NO_ERRORS)} aria-label={t("builder.dismiss")}><Icon name="x" size={14} /></button>
            </div>
          )}
          {showHero && (
            <StartCard onGenerate={(seed) => { setDesignSeed(seed || ""); setDesigning(true); }} onDismiss={() => setHeroHidden(true)} />
          )}
          <div className="canvas" data-testid="canvas" ref={canvasRef} onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; }} onDrop={onDrop}>
            <ReactFlow
              nodes={shownNodes}
              edges={shownEdges}
              nodeTypes={nodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onNodeClick={(_, n) => { setSelectedId(n.id); setPanel("inspect"); }}
              onPaneClick={() => setSelectedId(null)}
              deleteKeyCode={["Backspace", "Delete"]}
              defaultEdgeOptions={{ type: "smoothstep" }}
              fitView
              fitViewOptions={{ padding: 0.15, maxZoom: 1 }}
              minZoom={0.3}
              proOptions={{ hideAttribution: true }}
            >
              <Background gap={22} size={1.2} />
              <MiniMap position="top-right" pannable zoomable className="minimap" style={{ width: 150, height: 100 }} nodeColor={(n) => `var(--g-${NODE_KINDS[n.data.kind]?.group || "main"})`} maskColor="var(--minimap-mask)" />
              <Controls showInteractive={false} />
            </ReactFlow>
          </div>
          <div className="legend" aria-label={t("builder.legend")}>
            {["running", "done", "searched", "cited", "error"].map((s) => (
              <span key={s}><i className={`dot s-${s}`} /> {t(`builder.status.${s}`)}</span>
            ))}
          </div>
        </div>

        <aside className="side-panel" aria-label={t("builder.side")}>
          <div className="tabs" role="tablist">
            <button role="tab" aria-selected={panel === "inspect"} className={panel === "inspect" ? "on" : ""} onClick={() => setPanel("inspect")}>
              <Icon name="builder" size={14} /> {t("builder.inspector")}
            </button>
            <button role="tab" aria-selected={panel === "run"} className={panel === "run" ? "on" : ""} onClick={openRun}>
              <Icon name="play" size={13} /> {t("db.run")} {busy && <span className="spinner" />}
            </button>
          </div>
          <div className="side-panel-body">
            {panel === "inspect" && !selected && design ? (
              <DesignNotes design={design} onSelectNode={setSelectedId} onAsk={askSuggested} onDismiss={() => setDesign(null)} />
            ) : panel === "inspect" ? (
              <ConfigPanel node={selected} models={models} project={project} tools={tools} sources={sources} canEdit={canEdit}
                connected={!!selected && edges.some((e) => e.source === selected.id && e.target === agentId)}
                onConnect={setConnected} onConfig={updateConfig} onDelete={removeSelected}
                errors={selected ? errors.byNode[selected.id] : null} onChangedSources={refreshSources} />
            ) : (
              <RunConsole question={question} setQuestion={setQuestion} onRun={run} busy={busy} log={log}
                chat={chat} onClearChat={() => { setChat([]); resetRun(); }}
                streamed={streamed} result={result} toolCalls={runTools} runError={runError} approvals={approvals}
                onStop={() => runAbort.current?.abort()} agentInfo={agentInfo} inputRef={questionRef} />
            )}
          </div>
        </aside>
      </div>

      {designing && <DesignDialog project={project} initial={designSeed} onClose={() => setDesigning(false)} onDesigned={applyDesign} />}

      {toast && (
        <div key={toast.id} className={`toast ${toast.tone}`} role="status">
          <Icon name={toast.tone === "err" ? "alert" : "check"} size={15} /> {toast.text}
        </div>
      )}
    </section>
  );
}

const START_EXAMPLES = [["builder.startClinic", "design.ex1"], ["builder.startCollege", "design.ex2"], ["builder.startPharmacy", "design.ex4"]];

function StartCard({ onGenerate, onDismiss }) {
  useLang(); // re-render when the language changes
  return (
    <div className="start-card" role="region" aria-label={t("builder.startLabel")}>
      <button className="btn ghost icon-btn sm start-close" onClick={onDismiss} aria-label={t("builder.hideStart")}><Icon name="x" size={14} /></button>
      <span className="start-icon"><Icon name="sparkle" size={22} /></span>
      <h3>{t("builder.describe")}</h3>
      <p className="muted">{t("builder.describeHint")}</p>
      <div className="start-examples">
        {START_EXAMPLES.map(([label, text]) => (
          <button key={label} type="button" className="suggestion" onClick={() => onGenerate(t(text))} title={t(text)}>{t(label)}</button>
        ))}
      </div>
      <button className="btn magic lg" onClick={() => onGenerate("")}><Icon name="sparkle" size={16} /> {t("builder.generateAgent")}</button>
      <span className="muted small">{t("builder.orDrag")}</span>
    </div>
  );
}

function PaletteItem({ kind, onAdd }) {
  const spec = NODE_KINDS[kind];
  return (
    <button type="button" className={`palette-item group-${spec.group}`} draggable
      onDragStart={(e) => { e.dataTransfer.setData(DRAG_TYPE, kind); e.dataTransfer.effectAllowed = "copy"; }}
      onClick={() => onAdd(kind)} title={t("builder.addHint", { name: kindLabel(kind, spec.label) })}>
      <span className={`chip-icon group-${spec.group}`}><Icon name={kind} size={16} /></span>
      <span className="palette-text">
        <strong>{kindLabel(kind, spec.label)}</strong>
        <span className="muted small">{t(`builder.hints.${kind}`)}</span>
      </span>
      <Icon name="plus" size={14} className="palette-plus" />
    </button>
  );
}

export default function Builder(props) {
  // The canvas works inside one project (its agents and its knowledge).
  return (
    <ReactFlowProvider>
      <BuilderInner {...props} />
    </ReactFlowProvider>
  );
}
