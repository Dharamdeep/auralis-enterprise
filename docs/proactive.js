"use strict";
const $ = id => document.getElementById(id);
const local = ["127.0.0.1", "localhost"].includes(location.hostname) && location.port === "8000";
const choices = [...document.querySelectorAll("[data-scenario]")];
const fields = ["contacts","attempts","effects","duplicates","verification","notification","commercial"];
let selected = "recovery", runVersion = 0;
$("mode").textContent = local ? "Local executable mode" : "Replay of local execution";
function reset() {
  runVersion++;
  $("run").disabled = false;
  $("timeline").replaceChildren();
  const li = document.createElement("li");
  li.className = "waiting";
  li.textContent = "Ready to receive sample product signals.";
  $("timeline").append(li);
  $("outcome").textContent = "Not started";
  fields.forEach(key => $(key).textContent = "—");
  $("audit").replaceChildren();
  const a = document.createElement("li");
  a.textContent = "Run a scenario first.";
  $("audit").append(a);
  $("status").textContent = "";
}
choices.forEach(button => button.addEventListener("click", () => {
  selected = button.dataset.scenario;
  choices.forEach(b => b.setAttribute("aria-pressed", String(b === button)));
  $("scenario-title").textContent = button.textContent;
  reset();
}));
$("reset").addEventListener("click", reset);
$("run").addEventListener("click", async () => {
  reset();
  const version = runVersion, scenario = selected;
  $("run").disabled = true;
  $("status").textContent = local ? "Running the local engine…" : "Loading recorded execution…";
  try {
    const response = await fetch(local ? "/api/proactive/" + scenario : "proactive-evidence.json", local ? {method:"POST"} : {});
    if (!response.ok) throw new Error("Cannot load execution (" + response.status + ")");
    const data = await response.json();
    const result = local ? data : data.scenarios[scenario];
    if (version !== runVersion) return;
    $("scenario-title").textContent = result.title;
    $("timeline").replaceChildren();
    $("status").textContent = local ? "Displaying local execution…" : "Replaying captured steps…";
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (const step of result.steps) {
      if (version !== runVersion) return;
      const li = document.createElement("li");
      li.className = step.state;
      const title = document.createElement("strong"), detail = document.createElement("p");
      title.textContent = step.title; detail.textContent = step.detail;
      li.append(title, detail); $("timeline").append(li);
      if (!reduced) await new Promise(resolve => setTimeout(resolve, 420));
    }
    if (version !== runVersion) return;
    $("outcome").textContent = result.outcome;
    const values = [result.customer_contacts,result.repair_attempts,result.provider_effects,result.duplicates_suppressed,result.verification,result.notification,result.commercial === "suppressed" ? "Suppressed (no confirmation/consent)" : result.commercial];
    fields.forEach((key,i) => $(key).textContent = values[i]);
    $("audit").replaceChildren();
    (result.audit.length ? result.audit : ["No repair operation triggered"]).forEach(event => {
      const li = document.createElement("li"); li.textContent = event; $("audit").append(li);
    });
    $("status").textContent = local ? "Local execution complete." : "Evidence replay complete.";
  } catch (error) {
    if (version === runVersion) $("status").textContent = "Unable to load the execution. Please retry.";
  } finally {
    if (version === runVersion) $("run").disabled = false;
  }
});
