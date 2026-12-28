"""Drives and records Amazon Connect's Test chat page. The person logs in; no password is read."""
import os, re, time
from playwright.sync_api import sync_playwright
BUBBLE="""()=>{const b=[...document.querySelectorAll('*')].filter(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);
 return r.width>=36&&r.width<=96&&Math.abs(r.width-r.height)<6&&r.left>innerWidth*.35&&s.cursor==='pointer'&&(parseFloat(s.borderRadius)>=r.width/2.3||s.borderRadius.includes('%'))&&s.visibility!=='hidden'});
 b.sort((x,y)=>y.getBoundingClientRect().bottom-x.getBoundingClientRect().bottom);return b[0]||null}"""
CONTACT=re.compile(r'ContactId\\*"\s*:\s*\\*"([\w-]{2,36})')
class Browser:
    def __init__(self,url,folder,flow,flows):
        self.flow,self.flows,self.routed=flow,[f for f in flows if f!=flow],0
        self.pw=sync_playwright().start(); test=os.getenv("AURALIS_TEST_BROWSER")
        self.b=self.pw.chromium.launch(headless=bool(test),**({"executable_path":test} if test else {"channel":"chrome"}))
        size={"width":1440,"height":900}; self.t0=time.time()
        self.c=self.b.new_context(viewport=size,record_video_dir=str(folder),record_video_size=size); self.url=url
        # The page's own traffic names the chat it opened; only contact IDs are kept.
        self.responses=[]; self.ids=[]
        self.c.on("response",lambda r:self.responses.append(r) if r.request.resource_type in ("xhr","fetch") else None)
        self.c.on("page",lambda p:p.on("websocket",lambda w:w.on("framereceived",lambda d:self._note(d))))
        self.c.route(lambda u:'connect' in u or '127.0.0.1' in u,self._route)
        self.p=self.c.new_page()
        try: self.p.goto(url,timeout=45000)
        except Exception: pass  # a login redirect can interrupt loading
    def _note(self,data):
        for i in CONTACT.findall(data if isinstance(data,str) else data.decode(errors="ignore")):
            if i not in self.ids: self.ids.append(i)
    def contacts(self):
        self.p.wait_for_timeout(200); batch,self.responses=self.responses,[]
        for r in batch:
            try: self._note(r.text())
            except Exception: continue
        return self.ids[::-1]
    def _first(self,make):
        for f in self.p.frames:
            try:
                l=make(f)
                for i in range(min(l.count(),4)):
                    if l.nth(i).is_visible(): return l.nth(i)
            except Exception: continue
    def _wait(self,fn,seconds):
        end=time.time()+seconds
        while time.time()<end:
            v=fn()
            if v: return v
            self.p.wait_for_timeout(300)
    def box(self): return self._first(lambda f:f.locator("textarea,[contenteditable=true],input[placeholder*='message' i]"))
    def wait_login(self):
        """Carry on by itself once the Test chat page is showing after login."""
        home=self.url.split("/test-chat")[0]; end=time.time()+420; tried=0
        while time.time()<end:
            for p in self.c.pages:
                if p.url.startswith(home) and "login" not in p.url and "auth" not in p.url:
                    self.p=p
                    if self._first(lambda f:f.get_by_text("Test Settings")):
                        p.bring_to_front(); p.wait_for_timeout(1500); self.start=time.time()-self.t0; self.contacts(); return
                    if "/test-chat" not in p.url and time.time()-tried>12:
                        tried=time.time(); p.wait_for_timeout(2500)
                        try: p.goto(self.url,timeout=30000)
                        except Exception: pass
            self.c.pages[-1].wait_for_timeout(700)
        raise RuntimeError("Login was not completed in 7 minutes")
    def _route(self,route):
        """Test chat starts whichever flow was last chosen; send this demo's flow instead."""
        r=route.request
        try:
            body=r.post_data if r.method in ("POST","PUT") else None; new=body
            for f in self.flows: new=new.replace(f,self.flow) if new else new
            if body and "chat" in (r.url+body).lower() and (new!=body or self.flow in body): self.routed+=1; route.continue_(post_data=new); return
        except Exception: pass
        route.continue_()
    def is_open(self): return self._first(lambda f:f.get_by_text("End chat",exact=True))
    def _openers(self):
        yield self._first(lambda f:f.get_by_text(re.compile("Click here to start",re.I)))
        yield self._first(lambda f:f.locator("#amazon-connect-open-widget-button,[id*='open-widget' i],button[aria-label*='chat' i]"))
        for f in self.p.frames[::-1]:
            try: yield f.evaluate_handle(BUBBLE).as_element()
            except Exception: continue
    def open_chat(self):
        for _ in range(3):
            if self.is_open(): return
            for b in self._openers():
                if not b: continue
                try: b.scroll_into_view_if_needed(timeout=2000); b.click(timeout=3000)
                except Exception: continue
                if self._wait(self.is_open,9): return
        print("   >> PLEASE CLICK the round chat button in the Amazon Connect window."); self._wait(self.is_open,90)
    def sees(self,text):
        key=" ".join(text.split())[:45]
        return self._wait(lambda:self._first(lambda f:f.get_by_text(key,exact=False)),35)
    def say(self,text):
        b=self._wait(self.box,20)
        if b: b.click(); self.p.keyboard.type(text,delay=16)
        else:
            print("   >> PLEASE CLICK in the message box."); self.p.wait_for_timeout(7000); self.p.keyboard.type(text,delay=16)
        self.p.wait_for_timeout(500); self.p.keyboard.press("Enter")
    def pause(self,s): self.p.wait_for_timeout(int(s*1000))
    def close_chat(self):
        c=self._wait(lambda:self._first(lambda f:f.get_by_role("button",name="Close",exact=True)),15)
        if c:
            try: c.click(timeout=4000)
            except Exception: pass
        self.pause(1.5)
    def finish(self):
        v=self.p.video; self.c.close(); path=v.path() if v else None; self.b.close(); self.pw.stop(); return path
