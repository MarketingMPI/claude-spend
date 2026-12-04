#!/usr/bin/env python3
"""
Claude Spend - painel local de gasto da conta Anthropic.

Le (somente leitura) os bancos state.db do Hermes, onde cada chamada de API
fica registrada em session_model_usage com tokens e custo estimado em USD.

Uso:  python server.py [--port 8777] [--host 127.0.0.1]
"""

import argparse
import base64
import glob
import json
import os
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERMES = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "hermes")
HERE = os.path.dirname(os.path.abspath(__file__))

# cache curto para nao martelar o disco a cada poll
_CACHE = {"at": 0.0, "payload": None}
CACHE_TTL = 3.0


def db_paths():
    paths = []
    root = os.path.join(HERMES, "state.db")
    if os.path.exists(root):
        paths.append(("default", root))
    for p in glob.glob(os.path.join(HERMES, "profiles", "*", "state.db")):
        paths.append((os.path.basename(os.path.dirname(p)), p))
    return paths


def connect_ro(path):
    uri = "file:" + path.replace("\\", "/").replace("?", "%3f").replace("#", "%23") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=2.0)
    con.row_factory = sqlite3.Row
    return con


def day_key(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def collect():
    """Le todos os bancos e devolve linhas de uso normalizadas.

    Tambem monta o perfil de atividade de cada sessao (mensagens por dia), que
    e o peso usado para distribuir o custo. Sem isso, uma sessao de semanas
    teria o custo espalhado igualmente por dias em que nada aconteceu.
    """
    rows = []
    sessions = {}
    errors = []
    atividade = {}
    for profile, path in db_paths():
        try:
            con = connect_ro(path)
        except Exception as e:  # banco travado ou inexistente
            errors.append(f"{profile}: {e}")
            continue
        try:
            for r in con.execute(
                """
                SELECT u.session_id, u.model, u.billing_provider AS provider,
                       u.api_call_count, u.input_tokens, u.output_tokens,
                       u.cache_read_tokens, u.cache_write_tokens, u.reasoning_tokens,
                       u.estimated_cost_usd, u.actual_cost_usd, u.task,
                       u.first_seen, u.last_seen,
                       s.title, s.display_name, s.source, s.cwd
                  FROM session_model_usage u
                  LEFT JOIN sessions s ON s.id = u.session_id
                """
            ):
                d = dict(r)
                d["profile"] = profile
                if not d.get("first_seen") or not d.get("last_seen"):
                    continue
                d["anthropic"] = d.get("provider") == "anthropic" or str(d.get("model", "")).startswith("claude")
                d["openai"] = "openai" in (d.get("provider") or "") or str(d.get("model", "")).startswith("gpt")
                rows.append(d)
                sid = d["session_id"]
                cur = sessions.get(sid)
                if not d["anthropic"]:
                    continue
                cost = d["estimated_cost_usd"] or 0.0
                if cur is None:
                    sessions[sid] = {
                        "id": sid,
                        "profile": profile,
                        "title": d.get("title") or d.get("display_name") or "sem titulo",
                        "source": d.get("source") or "",
                        "models": {d["model"]},
                        "cost": cost,
                        "calls": d["api_call_count"] or 0,
                        "last": d["last_seen"],
                        "first": d["first_seen"],
                    }
                else:
                    cur["models"].add(d["model"])
                    cur["cost"] += cost
                    cur["calls"] += d["api_call_count"] or 0
                    cur["last"] = max(cur["last"], d["last_seen"])
                    cur["first"] = min(cur["first"], d["first_seen"])
            for r in con.execute(
                """
                SELECT session_id,
                       strftime('%Y-%m-%d', timestamp, 'unixepoch', 'localtime') AS dia,
                       COUNT(*) AS n
                  FROM messages
                 WHERE role = 'assistant'
                 GROUP BY session_id, dia
                """
            ):
                atividade.setdefault(r["session_id"], {})[r["dia"]] = r["n"]
        except Exception as e:
            errors.append(f"{profile}: {e}")
        finally:
            con.close()
    return rows, sessions, errors, atividade


def spread_by_day(row, buckets, atividade=None):
    """Distribui o custo da linha pelos dias em que a sessao realmente rodou.

    O peso de cada dia e o numero de respostas do assistente naquele dia. Um
    rateio por tempo decorrido estaria errado: uma sessao reaberta ao longo de
    semanas receberia custo em todos os dias do intervalo, inclusive nos dias
    parados. Sem perfil de atividade, o custo vai para o ultimo dia visto, que
    e onde a chamada de fato aconteceu.
    """
    cost = row["estimated_cost_usd"] or 0.0
    if cost <= 0:
        return
    a, b = row["first_seen"], row["last_seen"]
    dia_ini, dia_fim = day_key(a), day_key(b)

    pesos = {}
    if atividade:
        perfil = atividade.get(row["session_id"]) or {}
        pesos = {d: n for d, n in perfil.items() if dia_ini <= d <= dia_fim and n > 0}

    total = sum(pesos.values())
    if total > 0:
        for d, n in pesos.items():
            buckets[d] = buckets.get(d, 0.0) + cost * n / total
    else:
        buckets[dia_fim] = buckets.get(dia_fim, 0.0) + cost


def build_payload():
    now = time.time()
    rows_todas, sessions, errors, atividade = collect()
    rows = [r for r in rows_todas if r.get("anthropic")]

    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    yesterday = today - 86400
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()

    daily = {}
    for r in rows:
        spread_by_day(r, daily, atividade)

    def window_cost(start, end=None):
        end = end if end is not None else now + 1
        tot = 0.0
        for k, v in daily.items():
            ts = datetime.strptime(k, "%Y-%m-%d").timestamp()
            if start <= ts < end:
                tot += v
        return tot

    # serie dos ultimos 45 dias, sem buracos
    series = []
    for i in range(44, -1, -1):
        d = datetime.fromtimestamp(today - i * 86400)
        k = d.strftime("%Y-%m-%d")
        series.append({"day": k, "cost": round(daily.get(k, 0.0), 4)})

    # por modelo e por provedor
    models, providers, tasks = {}, {}, {}
    tok = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "reasoning": 0}
    calls = 0
    total = 0.0
    anth_total = 0.0
    for r in rows:
        c = r["estimated_cost_usd"] or 0.0
        total += c
        prov = r["provider"] or "desconhecido"
        if prov == "anthropic":
            anth_total += c
        m = models.setdefault(r["model"], {"model": r["model"], "cost": 0.0, "calls": 0, "provider": prov})
        m["cost"] += c
        m["calls"] += r["api_call_count"] or 0
        p = providers.setdefault(prov, {"provider": prov, "cost": 0.0, "calls": 0})
        p["cost"] += c
        p["calls"] += r["api_call_count"] or 0
        t = (r["task"] or "conversa")
        tk = tasks.setdefault(t, {"task": t, "cost": 0.0})
        tk["cost"] += c
        tok["input"] += r["input_tokens"] or 0
        tok["output"] += r["output_tokens"] or 0
        tok["cache_read"] += r["cache_read_tokens"] or 0
        tok["cache_write"] += r["cache_write_tokens"] or 0
        tok["reasoning"] += r["reasoning_tokens"] or 0
        calls += r["api_call_count"] or 0

    # ritmo da ultima hora e das ultimas 24h, pelas linhas ativas na janela
    def rate(window_s):
        tot = 0.0
        start = now - window_s
        for r in rows:
            a, b = r["first_seen"], r["last_seen"]
            if b < start:
                continue
            c = r["estimated_cost_usd"] or 0.0
            if b <= a:
                tot += c
            else:
                overlap = max(0.0, min(b, now) - max(a, start))
                tot += c * overlap / (b - a)
        return tot

    sess_list = sorted(sessions.values(), key=lambda s: s["last"], reverse=True)
    recent = []
    for s in sess_list[:14]:
        recent.append(
            {
                "title": (s["title"] or "")[:70],
                "profile": s["profile"],
                "models": sorted(s["models"]),
                "cost": round(s["cost"], 4),
                "calls": s["calls"],
                "last": s["last"],
                "live": (now - s["last"]) < 900,
            }
        )

    top = sorted(sessions.values(), key=lambda s: s["cost"], reverse=True)[:8]
    top_sessions = [
        {
            "title": (s["title"] or "")[:70],
            "profile": s["profile"],
            "cost": round(s["cost"], 4),
            "calls": s["calls"],
            "last": s["last"],
        }
        for s in top
    ]

    days_tracked = max(1, len({s["day"] for s in series if s["cost"] > 0}))
    first_ts = min((r["first_seen"] for r in rows), default=now)

    # projecao do mes: ritmo do mes corrente estendido ate o ultimo dia
    now_dt = datetime.now()
    days_elapsed = now_dt.day - 1 + (now_dt.hour * 3600 + now_dt.minute * 60) / 86400.0
    nxt = (now_dt.replace(day=28) + timedelta(days=4)).replace(day=1)
    days_in_month = (nxt - now_dt.replace(day=1)).days
    month_cost = window_cost(month_start)
    projection = month_cost / days_elapsed * days_in_month if days_elapsed > 0.2 else month_cost

    # GPT: nao ha preco por token no plano ChatGPT, entao medimos volume
    gpt_rows = [r for r in rows_todas if r.get("openai")]
    gpt_dias = {}
    gpt_tokens = 0
    gpt_calls = 0
    gpt_modelos = {}
    for r in gpt_rows:
        n = r["api_call_count"] or 0
        gpt_calls += n
        gpt_tokens += (r["input_tokens"] or 0) + (r["output_tokens"] or 0)
        gpt_modelos[r["model"]] = gpt_modelos.get(r["model"], 0) + n
        k = day_key(r["last_seen"])
        gpt_dias[k] = gpt_dias.get(k, 0) + n
    gpt_serie = []
    for i in range(13, -1, -1):
        dia = datetime.fromtimestamp(today - i * 86400).strftime("%Y-%m-%d")
        gpt_serie.append({"day": dia, "calls": gpt_dias.get(dia, 0)})
    hoje_key = datetime.fromtimestamp(today).strftime("%Y-%m-%d")
    gpt_local = {
        "calls_today": gpt_dias.get(hoje_key, 0),
        "calls_7d": sum(d["calls"] for d in gpt_serie[-7:]),
        "calls_all": gpt_calls,
        "tokens_all": gpt_tokens,
        "series": gpt_serie,
        "models": sorted(({"model": m, "calls": c} for m, c in gpt_modelos.items()),
                         key=lambda x: -x["calls"])[:6],
    }

    return {
        "generated_at": now,
        "plan": plan_cached(),
        "gpt": gpt_cached(),
        "gpt_local": gpt_local,
        "totals": {
            "today": round(window_cost(today), 4),
            "yesterday": round(window_cost(yesterday, today), 4),
            "last7": round(window_cost(today - 6 * 86400), 4),
            "last30": round(window_cost(today - 29 * 86400), 4),
            "month": round(month_cost, 4),
            "projection": round(projection, 4),
            "all": round(total, 4),
            "anthropic": round(anth_total, 4),
        },
        "rate": {"hour": round(rate(3600), 4), "day": round(rate(86400), 4)},
        "series": series,
        "models": sorted(models.values(), key=lambda m: m["cost"], reverse=True),
        "providers": sorted(providers.values(), key=lambda p: p["cost"], reverse=True),
        "tasks": sorted(tasks.values(), key=lambda t: t["cost"], reverse=True)[:6],
        "tokens": tok,
        "calls": calls,
        "sessions_count": len(sessions),
        "recent": recent,
        "top_sessions": top_sessions,
        "avg_day": round(sum(s["cost"] for s in series) / 45.0, 4),
        "tracking_since": first_ts,
        "days_tracked": days_tracked,
        "errors": errors,
    }


