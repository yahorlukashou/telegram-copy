from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import hmac, secrets, subprocess, time, os
import base64, html, json, sys
folder=Path(sys.argv[1]).resolve()
app=folder/"Copy for Telegram.app"
exe=app/"Contents/MacOS/TelegramCopy"
page_path=folder/"Copy for Telegram.html"
if not exe.is_file() or page_path.is_symlink():
    raise ValueError("Provide the output folder containing the built app")
post=json.loads((app/"Contents/Resources/Post.json").read_text(encoding="utf-8"))
parts=post["segments"]
photo=""
if post.get("image")=="Photo.png":
    payload=(app/"Contents/Resources/Photo.png").read_bytes()
    photo='<img alt="Telegram photo" src="data:image/png;base64,'+base64.b64encode(payload).decode("ascii")+'">'
def render(p):
    content = html.escape(p["text"])
    if p.get("pre"):
        lang = html.escape(p.get("language", ""))
        content = f'<pre><code data-language="{lang}">{content}</code></pre>'
    else:
        content = content.replace("\n", "<br>")
    for flag, tag in (("bold", "strong"), ("italic", "em"), ("underline", "u"),
                      ("strikethrough", "s"), ("code", "code"), ("date", "time")):
        if p.get(flag):
            content = f"<{tag}>{content}</{tag}>"
    if "url" in p:
        href = html.escape(p["url"], quote=True)
        content = f'<a target="_blank" rel="noopener noreferrer" href="{href}">{content}</a>'
    if "mention" in p:
        content = f'<span class="mention">{content}</span>'
    if p.get("spoiler"):
        content = f'<details class="spoiler"><summary>Spoiler</summary>{content}</details>'
    return content


def render_parts(parts):
    items = []
    quote = []
    collapsed = False
    for part in [*parts, None]:
        if quote and (not part or not part.get("quote") or part.get("collapsed", False) != collapsed):
            block = "<blockquote>" + "".join(quote) + "</blockquote>"
            items.append("<details><summary>Quote</summary>" + block + "</details>" if collapsed else block)
            quote.clear()
        if part is None:
            break
        if part.get("quote"):
            collapsed = part.get("collapsed", False)
            quote.append(render(part))
        else:
            items.append(render(part))
    return "".join(items)

key=secrets.token_hex(32)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def setup(self):
        super().setup()
        self.connection.settimeout(3)
    def allowed(self):
        return (self.headers.get("Host")==host and self.path=="/copy" and
            self.headers.get("Origin")=="null" and self.headers.get("Content-Length","0")=="0" and
            not self.headers.get("Transfer-Encoding"))
    def done(self,status,reply=b''):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin","null")
        self.send_header("Access-Control-Allow-Headers","X-Post-Key")
        self.send_header("Access-Control-Allow-Methods","POST")
        self.send_header("Access-Control-Allow-Private-Network","true")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type","text/plain")
        self.send_header("Content-Length",str(len(reply)))
        self.end_headers()
        if reply: self.wfile.write(reply)
    def do_OPTIONS(self):
        self.done(204 if self.allowed() else 403)
    def do_POST(self):
        if not self.allowed() or not hmac.compare_digest(self.headers.get('X-Post-Key','').encode(),key.encode()):
            self.done(403)
            return
        try:
            if photo:
                # The photo owner must stay alive until Telegram requests the PNG.
                subprocess.run(["/usr/bin/open", "-n", "-g", str(app), "--args", "--copy"],
                               capture_output=True, timeout=5, check=True)
            else:
                result=subprocess.run([str(exe),"--copy"],capture_output=True,timeout=5,check=True)
                if b"native Telegram data" not in result.stdout: raise ValueError()
        except (OSError,ValueError,subprocess.SubprocessError):
            self.done(500)
            return
        print("Requested native copy from button",flush=True)
        self.done(200,b'verified')
with HTTPServer(('127.0.0.1',0),Handler) as server:
    port=server.server_port
    host='127.0.0.1:'+str(port)
    page=Path(__file__).with_name("preview.html").read_text(encoding="utf-8")
    page=page.replace('__PORT__',str(port)).replace('__KEY__',key)
    page=page.replace('__COUNT__',format(sum(len(p["text"]) for p in parts),","))
    page=page.replace('__MESSAGE__',photo+render_parts(parts))
    with open(folder/('.copy-'+secrets.token_hex(8)), 'x', encoding="utf-8",
              opener=lambda p,flags: os.open(p,flags,0o600)) as f:
        f.write(page)
    os.replace(f.name,page_path)
    print("Local button available for two hours:",page_path,flush=True)
    server.timeout=2
    until=time.monotonic()+7200
    while time.monotonic()<until:
        server.handle_request()
