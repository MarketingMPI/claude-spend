#!/usr/bin/env python3
"""Gera a skin do Rainmeter a partir dos campos servidos em /api/rainmeter.

Pitfall descoberto na pratica: o WebParser do Rainmeter nao entrega os dois
primeiros grupos deste regex encadeado, mesmo com o padrao casando corretamente
(validado no Python contra o texto real). Por isso o servidor emite duas linhas
"pad=" no inicio e os StringIndex comecam no terceiro grupo. Se mexer na ordem
dos campos, mantenha o padding.
"""
import os

def pasta_skins():
    """Le o SkinPath do Rainmeter.ini; a pasta muda de maquina para maquina."""
    ini = os.path.join(os.environ.get("APPDATA", ""), "Rainmeter", "Rainmeter.ini")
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
    return os.path.join(os.path.expanduser("~"), "Documents", "Rainmeter", "Skins")


SKIN = os.path.join(pasta_skins(), "ClaudeSpend")

CHAVES = ["pad", "pad2",
          "sess", "sesslbl", "sessreset", "week", "weeklbl", "weekreset",
          "today", "yesterday", "hour", "w7", "w30", "all", "proj", "stamp"] \
         + [f"d{i}" for i in range(1, 15)] + ["from", "to"]
CAMPOS = ["Pad", "Pad2",
          "Sess", "SessLbl", "SessReset", "Week", "WeekLbl", "WeekReset",
          "Today", "Yesterday", "Hour", "W7", "W30", "All", "Proj", "Stamp"] \
         + [f"D{i}" for i in range(1, 15)] + ["From", "To"]
NUMERICOS = ["Sess", "Week"] + [f"D{i}" for i in range(1, 15)]