def payload_cached():
    now = time.time()
    if _CACHE["payload"] is None or now - _CACHE["at"] > CACHE_TTL:
        _CACHE["payload"] = build_payload()
        _CACHE["at"] = now
    return _CACHE["payload"]


_PLAN = {"at": 0.0, "data": None, "good": None, "good_at": 0.0, "cooldown_until": 0.0, "profile": None, "profile_at": 0.0}
PLAN_TTL = 300.0          # o consumo do plano nao muda a cada segundo
_LAST_CLIENT = {"at": 0.0}  # ultima visita de um cliente de verdade
PLAN_COOLDOWN = 120.0     # espera minima apos um 429, ou o Retry-After enviado
PROFILE_TTL = 3600.0      # dados da conta praticamente nao mudam


PLAN_CACHE_FILE = os.path.join(HERE, "plan_cache.json")


def load_plan_cache():
    """O ultimo valor bom sobrevive a reinicios: sem isso, reiniciar durante
    uma janela de 429 deixaria o painel sem nenhum numero de plano."""
    try:
        with open(PLAN_CACHE_FILE, encoding="utf-8") as f:
            c = json.load(f)
        _PLAN["good"] = c.get("good")
        _PLAN["good_at"] = c.get("good_at", 0.0)
        _PLAN["cooldown_until"] = c.get("cooldown_until", 0.0)
        _PLAN["profile"] = (c.get("good") or {}).get("account")
        _PLAN["profile_at"] = c.get("good_at", 0.0)
    except Exception:
        pass


