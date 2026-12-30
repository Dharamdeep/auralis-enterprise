"use strict";
const $ = id => document.getElementById(id);
const local = ["127.0.0.1", "localhost"].includes(location.hostname) && location.port === "8000";
const choices = [...document.querySelectorAll("[data-scenario]")];
let selected = "recovery", runVersion = 0;
$("mode").textContent = local ? "Local execution" : "Recorded local demo";
function reset() {
  runVersion++;
  selected = "recovery";
  choices.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.scenario === selected)));
  $("story").hidden = true;
  $("run").disabled = false;
  $("status").textContent = "Choose Run to see what happens.";
}
function present(r) {
  $("history").replaceChildren();
  r.history.forEach(event => {
    const li=document.createElement("li"), time=document.createElement("span"), result=document.createElement("strong");
    time.textContent=event.time; result.textContent=event.result === "failed" ? "Sync failed" : "Sync worked";
    result.className=event.result; li.append(time,result); $("history").append(li);
  });
  $("history-source").textContent = "History read from: " + r.history_source + " · sample activity";
  const needsRepair = r.repair_attempts > 0, verified = r.outcome === "Verified repair";
  $("decision").textContent = needsRepair ? "This isn't a one-off problem." : "No ongoing problem detected.";
  $("action-detail").textContent = needsRepair
    ? "Auralis saw three failures in a row in Alex's history. It tried a known, approved fix automatically."
    : "There were occasional failures but the app worked in between. Auralis keeps monitoring and does not change anything.";
  $("repeat-note").hidden = !r.duplicates_suppressed;
  $("repeat-note").textContent = "Another alert arrived, but Auralis did not run the same fix again.";
  $("outcome").textContent = verified ? "The sample repair is verified." : needsRepair ? "A specialist needs to check." : "No action needed.";
  $("result-detail").textContent = verified ? "Auralis checked the sample backend to confirm the repair took effect."
    : needsRepair ? "Auralis couldn't confirm the fix, so it asked for human help rather than telling Alex it had worked."
    : "No repair and no message are needed.";
  $("notification").hidden = !verified;
  $("message-text").textContent = "Hi Alex, we noticed a problem syncing your files and applied a fix. Please check that your files are syncing again.";
  $("impact-title").textContent = needsRepair ? "Alex didn't need to raise a ticket to trigger help." : "Unnecessary work avoided.";
  $("impact-detail").textContent = verified ? "Auralis acted on app activity, not a complaint. No sales offer is made before the customer confirms the fix."
    : needsRepair ? "Auralis noticed the problem before a support request and routed it for review." : "Only repeated failures trigger a repair.";
  if(local && r.history_source.startsWith("Apache Unomi")) {
    $("mode").textContent = "Local Apache Unomi execution";
    $("scope").textContent = "This run used sample product events written to and read from the local Apache Unomi instance. Repair uses a sample backend; the customer message is not sent.";
  } else {
    $("mode").textContent = local ? "Local execution" : "Recorded local demo";
  }
  $("story").hidden = false;
}
async function run(scenario) {
  const version=++runVersion;
  selected=scenario;
  choices.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.scenario===selected)));
  $("story").hidden=true;
  $("run").disabled=true;
  $("status").textContent="Reading Alex's activity history…";
  try {
    const response=await fetch(local ? "/api/proactive/"+scenario : "proactive-evidence.json", local ? {method:"POST"} : {});
    if(!response.ok) throw Error("History not available");
    const data=await response.json(), result=local ? data : data.scenarios[scenario];
    if(version!==runVersion) return;
    present(result);
    $("status").textContent="Customer story complete.";
  } catch(error) {
    if(version===runVersion) $("status").textContent="Could not retrieve the demo history. No outcome is shown. Please try again.";
  } finally {
    if(version===runVersion) $("run").disabled=false;
  }
}
$("run").addEventListener("click",()=>run("recovery"));
$("reset").addEventListener("click",reset);
choices.forEach(b=>b.addEventListener("click",()=>run(b.dataset.scenario)));
