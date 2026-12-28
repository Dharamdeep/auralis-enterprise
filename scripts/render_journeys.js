// Turns live_journeys.py evidence into a captioned replay video.
// node scripts/render_journeys.js evidence.json out.mp4 [--rehearsal]
const fs=require('fs'),path=require('path'),os=require('os'),{execFileSync}=require('child_process');
const {chromium}=require('playwright');
const [,,src,out,flag]=process.argv,ev=JSON.parse(fs.readFileSync(src)),rehearsal=flag==='--rehearsal';
if(ev.status!=='PASS'){console.error('Evidence did not pass; no video.');process.exit(1)}
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const read=s=>Math.max(2.4,s.split(/\s+/).length/3.4+0.8);
const caps=[['The issue is fixed, checked and confirmed','Auralis reads the profile from Unomi, runs the repair, checks the result, then asks permission before recording a lead.'],
['A new problem becomes a candidate automation','No approved fix exists, so Auralis guides the customer. The steps that worked are saved for human review.'],
['It spots buying intent and remembers "no"','Earlier the customer asked not to be contacted. Auralis asks again before recording the opportunity.'],
['It knows when a person is needed','Account access needs an identity check. Auralis changes nothing and passes on the history.']];
const foot=rehearsal?'REHEARSAL: Amazon Connect simulated · real Unomi':'Replay of the recorded Amazon Connect transcript, waiting time shortened · Sample customer and scripted messages · Simulated repair';
const css=`*{box-sizing:border-box;margin:0}body{width:1920px;height:1080px;background:#0d1b2e;color:#e9f0f8;font-family:Inter,"Liberation Sans",Arial,sans-serif;position:relative;overflow:hidden}
.foot{position:absolute;left:72px;bottom:30px;font-size:21px;color:#9fb3c8}.brand{position:absolute;left:72px;top:44px;font-size:24px;font-weight:700;color:#7fe0b8}
.num{position:absolute;right:72px;top:44px;font-size:24px;color:#9fb3c8}
.card{position:absolute;left:72px;top:300px;width:1500px}.card h1{font-size:84px;line-height:1.08;letter-spacing:-1.5px}.card p{font-size:36px;line-height:1.45;margin-top:32px;color:#c6d4e3;max-width:1350px}
.left{position:absolute;left:72px;top:112px;width:560px}.left h2{font-size:46px;line-height:1.15}.left p{font-size:25px;line-height:1.45;color:#c6d4e3;margin-top:18px}
.chat{position:absolute;left:680px;top:104px;width:660px;height:890px;background:#fff;border-radius:18px;overflow:hidden}
.chat header{height:70px;background:#3d5573;color:#fff;font-size:25px;font-weight:700;padding:20px 28px}.msgs{overflow:hidden;position:absolute;top:70px;left:0;right:0;bottom:0;padding:22px;display:flex;flex-direction:column;justify-content:flex-end;gap:14px}
.m{max-width:85%;color:#14243a;font-size:22px;line-height:1.36;padding:14px 18px;border-radius:14px;background:#e8edf3;align-self:flex-start}.m.c{background:#b9e6c4;align-self:flex-end}.m b{display:block;font-size:17px;color:#46586d;margin-bottom:4px}
.cdp{position:absolute;left:1388px;top:104px;width:460px;height:890px;background:#16294a;border-radius:18px;padding:28px}.cdp h3{font-size:25px}.cdp .s{font-size:19px;color:#9fb3c8;margin:4px 0 18px}
.row{display:flex;justify-content:space-between;font-size:22px;padding:11px 0;border-bottom:1px solid #2c4468}.yes{color:#7fe0b8}.noo{color:#ffb4a2}
.acts{margin-top:24px}.acts h4{font-size:20px;color:#9fb3c8;font-weight:400;margin-bottom:8px}.a{font-size:22px;line-height:1.3;padding:9px 0 9px 32px;position:relative;color:#dbe6f2}.a:before{content:"✓";position:absolute;left:0;color:#7fe0b8}.a.new{font-weight:700;color:#fff}`;
const frames=[],page=(b,num='')=>`<style>${css}</style><div class="brand">AURALIS</div><div class="num">${num}</div>${b}<div class="foot">${esc(foot)}</div>`;
const card=(h,p,t)=>frames.push([page(`<div class="card"><h1>${h}</h1><p>${p}</p></div>`),t]);
card('One customer.<br>Four conversations.<br>One memory.',(rehearsal?'Rehearsal with Amazon Connect simulated.':'Real Amazon Connect chats and Amazon Lex, connected to Apache Unomi, the customer memory.'),6);
let consent='n';
ev.contacts.forEach((c,k)=>{
 const msgs=[['bot',c.greeting]],acts=[];let fresh=0,intent='';
 const shot=(t,typing)=>{const rows=[['Customer',ev.profile.name],['Plan',ev.profile.plan],['Storage used',ev.profile.storage_pct+'%']];
  const [h,p]=caps[k];
  frames.push([page(`<div class="left"><h2>${esc(h)}</h2><p>${esc(p)}</p></div><div class="chat"><header>Customer chat · Amazon Connect</header><div class="msgs">${msgs.map(([w,t],i)=>`<div class="m ${w}"><b>${w==='c'?'Customer':'Auralis'}${c.transcript&&/T/.test(c.transcript[i].time)?' · '+c.transcript[i].time.slice(11,19)+' UTC':''}</b>${esc(t)}</div>`).join('')}${typing?'<div class="m">…</div>':''}</div></div>
  <div class="cdp"><h3>Customer memory</h3><div class="s">Apache Unomi</div>${rows.map(r=>`<div class="row"><span>${r[0]}</span><span>${esc(r[1])}</span></div>`).join('')}<div class="row"><span>May contact about sales</span><b class="${consent==='y'?'yes':'noo'}">${consent==='y'?'Yes':'No'}</b></div>
  <div class="row"><span>Lex understood</span><b>${esc(intent||'–')}</b></div>
  <div class="acts"><h4>What Auralis did</h4>${acts.slice(-8).map((x,i,a)=>`<div class="a ${i>=a.length-fresh?'new':''}">${esc(x)}</div>`).join('')}</div></div>`,`${k+1} of 4 · ${esc(c.title)}`),t])};
 shot(read(c.greeting)+(k?1:0));
 c.turns.forEach(t=>{fresh=0;msgs.push(['c',t.customer]);intent=t.lex_intent;shot(read(t.customer));shot(0.9,true);msgs.push(['bot',t.auralis]);acts.push(...t.actions);fresh=t.actions.length;consent=t.unomi_consent;shot(read(t.auralis)+0.8)});
});
const g=Object.values(ev.genesis.tests),ok=g.filter(Boolean).length;
card(`Genesis: ${ok} of ${g.length} safety tests passed`,'Run separately on the sync repair automation. It is ready for human review, and has not been published.',6);
card('What this shows',(rehearsal?'':'Amazon Connect, Amazon Lex and Apache Unomi are real and working together. ')+'Auralis ran on a laptop for this demo. The lead, the new automation and the specialist request are saved records; nothing was sold or sent.',9);
(async()=>{const d=fs.mkdtempSync(path.join(os.tmpdir(),'jr-')),b=await chromium.launch();
 const N=4,lists=[...Array(N)].map((_,i)=>frames.map((f,j)=>[f,j]).filter(x=>x[1]%N===i));let bad=0;
 await Promise.all(lists.map(async l=>{const p=await b.newPage({viewport:{width:1920,height:1080}});for(const [f,j] of l){await p.setContent(f[0]);
  bad+=await p.evaluate(()=>{const a=document.querySelector('.cdp'),l=document.querySelector('.left');return (a&&a.scrollHeight>a.clientHeight+1)||(l&&l.getBoundingClientRect().bottom>1000)?1:0});
  await p.screenshot({path:path.join(d,String(j).padStart(3,'0')+'.png')})}}));await b.close();
 let t='';frames.forEach((f,j)=>t+=`file '${d}/${String(j).padStart(3,'0')}.png'\nduration ${f[1].toFixed(2)}\n`);t+=`file '${d}/${String(frames.length-1).padStart(3,'0')}.png'\n`;fs.writeFileSync(d+'/l.txt',t);
 execFileSync('ffmpeg',['-y','-v','error','-f','concat','-safe','0','-i',d+'/l.txt','-vf','fps=25,format=yuv420p','-c:v','libx264','-preset','veryfast','-crf','20','-movflags','+faststart',out]);
 fs.rmSync(d,{recursive:true});console.log(frames.length+' scenes, '+Math.round(frames.reduce((a,f)=>a+f[1],0))+'s, layout problems: '+bad)})();
