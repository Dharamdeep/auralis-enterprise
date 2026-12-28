"""Drives and records Amazon Connect's Test chat page. The person logs in; no password is read."""
import os, re, time
from playwright.sync_api import sync_playwright
BUBBLE="""()=>{const b=[...document.querySelectorAll('button,[role=button]')].filter(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);
 return r.width>=36&&r.width<=90&&Math.abs(r.width-r.height)<6&&(parseFloat(s.borderRadius)>=r.width/2.3||s.borderRadius.includes('%'))&&s.visibility!=='hidden'});
 b.sort((x,y)=>y.getBoundingClientRect().bottom-x.getBoundingClientRect().bottom);return b[0]||null}"""
CONTACT=re.compile(r'ContactId\\*"\s*:\s*\\*"([\w-]{2,36})')
class Browser:
    def __init__(self,url,folder):
        self.pw=sync_playwright().start(); test=os.getenv("AURALIS_TEST_BROWSER")
        self.b=self.pw.chromium.launch(headless=bool(test),**({"executable_path":test} if test else {"channel":"chrome"}))
        size={"width":1440,"height":900}; self.t0=time.time()
        self.c=self.b.new_context(viewport=size,record_video_dir=str(folder),record_video_size=size); self.url=url
        # The page's own traffic names the chat it opened; only contact IDs are kept.
        self.responses=[]; self.ids=[]
        self.c.on("response",lambda r:self.responses.append(r) if r.request.resource_type in ("xhr","fetch") else None)
        self.c.on("page",lambda p:p.on("websocket",lambda w:w.on("framereceived",lambda d:self._note(d))))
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
    def ready(self):
        """After login: use the tab that shows the Test chat page."""
        pages=[p for p in self.c.pages if "test-chat" in p.url]
        if pages: self.p=pages[-1]
        else: self.p.goto(self.url,timeout=45000)
        self.p.bring_to_front(); self.p.wait_for_timeout(1500); self.start=time.time()-self.t0; self.contacts()
    def _bubble(self):
        l=self._first(lambda f:f.locator("#amazon-connect-open-widget-button,[id*='open-widget' i],button[aria-label*='open chat' i],button[aria-label*='start chat' i]"))
        if l: return l
        for f in self.p.frames[::-1]:
            try:
                h=f.evaluate_handle(BUBBLE).as_element()
                if h: return h
            except Exception: continue
    def open_chat(self):
        if self.box(): return
        for _ in range(2):
            b=self._wait(self._bubble,8)
            if b:
                try: b.click(timeout=4000)
                except Exception: pass
            if self._wait(self.box,12): return
        print("   >> PLEASE CLICK the round chat button in the Amazon Connect window."); self._wait(self.box,120)
    def sees(self,text):
        key=" ".join(text.split())[:45]
        return self._wait(lambda:self._first(lambda f:f.get_by_text(key,exact=False)),35)
    def say(self,text):
        b=self._wait(self.box,20)
        if b: b.click(); self.p.keyboard.type(text,delay=28)
        else:
            print("   >> PLEASE CLICK in the message box."); self.p.wait_for_timeout(7000); self.p.keyboard.type(text,delay=28)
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
