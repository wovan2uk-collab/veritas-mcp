#!/usr/bin/env python3
"""VERITAS GATEKEEPER v9 — MCP server (stdio JSON-RPC + HTTP opcional).
Tools: register_source, verify_answer (GATE obrigatorio), abstention.
Sem dependencias externas. HTTP: --http PORT (bind 127.0.0.1, sem CORS aberto,
limite de corpo 1MB). NOTA: MCP sozinho e consultivo — o enforcement real e
o host/agente chamar verify_answer e RESPEITAR BLOCK (ver PROMPT-CONTRATO.md),
ou usar VeritasGate.guard() em codigo, onde o bloqueio e mecanico."""
import json, sys
from veritas_gate import VeritasGate
from veritas_correction import structured_feedback, feedback_prompt, HttpFetcher, SourceRejected
gate = VeritasGate()
TOOLS = [
 {"name":"register_source","description":"Regista fonte verificada no ledger (id S#, texto integral, URL). Obrigatorio antes de citar.",
  "inputSchema":{"type":"object","properties":{"id":{"type":"string"},"text":{"type":"string"},"url":{"type":"string"},"title":{"type":"string"}},"required":["id","text"]}},
 {"name":"verify_answer","description":"GATE anti-alucinacao: verifica rascunho completo. Se BLOCK, NAO entregar; corrigir com fontes ou entregar safe_fallback.",
  "inputSchema":{"type":"object","properties":{"answer":{"type":"string"},"transcript":{"type":"string"}},"required":["answer"]}},
 {"name":"correction_feedback","description":"BLOCK -> ordem de trabalho: claim, razao, evidencia em falta, queries de busca. O agente TEM de buscar fonte real, registar, reescrever citado e reverificar. Abstencao so apos busca falhar.",
  "inputSchema":{"type":"object","properties":{"answer":{"type":"string"},"question":{"type":"string"}},"required":["answer"]}},
 {"name":"fetch_source","description":"O SERVIDOR busca a pagina real (texto integral) e regista no ledger. Usa isto em vez de register_source com texto teu: resumo da LLM nunca e fonte. Devolve id S# + hash + excerto.","inputSchema":{"type":"object","properties":{"id":{"type":"string"},"url":{"type":"string"}},"required":["id","url"]}},
 {"name":"abstention","description":"Devolve abstencao honesta padrao.",
  "inputSchema":{"type":"object","properties":{}}},
]
def call(name,args):
    if name=="register_source":
        # anti-fonte-falsa: excerto real buscado, nao frase escrita pela LLM
        if len(str(args.get("text","")).strip())<80:
            raise ValueError("source text too short: register the real fetched excerpt (>=80 chars), never your own sentence/summary as source")
        if not str(args.get("url","")).startswith(("http://","https://")) or "/search?" in str(args.get("url","")):
            raise ValueError("source url required: real fetched page, not a search-results URL")
        return gate.register_source(args.get("id"),args.get("text",""),args.get("url",""),args.get("title",""))
    if name=="fetch_source":
        from urllib.parse import urlparse
        host=(urlparse(str(args.get("url",""))).hostname or "")
        if not host: raise ValueError("url invalida")
        fetcher=HttpFetcher(allowed_domains=[host],timeout=20)
        try: src=fetcher.fetch_url(str(args["url"]))
        except SourceRejected as e: raise ValueError(str(e))
        out=gate.register_source(args.get("id"),src.text,url=src.url,title=src.title)
        out["excerpt"]=src.text[:600]; out["fetched_chars"]=len(src.text); return out
    if name=="verify_answer": return gate.verify_answer(args.get("answer",""),transcript=args.get("transcript"))
    if name=="correction_feedback":
        res=gate.verify_answer(args.get("answer",""))
        if res["verdict"]=="PASS": return {"verdict":"PASS","instruction":"Entregar."}
        fb=structured_feedback(res,args.get("question",""))
        fb["prompt"]=feedback_prompt(fb,gate.sources); return fb
    if name=="abstention": return {"text":gate.verify_answer("")["safe_fallback"]}
    raise ValueError(f"unknown tool {name}")
def handle(req):
    m=req.get("method"); rid=req.get("id"); p=req.get("params") or {}
    try:
        if m=="initialize": r={"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"veritas-gatekeeper","version":"9.1.0"}}
        elif m=="tools/list": r={"tools":TOOLS}
        elif m=="tools/call":
            out=call(p.get("name"),p.get("arguments") or {})
            r={"content":[{"type":"text","text":json.dumps(out,ensure_ascii=False)}],"isError":False}
        elif m=="ping": r={}
        elif m in ("notifications/initialized","initialized"): return None
        else: return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":f"method not found {m}"}}
        return {"jsonrpc":"2.0","id":rid,"result":r}
    except Exception as e:
        return {"jsonrpc":"2.0","id":rid,"error":{"code":-32602,"message":str(e)}}
def stdio():
    for line in sys.stdin:
        line=line.strip()
        if not line: continue
        try: req=json.loads(line)
        except Exception: continue
        resp=handle(req)
        if resp: sys.stdout.write(json.dumps(resp,ensure_ascii=False)+"\n"); sys.stdout.flush()
def http(port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    class H(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_GET(self):
            body=json.dumps({"status":"healthy","version":"9.1.0","tools":[t["name"] for t in TOOLS]}).encode()
            self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(body)
        def do_POST(self):
            n=int(self.headers.get("Content-Length",0))
            if n<=0 or n>1_000_000:
                self.send_response(413); self.end_headers(); return
            req=json.loads(self.rfile.read(n).decode())
            resp=handle(req) or {}
            body=json.dumps(resp,ensure_ascii=False).encode()
            self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(body)
    ThreadingHTTPServer(("127.0.0.1",port),H).serve_forever()
if __name__=="__main__":
    if len(sys.argv)>2 and sys.argv[1]=="--http": http(int(sys.argv[2]))
    else: stdio()
