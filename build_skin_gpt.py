#!/usr/bin/env python3
"""Gera a skin do Rainmeter do consumo do plano ChatGPT.

Mesma estrutura da skin do Claude, inclusive o padding de dois campos que o
WebParser exige. Diferencas: le /api/rainmeter-gpt, usa o verde da OpenAI e o
rodape conta chamadas em vez de dolar, porque o plano ChatGPT nao expoe preco
por token.
"""
import os

import build_skin  # reaproveita a deteccao da pasta de skins

BARRA = chr(92)

CHAVES = ["pad", "pad2", "sess", "sessreset", "week", "weekreset", "today", "w7", "stamp"]          + [f"d{i}" for i in range(1, 15)]
CAMPOS = ["Pad", "Pad2", "Sess", "SessReset", "Week", "WeekReset", "Today", "W7", "Stamp"]          + [f"D{i}" for i in range(1, 15)]
NUMERICOS = ["Sess", "Week"] + [f"D{i}" for i in range(1, 15)]
SKIN = os.path.join(build_skin.pasta_skins(), "GptSpend")


def build():
    regexp = (BARRA + "r?" + BARRA + "n").join(f"{k}=(.*)" for k in CHAVES)
    L = []
    A = L.append
    A("[Rainmeter]"); A("Update=1000"); A("AccurateText=1"); A("MouseActionCursor=1")
    A('LeftMouseUpAction=["http://127.0.0.1:8791/"]')
    A("MiddleMouseUpAction=[!Refresh]"); A("")
    A("[Metadata]"); A("Name=GPT Spend")
    A("Information=Consumo do plano ChatGPT, janela de 5 horas e semanal.")
    A("Version=1.0"); A("")
    A("[Variables]"); A("Fonte=Segoe UI")
    A("Accent=16,163,127"); A("AccentFraco=16,163,127,105")
    A("Dim=141,137,130"); A("Ink=240,238,230")
    A("Fundo=20,19,18,230"); A("Borda=62,58,53,255"); A("Trilho=255,255,255,22"); A("")
    A("[MeasureData]"); A("Measure=WebParser")
    A("URL=http://127.0.0.1:8791/api/rainmeter-gpt"); A("UpdateRate=10")
    A(f"RegExp=(?siU){regexp}")
    A("OnConnectErrorAction=[!ShowMeter MeterAviso][!HideMeter MeterSessCap][!UpdateMeter *][!Redraw]")
    A("FinishAction=[!HideMeter MeterAviso][!ShowMeter MeterSessCap][!UpdateMeter *][!Redraw]")
    A("")
    for i, nome in enumerate(CAMPOS, 1):
        A(f"[Measure{nome}]"); A("Measure=WebParser"); A("URL=[MeasureData]")
        A(f"StringIndex={i}"); A("")
    for nome in NUMERICOS:
        A(f"[Val{nome}]"); A("Measure=Calc"); A(f"Formula=[Measure{nome}]")
        A("DynamicVariables=1"); A("MinValue=0"); A("MaxValue=100"); A("")

    A("[MeterFundo]"); A("Meter=Shape")
    A("Shape=Rectangle 0,0,250,232,12 | Fill Color #Fundo# | StrokeWidth 1 | Stroke Color #Borda#"); A("")
    A("[MeterTitulo]"); A("Meter=String"); A("X=14"); A("Y=13")
    A("FontFace=#Fonte#"); A("FontSize=8.5"); A("FontColor=#Dim#"); A("StringStyle=Bold")
    A("AntiAlias=1"); A("Text=PLANO CHATGPT TEAM"); A("")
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
    A("Text=janela de 5 horas"); A("")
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
    A("Text=CHAMADAS POR DIA, ULTIMOS 14 DIAS"); A("")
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
    A("Text=hoje %1      %2")
    return chr(10).join(L) + chr(10)


if __name__ == "__main__":
    os.makedirs(SKIN, exist_ok=True)
    destino = os.path.join(SKIN, "GptSpend.ini")
    with open(destino, "w", encoding="utf-8-sig", newline=chr(13) + chr(10)) as f:
        f.write(build())
    print(destino)
