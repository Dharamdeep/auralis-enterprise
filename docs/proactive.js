"use strict";
const $ = id => document.getElementById(id);
const local = ["localhost","127.0.0.1"].includes(location.hostname) && location.port === "8000";
const choices = [...document.querySelectorAll('input[name="scenario"]')];
const delay = ms => new Promise(resolve => setTimeout(resolve,ms));
$("mode").textContent = local ? "Local execution" : "Recorded Collector execution replay";
let generation=0;
function clearStory(){
  generation++;
  $("story").hidden=true;
  $("success-branch").classList.remove("active");
  $("failure-branch").classList.remove("active");
  $("run").disabled=false;
  $("app-status").textContent="Ready to sync";
  $("status").textContent="Start the sample product sync.";
}
choices.forEach(choice=>choice.addEventListener("change",clearStory));
function present(r){
  $("history").replaceChildren();
  r.history.filter(e=>e.phase==="before").forEach(event=>{
    const li=document.createElement("li"),time=document.createElement("span"),result=document.createElement("strong");
    time.textContent="Sync attempt "+event.attempt;result.textContent="Sync failed · alert sent";result.className="failed";li.append(time,result);$("history").append(li);
  });
  $("history-source").textContent="History retrieved from: "+r.history_source;
  $("telemetry-source").textContent="Telemetry: "+r.telemetry.route+" · "+r.telemetry.received+" events received (including verification).";
  $("repair-detail").textContent="After three failure alerts, Auralis automatically clears the stuck sync lock using an approved repair. Alex has not contacted support.";
  const post=r.history.find(e=>e.phase==="after");
  const success=r.state==="resolved" && r.product_check==="ok" && r.file_synced;
  $("check-time").textContent=post ? "Attempt "+post.attempt+" · Automatic retry" : "New sync check unavailable";
  $("check-result").textContent=success?"Sync worked":"Sync still failed";
  $("check-result").className=success?"ok":"failed";
  $("check-detail").textContent=success?"The sample app actually copied the file and confirmed the contents matched.":"The lock was cleared, but the storage destination is still unavailable. This is a new failed sync.";
  $("outcome").textContent=success?"Resolved — prepare a message.":"Not resolved — specialist review.";
  $("outcome").classList.toggle("unresolved",!success);
  $("result-detail").textContent=success?"Alex did not have to raise a ticket for the repair to start.":"Auralis queues the case for a specialist with the repair and verification details.";
  $("notification").hidden=!success;
  $("handoff").hidden=success;
  $("success-branch").classList.toggle("active",success);
  $("failure-branch").classList.toggle("active",!success);
  $("app-status").textContent=success?"File synced":"Sync still failing";
  if(local && r.history_source.startsWith("Apache Unomi")){
    $("mode").textContent="Local Apache Unomi execution";
    $("scope").textContent="This run used sample product events written to and read from the local Apache Unomi instance. File sync and repair occur in the toy application; the message is a draft and the specialist queue is local.";
  }
  $("story").hidden=false;
}
async function getJSON(url,options){
  const response=await fetch(url,options);
  if(!response.ok)throw Error("Execution unavailable");
  return response.json();
}
$("run").addEventListener("click",async()=>{
  const version=++generation,scenario=choices.find(c=>c.checked).value;
  $("story").hidden=true;$("run").disabled=true;
  $("status").textContent=local?"Waiting for product alerts…":"Replaying captured product alerts…";
  $("app-status").textContent="Syncing…";
  $("success-branch").classList.remove("active");$("failure-branch").classList.remove("active");
  try{
    let r;
    if(local){
      const start=await getJSON("/api/product-demo/"+scenario+"/start",{method:"POST"});
      for(let i=0;i<120;i++){
        if(version!==generation)return;
        r=await getJSON("/api/product-demo/"+start.session+"/status");
        $("status").textContent=r.steps.length?r.steps[r.steps.length-1].title:"Waiting for product alerts…";
        if(["resolved","specialist","error"].includes(r.state))break;
        await delay(250);
      }
    }else{
      r=(await getJSON("telemetry-evidence.json")).scenarios[scenario];
      for(const step of r.steps){
        if(version!==generation)return;
        $("status").textContent=step.detail;
        if(!matchMedia("(prefers-reduced-motion: reduce)").matches)await delay(400);
      }
    }
    if(version!==generation)return;
    if(!r || !["resolved","specialist"].includes(r.state) || !r.product_check)throw Error("Unverified");
    present(r);
    $("status").textContent=local?"Auralis responded automatically.":"Captured journey complete.";
  }catch(error){
    if(version===generation){$("status").textContent="Could not verify this journey. No outcome is shown.";$("app-status").textContent="Outcome unavailable";}
  }finally{
    if(version===generation)$("run").disabled=false;
  }
});

// Multi-product proof is captured, not a new live request.
const proofCards = {
  "sample-cloud-app": ["proof-sync","File sync restored · verified"],
  "sample-document-app": ["proof-document","Report generated · verified"],
  "sample-notification-app": ["proof-notification","Draft generated · verified"]
};
getJSON("telemetry-evidence.json").then(evidence=>{
  for(const [service,[id,label]] of Object.entries(proofCards)){
    const r=evidence.products[service];
    if(!r || r.state!=="resolved" || r.telemetry.route!=="OpenTelemetry Collector" || !r.file_synced || r.product_check!=="ok" || r.repair_attempts!==1)throw Error("Evidence unavailable");
    $(id).textContent=label;
    $(id).closest(".telemetry-result").dataset.verified="true";
  }
}).catch(()=>{
  for(const [id] of Object.values(proofCards)){
    $(id).textContent="Recorded evidence unavailable";
    $(id).closest(".telemetry-result").dataset.verified="false";
  }
});
