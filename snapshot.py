#!/usr/bin/env python3
"""Gera widget.html com um retrato dos dados embutido.

O widget busca a API ao vivo; o retrato embutido so aparece se o servidor
estiver parado, para o card nunca ficar vazio dentro do chat.
"""
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = sys.argv[1] if len(sys.argv) > 1 else "8791"

try:
    data = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/usage", timeout=30))
except Exception:
    sys.path.insert(0, HERE)
    import server  # type: ignore

    data = server.build_payload()

# o retrato so precisa do que o widget mostra
slim = {
    "generated_at": data["generated_at"],
    "totals": data["totals"],
    "rate": data["rate"],
    "series": data["series"][-14:],
}

src = open(os.path.join(HERE, "widget.src.html"), encoding="utf-8").read()
out = src.replace("__BOOT__", json.dumps(slim))
dest = os.path.join(HERE, "widget.html")
open(dest, "w", encoding="utf-8").write(out)
print(dest)
print("hoje:", slim["totals"]["today"], "| ultima hora:", slim["rate"]["hour"])