def save_plan_cache():
    try:
        tmp = PLAN_CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(
                {"good": _PLAN["good"], "good_at": _PLAN["good_at"],
                 "cooldown_until": _PLAN["cooldown_until"]}, f)
        os.replace(tmp, PLAN_CACHE_FILE)
    except Exception:
        pass


def oauth_token():
    """Token OAuth vivo da conta Claude, relido a cada chamada porque quem o
    renova e o app dono do arquivo.

    Procura em duas fontes, nessa ordem: Hermes e Claude Code. Assim o painel
    funciona tanto em maquina com Hermes quanto em maquina que so tem o
    Claude Code instalado.
    """
    # 1) Hermes
    try:
        with open(os.path.join(HERMES, "auth.json"), encoding="utf-8") as f:
            auth = json.load(f)
        cands = [
            c
            for c in auth.get("credential_pool", {}).get("anthropic", [])
            if c.get("access_token") and c.get("last_status") != "dead"
        ]
        cands.sort(key=lambda c: (c.get("last_status") != "ok", c.get("priority", 99)))
        if cands:
            return cands[0]["access_token"]
    except Exception:
        pass

    # 2) Claude Code
    try:
        with open(os.path.join(os.path.expanduser("~"), ".claude", ".credentials.json"), encoding="utf-8") as f:
            cred = json.load(f)
        tok = (cred.get("claudeAiOauth") or {}).get("accessToken")
        if tok:
            return tok
    except Exception:
        pass
    return None


