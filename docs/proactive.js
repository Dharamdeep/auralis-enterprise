"use strict";
const $ = id => document.getElementById(id);
const local = ["localhost","127.0.0.1"].includes(location.hostname) && location.port === "8000";
const choices = [...document.querySelectorAll('input[name="scenario"]')];
$("mode").textContent = local ? "Local execution" : "Recorded local demo";
let generation=0;
function clearStory(){
  generation++;
  $("story").hidden=true;
  $("success-branch").classList.remove("active");
  $("failure-branch").classList.remove("active");
  $("run").disabled=false;
  $("status").textContent="Choose an outcome and run the journey.";
}
choices.forEach(choice=>choice.addEventListener("change",clearStory));
function present(r){
  $("history").replaceChildren();
  r.history.filter(e=>e.phase==="before").forEach(event=>{
    const li=document.createElement("li"),time=document.createElement("span"),result=document.createElement("strong");
    time.textContent=event.time;result.textContent="Sync failed";result.className="failed";li.append(time,result);$("history").append(li);
  });
  $("history-source").textContent="Customer activity read from: "+r.history_source+" · sample activity";
  $("repair-detail").textContent="The sample backend confirms the approved repair was executed. Now Auralis checks a new sync event.";
  const post=r.history.find(e=>e.phase==="after");
  const success=r.product_check==="ok" && r.outcome==="Verified repair";
  $("check-time").textContent=post ? post.time+" · New sync check" : "New sync check unavailable";
  $("check-result").textContent=success?"Sync worked":"Sync still failed";
  $("check-result").className=success?"ok":"failed";
  $("check-detail").textContent=success?"The latest sample activity shows that file syncing is working again.":"The fix ran, but Alex's files still won't sync. This is a new failure, not a repeated alert.";
  $("outcome").textContent=success?"Resolved — prepare a message.":"Not resolved — specialist review.";
  $("outcome").classList.toggle("unresolved",!success);
  $("result-detail").textContent=success?"Alex did not have to raise a ticket for the repair to start.":"Auralis has no alternative approved fix in this demo, so it queues the case for a specialist.";
  $("notification").hidden=!success;
  $("handoff").hidden=success;
  $("success-branch").classList.toggle("active",success);
  $("failure-branch").classList.toggle("active",!success);
  if(local && r.history_source.startsWith("Apache Unomi")){
    $("mode").textContent="Local Apache Unomi execution";
    $("scope").textContent="This run used synthetic product events written to and read from the local Apache Unomi instance. The repair uses a sample backend, the message is a draft and the specialist queue is local.";
  }
  $("story").hidden=false;
}
$("run").addEventListener("click",async()=>{
  const version=++generation,scenario=choices.find(c=>c.checked).value;
  $("story").hidden=true;$("run").disabled=true;
  $("status").textContent="Reading Alex's activity and checking the repair…";
  $("success-branch").classList.remove("active");$("failure-branch").classList.remove("active");
  try{
    const response=await fetch(local?"/api/proactive/"+scenario:"proactive-evidence.json",local?{method:"POST"}:{});
    if(!response.ok)throw Error("Execution unavailable");
    const data=await response.json();
    if(version!==generation)return;
    present(local?data:data.scenarios[scenario]);
    $("status").textContent="Journey complete.";
  }catch(error){
    if(version===generation)$("status").textContent="Could not retrieve this journey. No outcome is shown.";
  }finally{
    if(version===generation)$("run").disabled=false;
  }
});
