"""Keeps a Connect chat customer connected, as a chat window does. Standard library only."""
import base64, json, os, socket, ssl, struct, threading
from urllib.parse import urlsplit

class ChatSocket:
    def __init__(self,url):
        u=urlsplit(url); tls=u.scheme=="wss"; raw=socket.create_connection((u.hostname,u.port or (443 if tls else 80)),timeout=15)
        if tls:
            # python.org builds on macOS ship without certificates; the system file is still verified against.
            ca="/etc/ssl/cert.pem"; raw=ssl.create_default_context(cafile=ca if os.path.exists(ca) else None).wrap_socket(raw,server_hostname=u.hostname)
        self.s=raw; self.lock=threading.Lock(); self.closed=threading.Event(); self.topics=[]; self.messages=[]; self.error=None
        key=base64.b64encode(os.urandom(16)).decode()
        raw.sendall(("GET %s?%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"%(u.path or "/",u.query,u.netloc,key)).encode())
        head=b""
        while b"\r\n\r\n" not in head:
            b=raw.recv(1)
            if not b: break
            head+=b
        if b" 101 " not in head.split(b"\r\n")[0]: raise OSError("Chat connection refused: "+head.split(b"\r\n")[0].decode(errors="replace"))
        raw.settimeout(None)
        self.send({"topic":"aws/subscribe","content":{"topics":["aws/chat"]}})
        for f in (self._read,self._beat): threading.Thread(target=f,daemon=True).start()
    def _frame(self,op,data):
        mask=os.urandom(4); n=len(data)
        head=bytes([0x80|op])+(bytes([0x80|n]) if n<126 else bytes([0xfe])+struct.pack(">H",n))
        with self.lock: self.s.sendall(head+mask+bytes(b^mask[i%4] for i,b in enumerate(data)))
    def send(self,obj): self._frame(1,json.dumps(obj).encode())
    def _take(self,n):
        out=b""
        while len(out)<n:
            b=self.s.recv(n-len(out))
            if not b: raise OSError("closed")
            out+=b
        return out
    def _read(self):
        try:
            while not self.closed.is_set():
                a,b=self._take(2); n=b&127
                if n==126: n=struct.unpack(">H",self._take(2))[0]
                elif n==127: n=struct.unpack(">Q",self._take(8))[0]
                data=self._take(n); op=a&15
                if op==9: self._frame(10,data)
                elif op==8: raise OSError("closed by server")
                elif op==1:
                    try:
                        d=json.loads(data); self.topics.append(d.get("topic"))
                        c=d.get("content"); c=json.loads(c) if isinstance(c,str) else c
                        if d.get("topic")=="aws/chat" and isinstance(c,dict) and c.get("Type")=="MESSAGE": self.messages.append(c)
                    except ValueError: pass
        except OSError as e: self.error=str(e); self.closed.set()
    def _beat(self):
        while not self.closed.wait(10):
            try: self.send({"topic":"aws/heartbeat"})
            except OSError: return
    def close(self):
        self.closed.set()
        try: self.s.close()
        except OSError: pass