def build():
    regexp = r"\r?\n".join(f"{k}=(.*)" for k in CHAVES)
    L = []
    A = L.append
    A("[Rainmeter]"); A("Update=1000"); A("AccurateText=1"); A("MouseActionCursor=1")
    A('LeftMouseUpAction=["http://127.0.0.1:8791/"]')
    A("MiddleMouseUpAction=[!Refresh]"); A("")
    A("[Metadata]"); A("Name=Claude Spend")
    A("Information=Consumo do plano Claude Team e equivalente em API. Clique para abrir o painel.")
    A("Version=2.2"); A("")
    A("[Variables]"); A("Fonte=Segoe UI")
    A("Accent=217,119,87"); A("AccentFraco=217,119,87,105")
    A("Dim=141,137,130"); A("Ink=240,238,230")
    A("Fundo=20,19,18,230"); A("Borda=62,58,53,255"); A("Trilho=255,255,255,22"); A("")
    A("[MeasureData]"); A("Measure=WebParser")
    A("URL=http://127.0.0.1:8791/api/rainmeter"); A("UpdateRate=10")
    A(f"RegExp=(?siU){regexp}")
    A("OnConnectErrorAction=[!ShowMeter MeterAviso][!HideMeter MeterSessCap][!UpdateMeter *][!Redraw]")
    A("FinishAction=[!HideMeter MeterAviso][!ShowMeter MeterSessCap][!UpdateMeter *][!Redraw]")
    A("")
    for i, nome in enumerate(CAMPOS, 1):
        A(f"[Measure{nome}]"); A("Measure=WebParser"); A("URL=[MeasureData]")
        A(f"StringIndex={i}"); A("")
    # string do WebParser so vira numero para as barras via Calc com DynamicVariables
    for nome in NUMERICOS:
        A(f"[Val{nome}]"); A("Measure=Calc"); A(f"Formula=[Measure{nome}]")
        A("DynamicVariables=1"); A("MinValue=0"); A("MaxValue=100"); A("")

    A("[MeterFundo]"); A("Meter=Shape")
    A("Shape=Rectangle 0,0,250,232,12 | Fill Color #Fundo# | StrokeWidth 1 | Stroke Color #Borda#"); A("")
    A("[MeterTitulo]"); A("Meter=String"); A("X=14"); A("Y=13")
    A("FontFace=#Fonte#"); A("FontSize=8.5"); A("FontColor=#Dim#"); A("StringStyle=Bold")
    A("AntiAlias=1"); A("Text=PLANO CLAUDE TEAM"); A("")
    A("[MeterStamp]"); A("Meter=String"); A("MeasureName=MeasureStamp"); A("X=236"); A("Y=13")
    A("StringAlign=Right"); A("FontFace=#Fonte#"); A("FontSize=8.5"); A("FontColor=#Dim#")
    A("AntiAlias=1"); A("Text=%1"); A("")

    A("[MeterSessPct]"); A("Meter=String"); A("MeasureName=MeasureSess"); A("X=12"); A("Y=26")
    A("FontFace=#Fonte#"); A("FontSize=27"); A("FontColor=#Accent#"); A("StringStyle=Bold")
    A("AntiAlias=1"); A("Text=%1%"); A("")
    A("[MeterSessReset]"); A("Meter=String"); A("MeasureName=MeasureSessReset"); A("X=236"); A("Y=48")
    A("StringAlign=Right"); A("FontFace=#Fonte#"); A("FontSize=8.5"); A("FontColor=#Dim#")
    A("AntiAlias=1"); A("Text=%1"); A("")
    A("[MeterSessTrilho]"); A("Meter=Shape")
    A("Shape=Rectangle 14,74,222,8,4 | Fill Color #Trilho# | StrokeWidth 0"); A("")
    A("[MeterSessBar]"); A("Meter=Bar"); A("MeasureName=ValSess")
    A("X=14"); A("Y=74"); A("W=222"); A("H=8"); A("BarColor=#Accent#")
    A("BarOrientation=Horizontal"); A("")
    A("[MeterSessCap]"); A("Meter=String"); A("X=14"); A("Y=86")
    A("FontFace=#Fonte#"); A("FontSize=8"); A("FontColor=#Dim#"); A("AntiAlias=1")
    A("Text=sessao de 5 horas"); A("")
    A("[MeterAviso]"); A("Meter=String"); A("X=14"); A("Y=86"); A("Hidden=1")
    A("FontFace=#Fonte#"); A("FontSize=8"); A("FontColor=207,92,74")
    A("AntiAlias=1"); A("Text=sem conexao com o painel local"); A("")

    A("[MeterWeekPct]"); A("Meter=String"); A("MeasureName=MeasureWeek"); A("X=14"); A("Y=108")
    A("FontFace=#Fonte#"); A("FontSize=13"); A("FontColor=#Ink#"); A("StringStyle=Bold")
    A("AntiAlias=1"); A("Text=%1% da semana"); A("")
    A("[MeterWeekReset]"); A("Meter=String"); A("MeasureName=MeasureWeekReset"); A("X=236"); A("Y=110")
    A("StringAlign=Right"); A("FontFace=#Fonte#"); A("FontSize=8"); A("FontColor=#Dim#")
    A("AntiAlias=1"); A("Text=%1"); A("")
    A("[MeterWeekTrilho]"); A("Meter=Shape")
    A("Shape=Rectangle 14,130,222,6,3 | Fill Color #Trilho# | StrokeWidth 0"); A("")
    A("[MeterWeekBar]"); A("Meter=Bar"); A("MeasureName=ValWeek")
    A("X=14"); A("Y=130"); A("W=222"); A("H=6"); A("BarColor=#AccentFraco#")
    A("BarOrientation=Horizontal"); A("")

    A("[MeterLinha]"); A("Meter=Shape")
    A("Shape=Rectangle 14,152,222,1 | Fill Color #Borda# | StrokeWidth 0"); A("")
    A("[MeterApiLbl]"); A("Meter=String"); A("X=14"); A("Y=160")
    A("FontFace=#Fonte#"); A("FontSize=7.5"); A("FontColor=#Dim#"); A("AntiAlias=1")
    A("Text=USO DA ASSINATURA, SE FOSSE API"); A("")
    base_y, alt, larg, passo, x0 = 206, 26, 11, 16, 14
    for i in range(1, 15):
        A(f"[MeterBar{i}]"); A("Meter=Bar"); A(f"MeasureName=ValD{i}")
        A(f"X={x0 + (i-1)*passo}"); A(f"Y={base_y - alt}"); A(f"W={larg}"); A(f"H={alt}")
        A("BarOrientation=Vertical")
        A(f"BarColor={'#Accent#' if i == 14 else '#AccentFraco#'}")
        A("SolidColor=255,255,255,14"); A("")
    A("[MeterApi]"); A("Meter=String")
    A("MeasureName=MeasureToday"); A("MeasureName2=MeasureW7"); A("X=14"); A("Y=210")
    A("FontFace=#Fonte#"); A("FontSize=8.5"); A("FontColor=#Ink#"); A("AntiAlias=1")
    A("Text=hoje %1      7 dias %2")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    os.makedirs(SKIN, exist_ok=True)
    destino = os.path.join(SKIN, "ClaudeSpend.ini")
    open(destino, "w", encoding="utf-8-sig", newline="\r\n").write(build())
    print(destino)