def fetch_plan():
    """Utilizacao real do plano (janela de 5h, semanal, semanal por modelo).

    Fonte: endpoint OAuth que o proprio Claude Code usa no comando /usage.
    Esse endpoint tem rate limit proprio: ao tomar 429 entramos em espera e
    seguimos mostrando o ultimo valor bom marcado como defasado, nunca zero.
    """
    import urllib.error
    import urllib.request

    agora = time.time()

    def com_idade(base):
        if not base:
            return None
        d = dict(base)
        d["stale_s"] = round(agora - _PLAN["good_at"], 1)
        return d

    if agora < _PLAN["cooldown_until"]:
        velho = com_idade(_PLAN["good"])
        if velho:
            velho["notice"] = "limite de consultas da Anthropic atingido, reusando a ultima leitura"
            return velho

    tok = oauth_token()
    if not tok:
        return com_idade(_PLAN["good"]) or {
            "error": "nao achei credencial da conta Claude. Faca login no Claude Code ou no Hermes nesta maquina."
        }
    hdr = {
        "Authorization": f"Bearer {tok}",
        "anthropic-beta": "oauth-2025-04-20",
        "User-Agent": "claude-cli/2.0.0",
    }

    def get(url):
        r = urllib.request.Request(url, headers=hdr)
        with urllib.request.urlopen(r, timeout=20) as resp:
            return json.loads(resp.read().decode())

    try:
        u = get("https://api.anthropic.com/api/oauth/usage")
    except urllib.error.HTTPError as e:
        if e.code == 429:
            # respeita o Retry-After quando a Anthropic manda um
            try:
                espera = float(e.headers.get("Retry-After") or 0)
            except Exception:
                espera = 0
            _PLAN["cooldown_until"] = agora + max(espera, 120.0)
            save_plan_cache()
        velho = com_idade(_PLAN["good"])
        if velho:
            velho["notice"] = f"consulta ao plano falhou ({e.code}), reusando a ultima leitura"
            return velho
        return {"error": f"nao consegui ler o uso do plano: HTTP {e.code}"}
    except Exception as e:
        velho = com_idade(_PLAN["good"])
        if velho:
            velho["notice"] = "consulta ao plano falhou, reusando a ultima leitura"
            return velho
        return {"error": f"nao consegui ler o uso do plano: {e}"}

    out = {"limits": [], "error": None, "stale_s": 0, "notice": None}

    def pct(bloco):
        if not bloco:
            return None
        v = bloco.get("utilization_precise")
        return v if v is not None else bloco.get("utilization")

    # os blocos do topo sempre vem; limits[] omite a sessao quando ela zera
    for chave, rotulo in (("five_hour", "Sessao de 5 horas"), ("seven_day", "Semana, todos os modelos")):
        bloco = u.get(chave)
        if bloco and pct(bloco) is not None:
            out["limits"].append(
                {
                    "kind": "session" if chave == "five_hour" else "weekly_all",
                    "label": rotulo,
                    "percent": pct(bloco),
                    "severity": "normal",
                    "resets_at": bloco.get("resets_at"),
                    "active": chave == "five_hour",
                }
            )

    for lim in u.get("limits") or []:
        if lim.get("kind") != "weekly_scoped":
            continue
        escopo = (lim.get("scope") or {}).get("model") or {}
        nome = f"Semana, {escopo['display_name']}" if escopo.get("display_name") else "Semana, modelo especifico"
        out["limits"].append(
            {
                "kind": "weekly_scoped",
                "label": nome,
                "percent": lim.get("percent_precise", lim.get("percent", 0)),
                "severity": lim.get("severity", "normal"),
                "resets_at": lim.get("resets_at"),
                "active": bool(lim.get("is_active")),
            }
        )

    extra = u.get("extra_usage") or {}
    out["extra_usage"] = {
        "enabled": bool(extra.get("is_enabled")),
        "reason": extra.get("disabled_reason"),
        "currency": extra.get("currency"),
    }

    if _PLAN["profile"] and agora - _PLAN["profile_at"] < PROFILE_TTL:
        out["account"] = _PLAN["profile"]
    else:
        try:
            p = get("https://api.anthropic.com/api/oauth/profile")
            org = p.get("organization") or {}
            acc = p.get("account") or {}
            out["account"] = {
                "org": org.get("name"),
                "type": org.get("organization_type"),
                "tier": org.get("rate_limit_tier"),
                "seat": org.get("seat_tier"),
                "status": org.get("subscription_status"),
                "email": acc.get("email"),
            }
            _PLAN["profile"] = out["account"]
            _PLAN["profile_at"] = agora
        except Exception:
            out["account"] = _PLAN["profile"]

    _PLAN["good"] = out
    _PLAN["good_at"] = agora
    save_plan_cache()
    return out


