#!/usr/bin/env python3
"""Instalador do Claude Spend.

Faz tudo que a maquina precisa, sem editar nada na mao:

  1. cria o atalho de inicializacao do Windows, que sobe o painel sem janela
  2. cria o atalho "Claude Spend" na area de trabalho
  3. instala as skins do Rainmeter (Claude e ChatGPT), se houver Rainmeter
  4. sobe o servidor

Uso:  python install.py          instala e inicia
      python install.py --remove desinstala
"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
PORTA = 8791
APPDATA = os.environ.get("APPDATA", "")
STARTUP = os.path.join(APPDATA, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
VBS = os.path.join(STARTUP, "Claude Spend.vbs")


def area_de_trabalho():
    """A area de trabalho pode estar no perfil, no OneDrive, e com nome traduzido."""
    home = os.path.expanduser("~")
    candidatos = [
        os.path.join(home, "Desktop"),
        os.path.join(home, "OneDrive", "Desktop"),
        os.path.join(home, "OneDrive", "Area de Trabalho"),
        os.path.join(home, "OneDrive", "\u00c1rea de Trabalho"),
        os.path.join(home, "\u00c1rea de Trabalho"),
    ]
    for c in candidatos:
        if os.path.isdir(c):
            return c
    return None


def pasta_skins_rainmeter():
    """Le o SkinPath configurado; so cair no padrao se nao achar."""
    ini = os.path.join(APPDATA, "Rainmeter", "Rainmeter.ini")
    try:
        raw = open(ini, "rb").read()
        try:
            texto = raw.decode("utf-16")
        except Exception:
            texto = raw.decode("utf-8", "replace")
        for linha in texto.splitlines():
            if linha.lower().startswith("skinpath="):
                caminho = linha.split("=", 1)[1].strip()
                if os.path.isdir(caminho):
                    return caminho
    except Exception:
        pass
    for c in [os.path.join(os.path.expanduser("~"), "Documents", "Rainmeter", "Skins"),
              os.path.join(os.path.expanduser("~"), "OneDrive", "Documentos", "Rainmeter", "Skins")]:
        if os.path.isdir(c):
            return c
    return None


def rainmeter_exe():
    for c in [r"C:\Program Files\Rainmeter\Rainmeter.exe",
              r"C:\Program Files (x86)\Rainmeter\Rainmeter.exe"]:
        if os.path.exists(c):
            return c
    return None


def no_ar():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/api/health", timeout=2) as r:
            return json.loads(r.read()).get("app") == "claude-spend"
    except Exception:
        return False


def instalar():
    if os.name != "nt":
        print("Este instalador e para Windows.")
        return 1

    print("Claude Spend, instalando\n")

    # 1) inicio automatico
    os.makedirs(STARTUP, exist_ok=True)
    bat = os.path.join(AQUI, "start-server.bat")
    with open(VBS, "w", encoding="utf-8") as f:
        f.write(
            "' Claude Spend: inicia o painel sem abrir nenhuma janela.\n"
            "' Para desligar o inicio automatico, apague este arquivo.\n"
            f'CreateObject("WScript.Shell").Run """{bat}""", 0, False\n'
        )
    print(f"  [ok] inicio automatico: {VBS}")

    # 2) atalho na area de trabalho
    desk = area_de_trabalho()
    if desk:
        url = os.path.join(desk, "Claude Spend.url")
        with open(url, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(f"[InternetShortcut]\nURL=http://127.0.0.1:{PORTA}/\nIconIndex=0\n")
        print(f"  [ok] atalho: {url}")
    else:
        print("  [--] nao achei a area de trabalho, pulando o atalho")

    # 3) skin do Rainmeter
    skins = pasta_skins_rainmeter()
    rm = rainmeter_exe()
    if skins:
        destino = os.path.join(skins, "ClaudeSpend")
        os.makedirs(destino, exist_ok=True)
        sys.path.insert(0, AQUI)
        try:
            import build_skin

            with open(os.path.join(destino, "ClaudeSpend.ini"), "w",
                      encoding="utf-8-sig", newline="\r\n") as f:
                f.write(build_skin.build())
            print(f"  [ok] skin do Rainmeter: {destino}")
            if rm:
                subprocess.run([rm, "!RefreshApp"], check=False)
                time.sleep(3)
                subprocess.run([rm, "!ActivateConfig", "ClaudeSpend", "ClaudeSpend.ini"], check=False)
                print("  [ok] skin ativada, arraste para onde quiser")
        except Exception as e:
            print(f"  [--] nao consegui gerar a skin: {e}")
    else:
        print("  [--] Rainmeter nao encontrado, pulando o widget de desktop")

    # 4) sobe o servidor
    if no_ar():
        print("  [ok] painel ja estava rodando")
    else:
        subprocess.Popen(["wscript", VBS], shell=False)
        for _ in range(20):
            time.sleep(1)
            if no_ar():
                break
        print("  [ok] painel no ar" if no_ar() else "  [!!] o painel nao subiu, rode start-server.bat na mao")

    print(f"\nPronto. Abra http://127.0.0.1:{PORTA}/ ou o atalho na area de trabalho.")
    return 0


def remover():
    if os.path.exists(VBS):
        os.remove(VBS)
        print(f"  [ok] removido {VBS}")
    desk = area_de_trabalho()
    if desk:
        url = os.path.join(desk, "Claude Spend.url")
        if os.path.exists(url):
            os.remove(url)
            print(f"  [ok] removido {url}")
    skins = pasta_skins_rainmeter()
    rm = rainmeter_exe()
    for pasta in ("ClaudeSpend", "GptSpend"):
        if skins and os.path.isdir(os.path.join(skins, pasta)):
            if rm:
                subprocess.run([rm, "!DeactivateConfig", pasta], check=False)
                time.sleep(2)
            shutil.rmtree(os.path.join(skins, pasta), ignore_errors=True)
            print(f"  [ok] skin {pasta} removida")
    print("\nPara parar o painel agora: taskkill /F /IM pythonw.exe")
    return 0


if __name__ == "__main__":
    sys.exit(remover() if "--remove" in sys.argv else instalar())
