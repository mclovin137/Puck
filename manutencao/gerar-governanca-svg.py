#!/usr/bin/env python3
"""Gera o mapa visual da governança (docs/assets/governanca-agentes.svg).

Uso: python3 manutencao/gerar-governanca-svg.py docs/assets/governanca-agentes.svg
Atualize os textos aqui quando papéis, prioridades ou fluxos mudarem; não edite o SVG à mão.
"""
from __future__ import annotations

import sys
from xml.sax.saxutils import escape

W = 1100
BG, CARD, CARD2 = "#0a1425", "#122541", "#0f1e36"
AZUL, VERDE, LARANJA, ROXO, VERMELHO = "#468fff", "#3fb68b", "#f0a33a", "#a27bff", "#ff6b6b"
TXT, SUB, TIT = "#f2f5fc", "#aebddd", "#61a1ff"
FONT = "Arial,Helvetica,sans-serif"
out: list[str] = []


def t(x, y, s, size=19, weight=400, fill=SUB, anchor="start", spacing=0):
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
               f'fill="{fill}" text-anchor="{anchor}"{ls}>{escape(s)}</text>')


def r(x, y, w, h, stroke=AZUL, fill=CARD, rx=14, sw=2):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" stroke="{stroke}" fill="{fill}" stroke-width="{sw}"/>')


def secao(y, titulo, cor=TIT):
    t(55, y, titulo, 17, 700, cor)
    out.append(f'<line x1="55" y1="{y + 12}" x2="{W - 55}" y2="{y + 12}" stroke="{cor}" stroke-opacity="0.35"/>')


def seta(x, y):
    t(x, y, "›", 30, 700, TIT, "middle")


y = 48
t(55, y, "AGENTIC ENGINEERING", 18, 700, TIT, spacing=6)
t(55, y + 60, "Minha governança de IA", 46, 700, "#f0f5fe")
t(55, y + 100, "11 papéis · especialistas por gatilho · Claude Code + Codex", 21)

# Prioridades
y = 190
secao(y, "PRIORIDADES — EM CONFLITO, VENCE A ANTERIOR", VERMELHO)
prios = [("1", "Segurança", "segredos · autorização · dados · supply chain", VERMELHO),
         ("2", "Desempenho", "software entregue · tokens e contexto dos agentes", LARANJA),
         ("3", "Qualidade de código", "correção · testes pertinentes · arquitetura", VERDE),
         ("4", "Tempo de desenvolvimento", "prazo e conveniência", AZUL)]