def plan_cached():
    """Renova so quando ha alguem olhando. Sem isso o servidor consultaria a
    Anthropic 24h por dia e voltaria a tomar 429 a toa."""
    now = time.time()
    vendo = (now - _LAST_CLIENT["at"]) < 180
    if _PLAN["data"] is None or (vendo and now - _PLAN["at"] > PLAN_TTL):
        _PLAN["data"] = fetch_plan()
        _PLAN["at"] = now
    return _PLAN["data"]


_GPT = {"at": 0.0, "data": None, "good": None, "good_at": 0.0, "cooldown_until": 0.0}
GPT_CACHE_FILE = os.path.join(HERE, "gpt_cache.json")


def load_gpt_cache():
    try:
        with open(GPT_CACHE_FILE, encoding="utf-8") as f:
            c = json.load(f)
        _GPT["good"] = c.get("good")
        _GPT["good_at"] = c.get("good_at", 0.0)
        _GPT["cooldown_until"] = c.get("cooldown_until", 0.0)
    except Exception:
        pass


def save_gpt_cache():
    try:
        tmp = GPT_CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"good": _GPT["good"], "good_at": _GPT["good_at"],
                       "cooldown_until": _GPT["cooldown_until"]}, f)
        os.replace(tmp, GPT_CACHE_FILE)
    except Exception:
        pass


