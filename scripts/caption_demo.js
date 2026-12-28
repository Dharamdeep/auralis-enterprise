// Cuts the Amazon Connect screen recording and adds explanatory captions beside the chat.
// Usage: node scripts/caption_demo.js recording.webm out.mp4 out.vtt   (times are seconds in the recording)
const {chromium}=require('playwright'),{execFileSync}=require('child_process'),fs=require('fs'),os=require('os'),path=require('path');
const [src,out,vtt]=process.argv.slice(2),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cap-'));
const INTRO=6,END=9;
// Login and idle waiting are removed; everything kept plays at its original speed.
const SEG=[[24.5,30.4,'full'],[30.4,86,'zoom'],[104.2,159.5,'zoom'],[175.8,217.5,'zoom'],[235.2,273,'zoom']];
const CH=['1 of 4 · Recovery and repair','2 of 4 · Automation Genesis','3 of 4 · Sales opportunity','4 of 4 · Specialist review'];
const C=[
[24.5,30.4,0,'Amazon Connect','This is the real Amazon Connect test chat page. A sample customer, Aisha, is about to start a chat.'],
[30.4,38.4,0,'Amazon Connect','The chat opens. Behind it, Auralis checks Apache Unomi, the customer memory. Aisha is new, so there is no history yet.'],
[38.4,43.2,0,'Customer','Aisha describes her problem in everyday words. No ticket number is needed.'],
[43.2,49.4,0,'Amazon Lex','Amazon Lex reads the message and finds the intent: a sync problem.'],
[49.4,57.2,0,'Auralis','Auralis reads her plan, restarts the stalled job and checks that it completed. The repair is simulated here.'],
[57.2,63.6,0,'Assurance','A fix only counts once the customer confirms it. Aisha says it worked.'],
[63.6,70.4,0,'Growth','Now that the problem is solved, Auralis mentions her full storage, and asks before anyone contacts her.'],
[70.4,76.4,0,'Consent','She says yes. Her permission is saved in Unomi.'],
[76.4,86,0,'Apache Unomi','A sales lead is recorded for a person to follow up. Nothing is bought or sent.'],
[104.2,112.4,1,'Amazon Connect','Aisha comes back in a new chat. Auralis looks her up in Unomi again.'],
[112.4,116.8,1,'Apache Unomi','It remembers! The greeting mentions the sync issue from last time.'],
[116.8,122.6,1,'Amazon Lex','A different problem this time. Lex finds the intent: an invoice issue.'],
[122.6,130.2,1,'Auralis','There is no approved automatic fix for this yet, so Auralis says so and guides her step by step.'],
[130.2,136.4,1,'Assurance','Aisha confirms that the steps worked.'],
[136.4,143.4,1,'Automation Genesis','The working steps become a candidate for a new automation. A person must review it before it is ever used.'],
[143.4,149.2,1,'Consent','She changes her mind about sales contact.'],
[149.2,159.5,1,'Apache Unomi','Her permission is withdrawn and the open sales lead is closed. Unomi keeps that choice for next time.'],
[175.8,184.2,2,'Amazon Connect','A third chat. This time it is a buying question.'],
[184.2,188.6,2,'Apache Unomi','The greeting now remembers the invoice problem too.'],
[188.6,194.4,2,'Amazon Lex','Lex finds the intent: a storage upgrade.'],
[194.4,201.8,2,'Auralis','Auralis uses her real-time profile. It sees her storage is full, and that she said no to contact, so it asks again.'],
[201.8,207.8,2,'Consent','Aisha gives fresh permission.'],
[207.8,217.5,2,'Growth','A new lead is recorded with her consent. The right offer, at the right moment, with permission.'],
[235.2,246.6,3,'Amazon Connect','The fourth chat. Some requests should not be automated, and Auralis needs to know the difference.'],
[246.6,251,3,'Apache Unomi','It remembers her interest in more storage.'],
[251,256.8,3,'Amazon Lex','Lex finds the intent: a locked account.'],
[256.8,273,3,'Guardrails','Account access needs an identity check, so Auralis changes nothing. It records the request for a specialist, along with her history.'],
];
const offs=[];let t=INTRO;for(const [a,b] of SEG){offs.push(t);t+=b-a}const total=t+END;
const at=x=>{const i=SEG.findIndex(([a,b],k)=>x>=a&&(x<b));return offs[i]+x-SEG[i][0]};
const css=`*{box-sizing:border-box;margin:0}body{font-family:Inter,sans-serif;color:#fff}`;
const card=(ch,who,text)=>`<div id=c style="width:920px;background:#102f36;border-radius:20px;padding:30px 36px 34px"><div style="font-size:22px;color:#a9cfc6;font-weight:600">${CH[ch]}</div><div style="display:inline-block;margin:18px 0 14px;background:#bdebd1;color:#123a3e;border-radius:8px;padding:6px 14px;font-size:24px;font-weight:700">${who}</div><div style="font-size:37px;line-height:1.34;font-weight:600;letter-spacing:-.01em">${text}</div></div>`;
const full=(h,b)=>`<div style="width:1920px;height:1080px;background:#102f36;padding:0 170px;display:flex;flex-direction:column;justify-content:center"><div style="font-size:84px;line-height:1.12;font-weight:700;letter-spacing:-.035em;max-width:1450px">${h}</div><div style="font-size:35px;line-height:1.5;color:#c5dfd8;margin-top:38px;max-width:1400px">${b}</div></div>`;
const I='Auralis inside Amazon Connect',IB='A real screen recording with live Amazon Connect, Amazon Lex and Apache Unomi. Four chats with one sample customer.';
const E='One conversation. One memory. A closed loop.',EB='Live: Amazon Connect chat, Amazon Lex, Apache Unomi and the Auralis decision code.<br>Simulated: the customer, her scripted messages and the repair.<br>Leads, the new automation and the specialist request are records for people to review.';
(async()=>{const b=await chromium.launch(),p=await b.newPage({viewport:{width:1920,height:1080}});
const shot=async(h,f,sel)=>{await p.setContent(`<style>${css}</style>${h}`);await p.evaluate(()=>document.fonts.ready);sel?await p.locator(sel).screenshot({path:f,omitBackground:true}):await p.screenshot({path:f})};
await shot(full(I,IB),tmp+'/i.png');await shot(full(E,EB),tmp+'/e.png');
for(let i=0;i<C.length;i++)await shot(card(...C[i].slice(2)),`${tmp}/${i}.png`,'#c');await b.close();
const args=['-v','error','-y','-i',src,'-loop','1','-framerate','25','-t',String(INTRO),'-i',tmp+'/i.png','-loop','1','-framerate','25','-t',String(END),'-i',tmp+'/e.png'];
C.forEach((_,i)=>args.push('-i',`${tmp}/${i}.png`));
const f=[`[0:v]split=${SEG.length}${SEG.map((_,i)=>`[s${i}]`).join('')}`];
SEG.forEach(([a,b,m],i)=>f.push(`[s${i}]trim=${a}:${b},setpts=PTS-STARTPTS,${m==='full'?'crop=1440:810:0:0':'crop=1248:702:0:140'},scale=1920:1080:flags=lanczos,setsar=1,fps=25,format=yuv420p[v${i}]`));
f.push('[1:v]format=yuv420p,setsar=1[vi]','[2:v]format=yuv420p,setsar=1[ve]',`[vi]${SEG.map((_,i)=>`[v${i}]`).join('')}[ve]concat=n=${SEG.length+2}:v=1[b0]`);
C.forEach((c,i)=>{const s=at(c[0]);f.push(`[b${i}][${i+3}:v]overlay=110:H-h-70:enable='between(t,${s.toFixed(2)},${(s+c[1]-c[0]-.04).toFixed(2)})'[b${i+1}]`)});
args.push('-filter_complex',f.join(';'),'-map',`[b${C.length}]`,'-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart','-t',total.toFixed(2),out);
execFileSync('ffmpeg',args,{stdio:'inherit'});
const ts=x=>new Date(Math.round(x*1000)).toISOString().slice(11,23);
const strip=h=>h.replace(/<br>/g,' ');
fs.writeFileSync(vtt,'WEBVTT\n\n'+[[0,INTRO,I+'. '+IB],...C.map(c=>[at(c[0]),at(c[0])+c[1]-c[0],c[3]+': '+c[4]]),[t,total,E+' '+strip(EB)]].map(([a,b,x])=>`${ts(a)} --> ${ts(b)}\n${x}\n`).join('\n'));
console.log('chapters',[30.4,104.2,175.8,235.2].map(x=>at(x).toFixed(1)).join(' '),'total',total.toFixed(1));
fs.rmSync(tmp,{recursive:true})})();
