"use strict";

const $ = id => document.getElementById(id);
const scope = "/tenants/demo/athletes/athlete-01";
const headers = {"X-Demo-Key": "demo-coach-key", "Content-Type": "application/json"};
let decision = null;
let snapshot = null;
let busy = false;
let activeScenario = null;
let instanceId = null;
let loadedInstance = null;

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
function configValues() {
  return {load_kg: Number($("custom-load").value), reps: Number($("custom-reps").value),
    increment_kg: Number($("custom-increment").value), require_velocity: $("custom-velocity-required").checked};
}
function rowsValues() {
  return [...$("custom-rows").rows].map(row => Object.fromEntries(
    [...row.querySelectorAll("[data-key]")].map(input =>
      [input.dataset.key, input.tagName === "SELECT" ? input.value : Number(input.value)])));
}
function drawRows(count, existing = []) {
  const config = configValues();
  const body = $("custom-rows");
  body.replaceChildren();
  for (let index = 0; index < count; index++) {
    const values = existing[index] || {load_kg: config.load_kg, reps: config.reps,
      velocity_m_s: Math.max(.25, .6 - index * .05), load_quality: "measured",
      reps_quality: "measured", velocity_quality: "measured"};
    const row = element("tr");
    row.append(element("td", String(index + 1)));
    for (const [key, title, max, step] of [
      ["load_kg", "Actual weight", 500, "any"], ["load_quality", "Weight quality"],
      ["reps", "Actual reps", 100, "1"], ["reps_quality", "Rep quality"],
      ["velocity_m_s", "Bar velocity", 5, "any"], ["velocity_quality", "Velocity quality"]]) {
      const td = element("td");
      const input = element(key.endsWith("_quality") ? "select" : "input");
      input.dataset.key = key;
      input.setAttribute("aria-label", "Set " + (index + 1) + " " + title);
      if (input.tagName === "SELECT") {
        for (const value of ["measured", "estimated", "missing"]) {
          const option = element("option", label(value)); option.value = value; input.append(option);
        }
      } else {
        input.type = "number"; input.min = "0"; input.max = String(max);
        input.step = step; input.required = true;
      }
      input.value = values[key];
      td.append(input); row.append(td);
    }
    body.append(row);
  }
}
function currentConfigMatches() {
  if (activeScenario !== "sandbox" || !snapshot) return false;
  const cfg = configValues(), slots = snapshot.evidence.context.prescribed;
  return slots.length === Number($("custom-count").value) &&
    slots.every(slot => slot.load_kg === cfg.load_kg && slot.reps === cfg.reps) &&
    snapshot.policy.increment_kg === cfg.increment_kg &&
    snapshot.policy.require_measured_velocity === cfg.require_velocity;
}
function loadCustomFromSnapshot() {
  if (activeScenario !== "sandbox" || !snapshot || loadedInstance === instanceId) return;
  const slots = snapshot.evidence.context.prescribed;
  $("custom-load").value = slots[0].load_kg;
  $("custom-count").value = slots.length; $("custom-reps").value = slots[0].reps;
  $("custom-increment").value = snapshot.policy.increment_kg;
  $("custom-velocity-required").checked = snapshot.policy.require_measured_velocity;
  const rows = slots.map(slot => {
    const assoc = snapshot.evidence.context.associations.find(a => a.set_id === slot.set_id);
    const readings = snapshot.evidence.views.filter(v => v.provider === assoc?.provider && v.record === assoc?.record);
    const result = {};
    for (const [key, quality, metric] of [["load_kg","load_quality","external_load"],["reps","reps_quality","repetitions"],["velocity_m_s","velocity_quality","bar_velocity"]]) {
      const reading = readings.find(v => v.measurement.metric === metric)?.measurement;
      result[key] = reading?.value ?? 0; result[quality] = reading?.quality || "missing";
    }
    return result;
  });
  drawRows(slots.length, rows); loadedInstance = instanceId;
}
function updateSandboxButtons() {
  $("start-custom").disabled = busy;
  $("apply-custom").disabled = busy || !currentConfigMatches();
  $("sandbox-status").textContent = activeScenario !== "sandbox"
    ? "Start a new custom scenario. The original examples are preserved."
    : currentConfigMatches()
      ? "Edit actual measurements and apply a revision. Any affected approval becomes stale."
      : "Prescription or policy changed. Start a new custom scenario to use these settings.";
}
function buttons() {
  const pending = decision?.state === "PENDING_APPROVAL";
  const approved = decision?.approval != null;
  for (const id of ["reset", "analyze"]) $(id).disabled = busy;
  $("correct").disabled = busy || !snapshot || (activeScenario === "success" || activeScenario === "sandbox") || snapshot.evidence.import_version >= 2;
  $("approve").disabled = busy || !pending;
  $("reject").disabled = busy || !pending;
  // A stale approval remains available for the operator to explicitly test execution rejection.
  $("execute").disabled = busy || !approved;
  $("execute").textContent = decision?.state === "APPLIED" ? "Replay execution request" :
    decision?.state === "STALE" ? "Test stale execution (blocked)" : "3. Apply approved change";
  for (const id of ["quick-correction","quick-success","quick-custom","fill-prescription"]) $(id).disabled = busy;
  updateSandboxButtons();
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
  $("active-scenario").textContent = "Current context: " + (activeScenario === "correction" ? "historical correction" : activeScenario === "success" ? "valid execution & replay" : activeScenario === "sandbox" ? "custom training sandbox" : "saved local session");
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
  $("source").textContent = snapshot.evidence.source_repository === "local-sandbox" ? "Locally authored synthetic measurements" : snapshot.evidence.source_repository + " · " + snapshot.evidence.source_commit.slice(0,12);
  $("revisions").replaceChildren(...snapshot.evidence.records.filter(r => ["forge","sandbox"].includes(r.source.provider)).map(r =>
    element("span", r.source.record + " · rev " + r.source.revision + (r.source.deleted ? " · deleted" : ""))));
  $("observations").replaceChildren();
  for (const o of snapshot.analytics.observations) line($("observations"),label(o.observation_id),number(o.value) + " " + o.unit);
  const chart = $("velocity-chart");
  chart.replaceChildren(element("h3", "Velocity comparison"));
  const reference = observation("reference-velocity");
  const speedRows = snapshot.analytics.sets.map(set => [label(set.set_id), set.velocity_m_s]);
  speedRows.push(["Historical mean", reference]);
  const maxSpeed = Math.max(1, ...speedRows.map(row => row[1] ?? 0));
  for (const [name, value] of speedRows) {
    const row = element("div", undefined, "bar-row");
    const track = element("div", undefined, "track");
    const fill = element("div", undefined, "fill" + (name === "Historical mean" ? " reference" : ""));
    fill.style.width = (value == null ? 0 : value / maxSpeed * 100) + "%";
    track.append(fill);
    row.append(element("span", name), track, element("span", value == null ? "Unavailable" : number(value) + " m/s"));
    chart.append(row);
  }
  const delta = observation("velocity-relative-change");
  chart.append(element("p", delta == null ? "No comparable historical reference for this prescription." :
    "Measured mean versus historical reference: " + number(delta) + "% (descriptive only).", "muted"));
  const content = $("decision-content");
  content.replaceChildren();
  const state = decision?.state || "Awaiting analysis";
  $("decision-state").textContent = label(state);
  $("decision-state").className = "badge" + (["STALE","EXPIRED","FAILED_VALIDATION","NOT_ANALYZED"].includes(state) ? " warn" : "");
  const guidance = {
    PENDING_APPROVAL: "The coach's configured criteria permit this proposal. Review and approve it; approval alone will not change the plan.",
    APPROVED: "The proposal is approved. Apply it now, or revise the evidence first to test whether the approval remains valid.",
    STALE: "The original decision is no longer valid. The current prescription is unchanged by this decision. Analyze the latest evidence.",
    APPLIED: "The approved action was applied. Replay the same request to verify that the plan does not change twice.",
    NO_ACTION: "No change proposed. Review the current policy criteria and measured completion.",
    ABSTAINED: "The engine did not propose a change. Review missing or incompatible evidence.",
    REJECTED: "The coach rejected the proposal. No plan change was applied.",
    EXPIRED: "The proposal expired. Generate a new analysis.",
    FAILED_VALIDATION: "The provider response failed validation. No plan change was authorized.",
    NOT_ANALYZED: "The reasoning provider could not produce a usable analysis."
  };
  const explanation = guidance[state] || "Analyze the current evidence to see whether the synthetic coach's criteria permit a change.";
  $("next-step").textContent = explanation;
  content.append(element("p", explanation, "result-explanation" + (["STALE","EXPIRED","FAILED_VALIDATION","NOT_ANALYZED"].includes(state) ? " blocked" : "")));
  if (!decision) content.append(element("p","Generate a bounded interpretation from the current evidence. Review the proposal before requesting execution.","muted"));
  else {
    const proposal = decision.proposal;
    const interpretation = proposal.interpretation;
    if (interpretation) {
      const descriptions = {completion_supports_policy_option: "Measured completion supports the configured progression option.",
        completion_criteria_unmet: "The prescribed work was not fully completed.",
        insufficient_evidence: "Required evidence is missing or unsuitable.",
        review_context: "Review the current training context before proceeding.",
        analysis_unavailable: "Analysis is unavailable."};
      content.append(element("p", descriptions[interpretation.interpretation] || label(interpretation.interpretation)));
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
  const [athlete, current, decisions, audit, demo] = await Promise.all([
    api(scope),api(scope + "/observations"),api(scope + "/decisions"),api(scope + "/audit"),api("/demo/context")
  ]);
  snapshot = current;
  activeScenario = demo.scenario; instanceId = demo.instance_id;
  loadCustomFromSnapshot();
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
function startExample(selected) { return perform(async () => {
  await api("/demo/scenarios/" + selected,"POST");
  activeScenario = selected;
  showMessage("New isolated synthetic scenario ready.");
  $("correction-explainer").textContent = activeScenario === "correction" ?
    "After approval, import the corrected third set and attempt execution." :
    "Generate, approve, execute and replay the same request. Plan version should advance once.";
}); }
$("reset").addEventListener("click", () => startExample($("scenario").value));
$("quick-correction").addEventListener("click", () => { $("scenario").value = "correction"; startExample("correction"); });
$("quick-success").addEventListener("click", () => { $("scenario").value = "success"; startExample("success"); });
$("quick-custom").addEventListener("click", () => { $("sandbox-panel").open = true; $("sandbox-panel").scrollIntoView({behavior:"smooth"}); });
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
drawRows(3);
$("sandbox-form").addEventListener("submit", event => event.preventDefault());
$("sandbox-form").addEventListener("input", updateSandboxButtons);
$("custom-count").addEventListener("change", () => {
  const count = Number($("custom-count").value);
  if (Number.isInteger(count) && count >= 1 && count <= 12) drawRows(count, rowsValues());
  updateSandboxButtons();
});
$("fill-prescription").addEventListener("click", () => {
  const cfg = configValues();
  drawRows($("custom-rows").rows.length, rowsValues().map(row => ({...row, load_kg: cfg.load_kg, reps: cfg.reps, load_quality:"measured", reps_quality:"measured"})));
});
function sandboxPayload() {
  if (!$("sandbox-form").reportValidity()) return null;
  const rows = rowsValues();
  if (rows.length !== Number($("custom-count").value)) {
    showMessage("Update the set count before continuing.", true); return null;
  }
  return {...configValues(), rows};
}
$("start-custom").addEventListener("click", () => {
  const payload = sandboxPayload(); if (!payload) return;
  perform(async () => {
    await api("/demo/sandbox/start", "POST", payload);
    showMessage("Custom scenario started. Analyze the new evidence.");
  });
});
$("apply-custom").addEventListener("click", () => {
  const payload = sandboxPayload(); if (!payload || !currentConfigMatches()) return;
  perform(async () => {
    await api("/demo/sandbox/evidence", "POST", {instance_id: instanceId, expected_version: snapshot.evidence.import_version, rows: payload.rows});
    showMessage("Measurement revision applied. Check the updated analytics and decision status.");
  });
});
perform(async () => {});