def codex_token():
    """Token OAuth do ChatGPT, do Hermes ou do Codex CLI."""
    try:
        with open(os.path.join(HERMES, "auth.json"), encoding="utf-8") as f:
            auth = json.load(f)
        for c in auth.get("credential_pool", {}).get("openai-codex", []):
            if c.get("access_token"):
                return c["access_token"]
    except Exception:
        pass
    try:
        with open(os.path.join(os.path.expanduser("~"), ".codex", "auth.json"), encoding="utf-8") as f:
            c = json.load(f)
        return (c.get("tokens") or {}).get("access_token")
    except Exception:
        pass
    return None


def conta_do_token(tok):
    """O JWT do ChatGPT ja carrega plano, email e id da conta."""
    try:
        corpo = tok.split(".")[1]
        corpo += "=" * (-len(corpo) % 4)
        claims = json.loads(base64.urlsafe_b64decode(corpo))
        auth = claims.get("https://api.openai.com/auth", {}) or {}
        return {
            "email": claims.get("email"),
            "plan": auth.get("chatgpt_plan_type"),
            "account_id": auth.get("chatgpt_account_id"),
        }
    except Exception:
        return {}


def fetch_gpt():
    """Consumo do plano ChatGPT, a mesma fonte que o Codex usa.

    primary_window e a janela de 5 horas, secondary_window a semanal.
    """
    import urllib.error
    import urllib.request

    agora = time.time()

    def com_idade(base):
        if not base:
            return None
        d = dict(base)
        d["stale_s"] = round(agora - _GPT["good_at"], 1)
        return d

    if agora < _GPT["cooldown_until"]:
        velho = com_idade(_GPT["good"])
        if velho:
            velho["notice"] = "limite de consultas atingido, reusando a ultima leitura"
            return velho

    tok = codex_token()
    if not tok:
        return com_idade(_GPT["good"]) or {
            "error": "nao achei credencial do ChatGPT. Faca login no Codex ou no Hermes nesta maquina."
        }
    conta = conta_do_token(tok)
    hdr = {
        "Authorization": f"Bearer {tok}",
        "User-Agent": "codex-cli/0.60.0",
        "chatgpt-account-id": conta.get("account_id") or "",
    }
    try:
        r = urllib.request.Request("https://chatgpt.com/backend-api/codex/usage", headers=hdr)
        with urllib.request.urlopen(r, timeout=20) as resp:
            u = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            _GPT["cooldown_until"] = agora + 600
        elif e.code == 429:
            _GPT["cooldown_until"] = agora + 300
        save_gpt_cache()
        velho = com_idade(_GPT["good"])
        if velho:
            velho["notice"] = f"consulta ao plano ChatGPT falhou ({e.code}), reusando a ultima leitura"
            return velho
        return {"error": f"nao consegui ler o uso do ChatGPT: HTTP {e.code}"}
    except Exception as e:
        velho = com_idade(_GPT["good"])
        if velho:
            velho["notice"] = "consulta ao plano ChatGPT falhou, reusando a ultima leitura"
            return velho
        return {"error": f"nao consegui ler o uso do ChatGPT: {e}"}

    rl = u.get("rate_limit") or {}
    out = {"limits": [], "error": None, "stale_s": 0, "notice": None}
    for chave, rotulo, kind in (
        ("primary_window", "Janela de 5 horas", "session"),
        ("secondary_window", "Semana", "weekly_all"),
    ):
        w = rl.get(chave)
        if not w:
            continue
        reset_at = w.get("reset_at")
        iso = datetime.fromtimestamp(reset_at, timezone.utc).isoformat() if reset_at else None
        out["limits"].append(
            {
                "kind": kind,
                "label": rotulo,
                "percent": float(w.get("used_percent") or 0),
                "resets_at": iso,
                "active": chave == "primary_window",
            }
        )
    out["limit_reached"] = bool(rl.get("limit_reached"))
    out["account"] = {
        "email": u.get("email") or conta.get("email"),
        "plan": u.get("plan_type") or conta.get("plan"),
    }
    creditos = u.get("credits") or {}
    out["credits"] = {"has": bool(creditos.get("has_credits")), "balance": creditos.get("balance")}

    _GPT["good"] = out
    _GPT["good_at"] = agora
    save_gpt_cache()
    return out


