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
        self.c.route(lambda u:('connect' in u or '127.0.0.1' in u) and 'participant' not in u,self._route)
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
        """Start when the person presses ENTER, or as soon as the Test chat page is showing."""
        import threading
        pressed=threading.Event()
        def key():
            try:
                with open("/dev/tty") as t: t.readline()
                pressed.set()
            except OSError: pass
        threading.Thread(target=key,daemon=True).start(); end=time.time()+420; shown=0
        while time.time()<end:
            for p in self.c.pages:
                self.p=p
                shown=shown+1 if self._first(lambda f:f.get_by_text("Test Settings")) else 0
                if pressed.is_set() or shown>=4: break
            if pressed.is_set() or shown>=4: break
            self.c.pages[-1].wait_for_timeout(600)
        else: raise RuntimeError("Login was not completed in 7 minutes")
        if not self._first(lambda f:f.get_by_text("Test Settings")):
            try: self.p.goto(self.url,timeout=30000)
            except Exception: pass
            self._wait(lambda:self._first(lambda f:f.get_by_text("Test Settings")),20)
        self.p.bring_to_front(); self.start=time.time()-self.t0; self.contacts()
        self.notes=["pages=%s"%[p.url.split("?")[0] for p in self.c.pages],"frames=%s"%[f.url.split("?")[0] for f in self.p.frames][:12]]
    def _route(self,route):
        """Test chat starts whichever flow was last chosen; send this demo's flow instead."""
        r=route.request
        try:
            body=r.post_data if r.method in ("POST","PUT") else None; new=body
            for f in self.flows: new=new.replace(f,self.flow) if new else new
            if body and "chat" in (r.url+body).lower() and (new!=body or self.flow in body): self.routed+=1; route.continue_(post_data=new); return
        except Exception: pass
        route.continue_()
    def is_open(self): return self._first(lambda f:f.get_by_text(re.compile("^\\s*End chat\\s*$",re.I))) or self._first(lambda f:f.get_by_text("Type a message"))
    def _openers(self):
        yield self._first(lambda f:f.get_by_text(re.compile("Click here to start",re.I)))
        yield self._first(lambda f:f.locator("#amazon-connect-open-widget-button,[id*='open-widget' i],button[aria-label*='chat' i]"))
        for f in self.p.frames[::-1]:
            try: yield f.evaluate_handle(BUBBLE).as_element()
            except Exception: continue
    def _by_position(self):
        """The round button sits just under the 'Hello there!' box, near its right edge."""
        t=self._first(lambda f:f.get_by_text(re.compile("Click here to start",re.I)))
        if not t: return
        for dy in (62,78,95):
            try:
                t.scroll_into_view_if_needed(timeout=2000); self.p.mouse.move(700,500); self.p.mouse.wheel(0,900); self.p.wait_for_timeout(500)
                b=t.bounding_box(); self.p.mouse.click(b["x"]+b["width"]-12,b["y"]+b["height"]+dy)
            except Exception as e: self.notes.append("position: "+str(e)[:80]); return
            if self._wait(self.is_open,6): return True
    def open_chat(self):
        for _ in range(2):
            if self.is_open(): return
            for n,b in enumerate(self._openers()):
                if not b: self.notes.append("opener %d not found"%n); continue
                try: b.scroll_into_view_if_needed(timeout=2000); b.click(timeout=3000,force=True)
                except Exception as e: self.notes.append("opener %d: %s"%(n,str(e)[:80])); continue
                if self._wait(self.is_open,7): self.notes.append("opened by %d"%n); return
            if self._by_position(): self.notes.append("opened by position"); return
        print("   >> PLEASE CLICK the round chat button in the Amazon Connect window."); self._wait(self.is_open,90)
    def sees(self,text):
        key=" ".join(text.split())[:45]
        return self._wait(lambda:self._first(lambda f:f.get_by_text(key,exact=False)),35)
    def say(self,text):
        b=self._wait(self.box,20)
        if b: b.click(); self.p.keyboard.type(text,delay=16)
        else:
            print("   >> PLEASE CLICK in the message box."); self.p.wait_for_timeout(7000); self.p.keyboard.type(text,delay=16)
        self.p.wait_for_timeout(500); self.p.keyboard.press("Enter"); self.p.wait_for_timeout(1200)
    def pause(self,s): self.p.wait_for_timeout(int(s*1000))
    def close_chat(self):
        c=self._wait(lambda:self._first(lambda f:f.get_by_role("button",name="Close",exact=True)),15)
        if c:
            try: c.click(timeout=4000)
            except Exception: pass
        self.pause(1.5)
    def finish(self):
        v=self.p.video; self.c.close(); path=v.path() if v else None; self.b.close(); self.pw.stop(); return path