bw = (W - 110 - 16) / 2
for i, (n, nome, desc, cor) in enumerate(prios):
    x, yy = 55 + (i % 2) * (bw + 16), y + 30 + (i // 2) * 90
    r(x, yy, bw, 78, cor, CARD)
    t(x + 22, yy + 46, n, 30, 700, cor)
    t(x + 56, yy + 34, nome, 20, 700, TXT)
    t(x + 56, yy + 60, desc, 15)

# Oráculo
y = 420
r(225, y, 650, 112, AZUL, CARD)
t(550, y + 41, "Oráculo · sessão principal", 29, 700, TXT, "middle")
t(550, y + 71, "Classifica o risco (leve · normal · crítica), implementa ou delega", 18, 400, SUB, "middle")
t(550, y + 96, "Sonnet por padrão · Opus via /model em mudança crítica", 16, 400, SUB, "middle")

# Papéis
y = 570
secao(y, "PAPÉIS ACIONADOS CONFORME A NECESSIDADE")
papeis = [("Yoda", "Arquitetura", "ADRs · fronteiras · revisão", AZUL),
          ("Severino", "Implementação", "código · testes · documentação", VERDE),
          ("Patrick Jane", "Qualidade", "estratégia · evidências · QA", VERDE),
          ("Neo", "Segurança e investigação", "revisão · mapa de superfície · triagem", VERMELHO),
          ("Mr. Robot", "Pentest", "CI/CD de pentest · testes pela tela", VERMELHO),
          ("Jarvis", "SRE / DevOps", "liberação · recuperação · operação", LARANJA),
          ("Leonardo da Vinci", "Diagramas C4", "várias fontes verificáveis", ROXO),
          ("Sherlock", "Produto", "problema · escopo · aceite", ROXO),
          ("Zima Blue", "Interface e design", "UX/UI · Figma · acessibilidade", ROXO),
          ("Ultron", "Analista de IA", "tokens por atividade · melhorias", AZUL)]
cw, ch, gap = (W - 110 - 2 * 18) / 3, 104, 16
for i, (nome, papel, desc, cor) in enumerate(papeis):
    col, lin = i % 3, i // 3
    x, yy = 55 + col * (cw + 18), y + 32 + lin * (ch + gap)
    r(x, yy, cw, ch, cor, CARD2)
    t(x + 18, yy + 34, nome, 21, 700, TXT)
    t(x + 18, yy + 60, papel, 16, 700, cor)
    t(x + 18, yy + 86, desc, 15)
# Nota Neo ↔ Mr. Robot no espaço livre da última linha
x, yy = 55 + 1 * (cw + 18), y + 32 + 3 * (ch + gap)
r(x, yy, 2 * cw + 18, ch, VERMELHO, BG, sw=1)
t(x + 18, yy + 36, "Neo ↔ Mr. Robot", 19, 700, TXT)
t(x + 18, yy + 62, "Neo mapeia a superfície e as hipóteses → Mr. Robot testa →", 15)
t(x + 18, yy + 84, "Neo faz a triagem independente; acionamento sempre do dono", 15)

# Fluxo
y = 1130
secao(y, "FLUXO POR VERSÃO · ROADMAP → DEV → MAIN → TAG")
passos = ["Planejar versão", "PRs → dev", "PR dev → main", "Tag revisada"]
pw = 200
for i, p in enumerate(passos):
    x = 55 + i * (pw + 63.3)
    r(x, y + 32, pw, 58, AZUL, CARD)
    t(x + pw / 2, y + 68, p, 18, 700, TXT, "middle")
    if i < 3:
        seta(x + pw + 31.6, y + 72)
for i, (nivel, txt, cor) in enumerate([
        ("PR → dev", "CI rápida: testes, segredos, ≤ 30 arquivos; segurança = rodada curta do Neo", VERDE),
        ("dev → main", "CI completa + uma rodada de revisão e QA do bloco (Neo, Mr. Robot, Jarvis)", LARANJA),
        ("Limite", "versão = até 10 tasks · máx. 2 rodadas (a 2ª só no delta) · meta ≤ 30–40% em plano + revisão", VERMELHO),
        ("Revisão", "contexto limpo no design · contestar/escalar/corrigir/descartar · não rodou = não executado", AZUL)]):
    t(75, y + 128 + i * 28, f"{nivel}:", 17, 700, cor)
    t(205, y + 128 + i * 28, txt, 17)
t(75, y + 246, "Esforço: low/medium (teto medium) · exceção: Neo em high por segurança", 16, 400, TIT)

# Pentest
y = 1400
secao(y, "PENTEST SOB DEMANDA · MR. ROBOT", VERMELHO)
etapas = ["Preflight", "Gates", "Ambiente", "Tela", "ZAP", "Triagem", "Teardown"]
ew = (W - 110 - 6 * 12) / 7
for i, e in enumerate(etapas):
    x = 55 + i * (ew + 12)
    r(x, y + 32, ew, 54, VERMELHO, CARD2, rx=10)
    t(x + ew / 2, y + 65, e, 13, 700, TXT, "middle")
for i, linha in enumerate([
        "Gates: segredos e dependências · Ambiente: efêmero + seed · Tela: Playwright · ZAP: plano com limites",
        "Só por disparo manual ou label pentest do dono · testes idempotentes e autônomos · ambiente efêmero",
        "Guardrails (escopo, plano ZAP, gate) vêm da base · alvos só locais · aceites com validade ≤ 90 dias",
        "Hook bloqueia agentes de autorizar o próprio pentest (label, workflow, vars/secrets) — melhor esforço"]):
    t(75, y + 122 + i * 26, linha, 15)

# Ultron
y = 1660
secao(y, "ULTRON · ROTINA SEMANAL")
for i, linha in enumerate([
        "Segunda-feira · 00:00 · America/Sao_Paulo · roda da cópia instalada",
        "Tokens por agente, skill e atividade: código · teste · documentação · configuração · sem escrita",
        "Metas de contexto: ≤ 6 turnos sem escrita por arquivo · ≤ 120k de contexto médio por resposta",
        "Método e lacunas explícitos · logs sanitizados · PR com achados, sem merge automático"]):
    t(75, y + 42 + i * 28, linha, 16)

# Contexto e controles
y = 1840
secao(y, "CONTEXTO E CONTROLES")
cards = [("Economia de contexto", ["• Leituras em paralelo, por trecho", "• Sessão por bloco + handoff", "• Saída longa em arquivo"], AZUL),
         ("Segurança preservada", ["• Gitleaks antes do push", "• Memória: escrita pede confirmação", "• Merge e custo só com autorização"], VERMELHO),
         ("Evidência e qualidade", ["• Testes proporcionais ao efeito", "• Reuso de prova pelo SHA", "• Assertividade com amostra"], VERDE),
         ("Claude Code + Codex", ["• Definição canônica única", "• ai-memory fixado e compartilhado", "• Skills sob demanda"], ROXO)]
cw2 = (W - 110 - 16) / 2
for i, (tit, itens, cor) in enumerate(cards):
    x, yy = 55 + (i % 2) * (cw2 + 16), y + 32 + (i // 2) * 150
    r(x, yy, cw2, 134, cor, CARD2)
    t(x + 20, yy + 36, tit, 19, 700, TXT)
    for j, it in enumerate(itens):
        t(x + 20, yy + 66 + j * 24, it, 15)

# Sincronização
y = 2195
secao(y, "SINCRONIZAÇÃO LOCAL ↔ GIT")
for i, linha in enumerate([
        "Máquina → Git: exportar numa worktree → gitleaks (config de origin/main) → branch sync/<host> → PR",
        "Git → máquina: só fetch e aviso · git pull --ff-only + manutencao/instalar.sh são manuais",
        "Nada do repositório é executado automaticamente: rotinas rodam das cópias instaladas"]):
    t(75, y + 42 + i * 28, linha, 16)

# CI
y = 2340
secao(y, "REVISÕES DETERMINÍSTICAS NA CI")
t(75, y + 42, "PR → dev: CI rápida (testes) · PR dev → main: Código · Segurança · Testes · Arquitetura → gate", 16)
t(75, y + 70, "Padrões por projeto: docs/rules.md · lib.md · verificacao.md · roadmap.md · templates em agents/templates/", 16)
t(75, y + 108, "Regras canônicas em agents/rules.md · PR propõe; revisão e autorização governam a entrega.", 16, 700, TIT)

H = y + 140
cabeca = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
          f'aria-labelledby="title desc">\n<title id="title">Governança de IA do puck</title>\n'
          f'<desc id="desc">Prioridades segurança, desempenho, qualidade e tempo; Oráculo e dez especialistas acionados por '
          f'gatilho, incluindo Neo e Mr. Robot no pentest sob demanda; fluxo proporcional ao risco; Ultron semanal; '
          f'sincronização por PR sem execução automática.</desc>\n<rect width="{W}" height="{H}" fill="{BG}"/>')
open(sys.argv[1], "w", encoding="utf-8").write(cabeca + "\n" + "\n".join(out) + "\n</svg>\n")