def gpt_cached():
    now = time.time()
    vendo = (now - _LAST_CLIENT["at"]) < 180
    if _GPT["data"] is None or (vendo and now - _GPT["at"] > PLAN_TTL):
        _GPT["data"] = fetch_gpt()
        _GPT["at"] = now
    return _GPT["data"]


def brl(v):
    """Formata em dolar com separadores no padrao brasileiro."""
    if v >= 1000:
        return "$" + f"{v:,.0f}".replace(",", ".")
    if v >= 100:
        return "$" + f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "$" + f"{v:.2f}".replace(".", ",")


def rainmeter_text():
    """Texto chave=valor para a skin do Rainmeter.

    Formatar aqui mantem o .ini simples: o widget so exibe o que chega.
    As barras recebem percentual 0 a 100 ja normalizado.
    """
    d = payload_cached()
    t = d["totals"]
    plano = d.get("plan") or {}
    sess = next((l for l in plano.get("limits") or [] if l["kind"] == "session"), None)
    week = next((l for l in plano.get("limits") or [] if l["kind"] == "weekly_all"), None)

    def hhmm(iso):
        if not iso:
            return "--"
        try:
            dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
            return dt.strftime("%H:%M") if (dt - datetime.now().astimezone()).days < 1 else dt.strftime("%d/%m")
        except Exception:
            return "--"

    lines = [
        # O WebParser do Rainmeter descarta os primeiros grupos capturados,
        # entao as duas primeiras linhas existem so para ocupar esse espaco.
        "pad=x",
        "pad2=x",
        f"sess={sess['percent']:.0f}" if sess else "sess=0",
        f"sesslbl={sess['percent']:.0f}% da sessao de 5h" if sess else "sesslbl=plano indisponivel",
        f"sessreset=reseta {hhmm(sess['resets_at'])}" if sess else "sessreset=plano indisponivel agora",
        f"week={week['percent']:.0f}" if week else "week=0",
        f"weeklbl={week['percent']:.0f}% da semana" if week else "weeklbl=--",
        f"weekreset=reseta {hhmm(week['resets_at'])}" if week else "weekreset=",
        f"today={brl(t['today'])}",
        f"yesterday={brl(t['yesterday'])}",
        f"hour={brl(d['rate']['hour'])}",
        f"w7={brl(t['last7'])}",
        f"w30={brl(t['last30'])}",
        f"all={brl(t['all'])}",
        f"proj={brl(t['projection'])}",
        f"stamp={datetime.fromtimestamp(d['generated_at']).strftime('%H:%M')}",
    ]
    s = d["series"][-14:]
    mx = max([x["cost"] for x in s] + [0.01])
    for i, x in enumerate(s, 1):
        lines.append(f"d{i}={x['cost'] / mx * 100:.0f}")
    first, last = s[0]["day"], s[-1]["day"]
    lines.append(f"from={first[8:10]}/{first[5:7]}")
    lines.append(f"to={last[8:10]}/{last[5:7]}")
    return "\n".join(lines) + "\n"


