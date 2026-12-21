"use strict";

const $ = id => document.getElementById(id);
const scope = "/tenants/demo/athletes/athlete-01";
const headers = {"X-Demo-Key": "demo-coach-key", "Content-Type": "application/json"};
let decision = null;
let snapshot = null;
let busy = false;
let activeScenario = null;

async function api(path, method = "GET", body) {
  const response = await fetch(path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.code || "request_failed");
  return data;
}
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function label(code) {
  return String(code).replaceAll("_", " ").replaceAll("-", " ");
}
function number(value, digits = 2) {
  return value === null || value === undefined ? "—" : Number(value).toLocaleString("en-US", {maximumFractionDigits: digits});
}
function line(parent, name, value) {
  const row = element("div", undefined, "list-line");
  row.append(element("span", name), element("strong", value));
  parent.append(row);
}
function observation(id) {
  return snapshot.analytics.observations.find(o => o.observation_id === id)?.value;
}
function showMessage(text, error = false) {
  $("message").textContent = text;
  $("message").className = error ? "error" : "";
}
function buttons() {
  const pending = decision?.state === "PENDING_APPROVAL";
  const approved = decision?.approval != null;
  for (const id of ["reset", "analyze"]) $(id).disabled = busy;
  $("correct").disabled = busy || !snapshot || activeScenario === "success" || snapshot.evidence.import_version >= 2;
  $("approve").disabled = busy || !pending;
  $("reject").disabled = busy || !pending;
  // A stale approval remains available for the operator to explicitly test execution rejection.
  $("execute").disabled = busy || !approved;
  $("execute").textContent = decision?.state === "APPLIED" ? "Replay execution request" :
    decision?.state === "STALE" ? "Test stale execution (blocked)" : "Execute approved action";
}
function render() {
  $("volume").textContent = number(observation("volume-load"), 0);
  $("completion").textContent = number(observation("completed-sets"), 0) + " / " + snapshot.analytics.sets.length;
  $("coverage").textContent = number(100 * observation("known-set-coverage"), 0) + "% measured paired set coverage";
  const velocity = observation("mean-set-velocity");
  $("velocity").textContent = velocity == null ? "—" : number(velocity) + " m/s";
  $("baseline").textContent = "Reference " + number(observation("reference-velocity")) + " m/s · " + number(observation("reference-count"), 0) + " samples";
  $("plan-load").textContent = number(snapshot.plan.load_kg) + " kg";
  $("plan-context").textContent = "Plan v" + snapshot.plan.version + " · " + snapshot.plan.sets + " × " + snapshot.plan.reps;
  $("evidence-version").textContent = "Import v" + snapshot.evidence.import_version;
  $("clock").textContent = "Fixed synthetic clock · " + new Date(snapshot.captured_at).toISOString().replace("T", " ").replace(".000Z", " UTC");
  $("active-scenario").textContent = "Current context: " + (activeScenario === "correction" ? "historical correction" : activeScenario === "success" ? "valid execution & replay" : "saved local session");
  $("sets").replaceChildren();
  $("set-table").replaceChildren();
  for (const set of snapshot.analytics.sets) {
    const row = element("div", undefined, "bar-row");
    const track = element("div", undefined, "track");
    const fill = element("div", undefined, "fill" + (set.status === "complete" ? "" : " incomplete"));
    fill.style.width = Math.max(0, Math.min(100, (set.reps ?? 0) / set.prescribed_reps * 100)) + "%";
    track.append(fill);
    row.append(element("span", label(set.set_id)), track, element("span", number(set.reps,0) + " / " + set.prescribed_reps));
    $("sets").append(row);
    const tr = element("tr");
    const velQuality = snapshot.analytics.missing.find(m => m.startsWith(set.set_id + ":bar_velocity:"))?.split(":").at(-1);
    for (const text of [label(set.set_id), number(set.reps,0), number(set.load_kg), number(set.velocity_m_s) + (velQuality ? " (" + velQuality + ")" : ""), set.quality]) tr.append(element("td",text));
    $("set-table").append(tr);
  }
  $("source").textContent = snapshot.evidence.source_repository + " · " + snapshot.evidence.source_commit.slice(0,12);
  $("revisions").replaceChildren(...snapshot.evidence.records.filter(r => r.source.provider === "forge").map(r =>
    element("span", r.source.record + " · rev " + r.source.revision + (r.source.deleted ? " · deleted" : ""))));
  $("observations").replaceChildren();
  for (const o of snapshot.analytics.observations) line($("observations"),label(o.observation_id),number(o.value) + " " + o.unit);
  const content = $("decision-content");
  content.replaceChildren();
  const state = decision?.state || "Awaiting analysis";
  $("decision-state").textContent = label(state);
  $("decision-state").className = "badge" + (["STALE","EXPIRED","FAILED_VALIDATION","NOT_ANALYZED"].includes(state) ? " warn" : "");
  if (!decision) content.append(element("p","Generate a bounded interpretation from the current evidence. Review the proposal before requesting execution.","muted"));
  else {
    const proposal = decision.proposal;
    const interpretation = proposal.interpretation;
    if (interpretation) {
      content.append(element("p", label(interpretation.interpretation)));
      line(content, "Provider / confidence", proposal.provider + " · " + interpretation.confidence);
      line(content, "Uncertainty", interpretation.uncertainty);
      line(content, "Supporting observation IDs", interpretation.observation_ids.map(label).join(", ") || "—");
      const details = element("details");
      details.append(element("summary","Supporting evidence and limitations"));
      details.append(element("p",interpretation.evidence_ids.join(" · ") || "No references"));
      details.append(element("p",interpretation.limitations.map(label).join(" · ")));
      if (interpretation.missing_information.length) details.append(element("p","Missing or unsuitable: " + interpretation.missing_information.join(", ")));
      content.append(details);
    } else content.append(element("p",label(proposal.reason),"note"));
    if (proposal.action) {
      const box = element("div", undefined, "action-box");
      box.append(element("small","Proposed future external load"), element("strong",number(proposal.action.before_kg) + " → " + number(proposal.action.after_kg) + " kg"),
        element("small","Bound to plan v" + decision.snapshot.plan.version + " · policy v" + decision.snapshot.policy.version + " · evidence v" + decision.snapshot.evidence.import_version));
      content.append(box);
    }
    if (decision.approval) line(content,"Historical approval",decision.approval.reviewer + " · " + decision.approval.fingerprint.slice(0,12));
    if (snapshot.constraints.length) content.append(element("p","Current policy: " + snapshot.constraints.map(label).join(", "),"note"));
  }
  for (const [step, done] of [["evidence",true],["analysis",!!decision],["review",!!decision?.approval],["execution",decision?.state==="APPLIED"]]) {
    document.querySelector('[data-step="' + step + '"]').classList.toggle("done",done);
  }
  buttons();
}
async function refresh() {
  const [athlete, current, decisions, audit] = await Promise.all([
    api(scope),api(scope + "/observations"),api(scope + "/decisions"),api(scope + "/audit")
  ]);
  snapshot = current;
  decision = decisions[0] || null;
  $("athlete").textContent = athlete.name;
  $("session").textContent = label(snapshot.evidence.context.exercise) + " · " + snapshot.evidence.context.session_date + " · synthetic";
  $("event-count").textContent = audit.length + " events";
  $("audit").replaceChildren(...audit.map(event => {
    const li = element("li");
    li.append(element("strong", label(event.event)),element("small",label(event.code) + " · " + event.actor + (event.decision_id ? " · " + event.decision_id : "")));
    return li;
  }));
  if (decision?.state === "APPLIED") {
    const receipt = await api(scope + "/decisions/" + decision.proposal.decision_id + "/receipt");
    $("receipt").textContent = "Receipt persisted · plan v" + receipt.prior_version + " → v" + receipt.plan.version + " · " + receipt.idempotency_key;
  } else $("receipt").textContent = "";
  render();
}
async function perform(action) {
  if (busy) return;
  busy = true; buttons(); showMessage("");
  try { await action(); }
  catch (error) { showMessage("Operation blocked: " + label(error.message),true); }
  finally {
    try { await refresh(); } catch (error) { showMessage("Refresh failed: " + label(error.message),true); }
    busy = false; buttons();
  }
}
$("reset").addEventListener("click", () => perform(async () => {
  const selected = $("scenario").value;
  await api("/demo/scenarios/" + selected,"POST");
  activeScenario = selected;
  showMessage("New isolated synthetic scenario ready.");
  $("correction-explainer").textContent = activeScenario === "correction" ?
    "After approval, import the corrected third set and attempt execution." :
    "Generate, approve, execute and replay the same request. Plan version should advance once.";
}));
$("analyze").addEventListener("click", () => perform(async () => { await api(scope + "/decisions","POST"); }));
$("correct").addEventListener("click", () => perform(async () => {
  await api("/demo/correction","POST"); showMessage("Historical correction imported. Inspect current evidence and approval state.");
}));
for (const op of ["approve","reject"]) $(op).addEventListener("click", () => perform(async () => {
  await api(scope + "/decisions/" + decision.proposal.decision_id + "/" + op,"POST",{proposal_fingerprint:decision.proposal.fingerprint});
  showMessage(op === "approve" ? "Approval recorded. Execution remains a separate operation." : "Proposal rejected.");
}));
$("execute").addEventListener("click", () => perform(async () => {
  const wasApplied = decision.state === "APPLIED";
  await api(scope + "/decisions/" + decision.proposal.decision_id + "/execute","POST",{
    idempotency_key:"ui-" + decision.proposal.decision_id, approval_fingerprint:decision.approval.fingerprint
  });
  showMessage(wasApplied ? "Original receipt returned. No additional plan version created." : "Approved action applied transactionally.");
}));
api("/evaluation").then(report => {
  const m=report.metrics;
  for (const [name,value] of [["Cases passed",m.passed_cases + "/" + m.total_cases],
    ["Unauthorized mutations",m.unauthorized_plan_modifications],["Stale attempts blocked",m.stale_execution_attempts_blocked.passed + "/" + m.stale_execution_attempts_blocked.total]]) {
    const div=element("div"); div.append(element("strong",value),element("small",name)); $("evaluation").append(div);
  }
}).catch(() => { $("evaluation").textContent = "Run make eval to generate the evaluation report."; });
perform(async () => {});
