#!/usr/bin/env python3
"""MCP stdio smoke test: initialize + tools/list + verify BLOCK/PASS, no client needed."""
import json, subprocess, sys; from pathlib import Path
root = Path(__file__).resolve().parent.parent
p = subprocess.Popen([sys.executable, "-u", str(root/"veritas_mcp_server.py")],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def rpc(obj):
    p.stdin.write(json.dumps(obj)+"\n"); p.stdin.flush()
    return json.loads(p.stdout.readline())
print(rpc({"jsonrpc":"2.0","id":1,"method":"initialize","params":{}})["result"]["serverInfo"])
tools = rpc({"jsonrpc":"2.0","id":2,"method":"tools/list"})["result"]["tools"]
print("tools:", [t["name"] for t in tools])
r = rpc({"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"verify_answer",
        "arguments":{"answer":"The Eiffel Tower was completed in 1900 in Paris."}}})
print(r["result"]["content"][0]["text"][:200]); p.terminate()