def rainmeter_gpt_text():
    """Campos da skin do GPT. Mesmo padding de duas linhas da skin do Claude."""
    d = payload_cached()
    g = d.get("gpt") or {}
    loc = d.get("gpt_local") or {}
    sess = next((l for l in g.get("limits") or [] if l["kind"] == "session"), None)
    week = next((l for l in g.get("limits") or [] if l["kind"] == "weekly_all"), None)

    def hhmm(iso):
        if not iso:
            return "--"
        try:
            dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
            return dt.strftime("%H:%M") if (dt - datetime.now().astimezone()).days < 1 else dt.strftime("%d/%m")
        except Exception:
            return "--"

    lines = [
        "pad=x",
        "pad2=x",
        f"sess={sess['percent']:.0f}" if sess else "sess=0",
        f"sessreset=reseta {hhmm(sess['resets_at'])}" if sess else "sessreset=plano indisponivel agora",
        f"week={week['percent']:.0f}" if week else "week=0",
        f"weekreset=reseta {hhmm(week['resets_at'])}" if week else "weekreset=--",
        f"today={loc.get('calls_today', 0)} chamadas",
        f"w7={loc.get('calls_7d', 0)} em 7d",
        f"stamp={datetime.fromtimestamp(d['generated_at']).strftime('%H:%M')}",
    ]
    serie = loc.get("series") or []
    mx = max([x["calls"] for x in serie] + [1])
    for i in range(1, 15):
        v = serie[i - 1]["calls"] if i <= len(serie) else 0
        lines.append(f"d{i}={v / mx * 100:.0f}")
    return chr(10).join(lines) + chr(10)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, body, ctype, code=200):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, ctype):
        path = os.path.join(HERE, name)
        if not os.path.exists(path):
            self._send("nao encontrado", "text/plain; charset=utf-8", 404)
            return
        with open(path, "rb") as f:
            self._send(f.read(), ctype)

    def do_GET(self):
        route = self.path.split("?")[0].rstrip("/") or "/"
        if route in ("/", "/widget", "/api/usage", "/api/rainmeter", "/api/rainmeter-gpt"):
            _LAST_CLIENT["at"] = time.time()
        if route == "/":
            self._file("index.html", "text/html; charset=utf-8")
        elif route == "/widget":
            self._file("widget.html", "text/html; charset=utf-8")
        elif route == "/api/usage":
            try:
                self._send(json.dumps(payload_cached()), "application/json; charset=utf-8")
            except Exception as e:
                self._send(json.dumps({"error": str(e)}), "application/json; charset=utf-8", 500)
        elif route == "/api/rainmeter":
            try:
                self._send(rainmeter_text(), "text/plain; charset=utf-8")
            except Exception as e:
                self._send(f"erro={e}\n", "text/plain; charset=utf-8", 500)
        elif route == "/api/rainmeter-gpt":
            try:
                self._send(rainmeter_gpt_text(), "text/plain; charset=utf-8")
            except Exception as e:
                self._send(f"erro={e}" + chr(10), "text/plain; charset=utf-8", 500)
        elif route == "/api/health":
            self._send(
                json.dumps({"ok": True, "app": "claude-spend", "dbs": [p for _, p in db_paths()]}),
                "application/json",
            )
        else:
            self._send("nao encontrado", "text/plain; charset=utf-8", 404)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """Navegador fechando keep-alive nao e erro, nao sujar o log."""
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def regenerate_widget():
    """Reescreve widget.html com um retrato atual dos dados."""
    try:
        d = payload_cached()
        slim = {
            "generated_at": d["generated_at"],
            "plan": d.get("plan"),
            "totals": d["totals"],
            "rate": d["rate"],
            "series": d["series"][-14:],
        }
        src_path = os.path.join(HERE, "widget.src.html")
        if not os.path.exists(src_path):
            return
        with open(src_path, encoding="utf-8") as f:
            src = f.read()
        tmp = os.path.join(HERE, "widget.html.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(src.replace("__BOOT__", json.dumps(slim)))
        os.replace(tmp, os.path.join(HERE, "widget.html"))
    except Exception:
        pass


def widget_loop():
    while True:
        regenerate_widget()
        time.sleep(60)


def already_running(host, port):
    """Evita segunda instancia. No Windows o bind duplicado nao da erro,
    entao a checagem tem que ser por requisicao HTTP, nao pelo socket."""
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=2) as r:
            return json.loads(r.read()).get("app") == "claude-spend"
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    if already_running(args.host, args.port):
        print(f"ja existe um Claude Spend em http://{args.host}:{args.port}, saindo", flush=True)
        return
    load_plan_cache()
    load_gpt_cache()
    srv = Server((args.host, args.port), Handler)
    threading.Thread(target=widget_loop, daemon=True).start()
    print(f"Claude Spend rodando em http://{args.host}:{args.port}", flush=True)
    print(f"bancos lidos: {len(db_paths())}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
