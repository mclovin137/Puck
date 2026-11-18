#!/usr/bin/env python3
"""Gera os diagramas do projeto em SVG (stdlib; sem rede).

Uso: python3 manutencao/gerar-diagramas.py [pasta-de-saida]   (padrão: docs/assets)

Gera: fluxo-versao.svg, agentes.svg, skills.svg, ci-cd.svg e escopo-projeto.svg. O mapa de
governança (governanca-agentes.svg) continua vindo de manutencao/gerar-governanca-svg.py.
Contagens de agentes e skills vêm do disco; os textos ficam aqui — atualize ao mudar papéis ou fluxos.
Não edite os SVG à mão.
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parents[1]
W = 1100
BG, CARD, CARD2 = "#0a1425", "#122541", "#0f1e36"
AZUL, VERDE, LARANJA, ROXO, VERMELHO = "#468fff", "#3fb68b", "#f0a33a", "#a27bff", "#ff6b6b"
TXT, SUB, TIT = "#f2f5fc", "#aebddd", "#61a1ff"
FONT = "Arial,Helvetica,sans-serif"


class Svg:
    def __init__(self, titulo: str, descricao: str):
        self.titulo, self.descricao, self.out = titulo, descricao, []

    def t(self, x, y, s, size=17, weight=400, fill=SUB, anchor="start", spacing=0):
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        self.out.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
                        f'fill="{fill}" text-anchor="{anchor}"{ls}>{escape(str(s))}</text>')

    def r(self, x, y, w, h, stroke=AZUL, fill=CARD, rx=14, sw=2):
        self.out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" stroke="{stroke}" '
                        f'fill="{fill}" stroke-width="{sw}"/>')

    def linha(self, x1, y1, x2, y2, cor=TIT, sw=2, seta=True, tracejada=False):
        dash = ' stroke-dasharray="6 5"' if tracejada else ""
        self.out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{cor}" stroke-width="{sw}"{dash}'
                        f'{" marker-end=" + chr(34) + "url(#ponta)" + chr(34) if seta else ""}/>')

    def secao(self, y, titulo, cor=TIT):
        self.t(55, y, titulo, 17, 700, cor)
        self.out.append(f'<line x1="55" y1="{y + 12}" x2="{W - 55}" y2="{y + 12}" stroke="{cor}" stroke-opacity="0.35"/>')

    def caixa(self, x, y, w, h, titulo, linhas=(), cor=AZUL, fundo=CARD2, tsize=18):
        self.r(x, y, w, h, cor, fundo)
        self.t(x + 16, y + 30, titulo, tsize, 700, TXT)
        for i, l in enumerate(linhas):
            self.t(x + 16, y + 56 + i * 22, l, 14)

    def cabecalho(self, sub: str) -> int:
        self.t(55, 48, "AGENTIC ENGINEERING", 18, 700, TIT, spacing=6)
        self.t(55, 104, self.titulo, 40, 700, "#f0f5fe")
        self.t(55, 140, sub, 19)
        return 185

    def salvar(self, caminho: Path, altura: int):
        defs = ('<defs><marker id="ponta" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">'
                f'<path d="M0,0 L10,4 L0,8 z" fill="{TIT}"/></marker></defs>')
        cab = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{altura}" viewBox="0 0 {W} {altura}" '
               f'role="img" aria-labelledby="title desc">\n<title id="title">{escape(self.titulo)}</title>\n'
               f'<desc id="desc">{escape(self.descricao)}</desc>\n{defs}\n<rect width="{W}" height="{altura}" fill="{BG}"/>')
        caminho.write_text(cab + "\n" + "\n".join(self.out) + "\n</svg>\n", encoding="utf-8")


def contar(padrao: str) -> int:
    return len(list(RAIZ.glob(padrao)))


# ---------------------------------------------------------------- fluxo por versão
def fluxo_versao(saida: Path):
    s = Svg("Fluxo por versão", "Roadmap com versões de até 10 tasks; PRs de até 30 arquivos para dev com CI rápida; "
            "PR de promoção dev para main com CI completa, revisão humana e dos agentes; publicação autorizada.")
    y = s.cabecalho("Testes em todo PR · revisão pesada só na promoção dev → main")
    s.secao(y, "ROADMAP → VERSÃO (SPRINT SEM DATA)")
    s.caixa(55, y + 28, 480, 112, "Roadmap = lista de versões", [
        "Cada versão: até 10 tasks pequenas e coesas", "Aceite, dependências, testes e decisões de arquitetura",
        "Planejamento por agentes especializados"], AZUL)
    s.caixa(565, y + 28, 480, 112, "Planejamento (uma vez por versão)", [
        "Sherlock: escopo e aceite  ·  Yoda: arquitetura", "Zima Blue: padrão visual  ·  Tyrion: comunicação e C4",
        "Ideia ampla: perguntas abertas, prontidão, lentes (≤ 3)"], ROXO)
    y2 = y + 175
    s.secao(y2, "IMPLEMENTAÇÃO → DEV (CADA PR: ATÉ 30 ARQUIVOS)")
    larg = 235
    passos = [("Task", ["Pequena, com critério", "e teste correspondente"], AZUL),
              ("Implementar", ["Severino ou sessão", "principal, TDD quando cabe"], VERDE),
              ("PR → dev", ["CI rápida: testes,", "segredos, ≤ 30 arquivos"], LARANJA),
              ("Merge em dev", ["Task concluída;", "roadmap atualizado"], VERDE)]
    for i, (tit, ls, cor) in enumerate(passos):
        x = 55 + i * (larg + 17)
        s.caixa(x, y2 + 28, larg, 104, tit, ls, cor)
        if i < 3:
            s.linha(x + larg + 1, y2 + 80, x + larg + 16, y2 + 80)
    s.t(75, y2 + 158, "Exceção de segurança: PR que toca autorização, segredos, hooks, permissões, CI ou migração destrutiva ganha rodada curta do Neo. Sessão longa (≥200 respostas): handoff e sessão nova.", 14, 400, VERMELHO)
    y3 = y2 + 195
    s.secao(y3, "PROMOÇÃO DEV → MAIN (UMA VEZ POR VERSÃO)")
    s.caixa(55, y3 + 28, 335, 128, "CI completa", ["code · security · test · architecture", "gate fail-closed; depois revisão humana", "pentest pela label (dono)"], LARANJA)
    s.caixa(410, y3 + 28, 335, 128, "Revisão especializada", ["Após revisão humana: revisão + QA", "Especialistas conforme a superfície", "Máx. 2 rodadas; a 2ª só no delta"], VERMELHO)
    s.caixa(765, y3 + 28, 280, 128, "Versão", ["Merge main: autorização explícita", "Tag após merge e CI verde", "Release/deploy: autorização própria"], VERDE)
    s.linha(391, y3 + 92, 409, y3 + 92); s.linha(746, y3 + 92, 764, y3 + 92)
    s.secao(y3 + 195, "REGRAS QUE MANTÊM O FLUXO LEVE")
    for i, l in enumerate(["Validação mecânica é da CI; o revisor lê o relatório e não reexecuta.",
                           "Achado baixo não reabre rodada: vira pendência da próxima versão.",
                           "Achado: contestar, escalar, corrigir ou descartar; revisor que não rodou é \"não executado\", nunca \"sem achados\".",
                           "Meta: até 30–40% do esforço em planejamento e revisão (métrica semanal do fluxo e do Spock).",
                           "Segurança, testes críticos e estabilidade não entram no corte de custo."]):
        s.t(75, y3 + 238 + i * 26, "• " + l, 15)
    s.salvar(saida / "fluxo-versao.svg", y3 + 386)


# ---------------------------------------------------------------- agentes
def agentes(saida: Path):
    n = contar("agents/agentes/*.md") - 1  # sem README
    s = Svg("Agentes", f"{n} papéis agrupados por fase do fluxo: planejar, analisar, implementar, validar e observar; "
            "modelos e esforço por cliente.")
    y = s.cabecalho(f"{n} papéis · um por vez · acionados por gatilho, sem trio universal")
    s.caixa(250, y, 600, 84, "Oráculo · sessão principal", ["Classifica o risco, decide quem entra e conduz a entrega"], AZUL, CARD, 22)
    fases = [
        ("PLANEJAR", ROXO, [("Sherlock", "problema, escopo e aceite", "Sonnet · Sol"),
                            ("Yoda", "arquitetura, ADRs, fronteiras", "Opus · Sol"),
                            ("Zima Blue", "UX/UI, padrão visual, Figma", "Sonnet · Sol"),
                            ("Tyrion", "comunicação, docs e C4", "Sonnet · Sol")]),
        ("IMPLEMENTAR", VERDE, [("Severino", "código, testes e docs afetadas", "Sonnet · Luna"),
                                ("Jarvis", "pipeline, deploy, recuperação", "Sonnet · Sol")]),
        ("VALIDAR A VERSÃO", VERMELHO, [("Neo", "segurança, superfície, triagem", "Opus · Sol · high"),
                                        ("Mr. Robot", "pentest pela tela e ZAP", "Opus · Sol"),
                                        ("Patrick Jane", "estratégia de testes e QA", "Sonnet · Sol")]),
        ("ANALISAR", AZUL, [("McQueen", "CPU, memória, I/O, concorrência", "Sonnet · Sol"),
                             ("Atlas", "SQL/NoSQL, consultas e transações", "Sonnet · Sol"),
                             ("Hórus", "logs, métricas, traces, SLI/SLO", "Sonnet · Sol"),
                             ("Spock", "tokens por agente e atividade", "Haiku · Luna")]),
    ]
    yy = y + 120
    for nome, cor, itens in fases:
        s.secao(yy, nome, cor)
        cw = 238
        for i, (ag, desc, mod) in enumerate(itens):
            col, lin = i % 4, i // 4
            x, ty = 55 + col * (cw + 12), yy + 30 + lin * 100
            s.r(x, ty, cw, 88, cor, CARD2)
            s.t(x + 14, ty + 28, ag, 18, 700, TXT)
            s.t(x + 14, ty + 52, desc, 13)
            s.t(x + 14, ty + 74, mod, 13, 700, cor)
        yy += 30 + ((len(itens) + 3) // 4) * 100 + 28
    s.secao(yy, "LEGENDA E REGRAS", TIT)
    for i, l in enumerate(["Modelos: Claude · Codex (esforço low/medium; Neo em high por segurança).",
                           "Sessão principal no Claude usa Sonnet; /model opus em mudança crítica.",
                           "Neo ↔ Mr. Robot: Neo mapeia e faz a triagem; Mr. Robot testa; o dono aciona o pentest.",
                           "Quadro de contexto da tarefa (.contexto/): subagentes leem o quadro, não reexplicam."]):
        s.t(75, yy + 42 + i * 26, "• " + l, 15)
    s.salvar(saida / "agentes.svg", yy + 160)


# ---------------------------------------------------------------- skills
GRUPOS = [
    ("Entender e decidir", AZUL, ["refinar-tarefa", "mapear-codebase", "iss-audit", "grilling", "deep-research", "explorar-ideia", "contexto-tarefa"]),
    ("Documentar", ROXO, ["documentar-projeto", "gerar-prd", "gerar-hld", "gerar-adr", "humanizer"]),
    ("Construir", VERDE, ["padroes-backend", "tdd-workflow", "criar-migration", "e2e-testing", "agent-browser", "padrao-visual", "planejar-implementacao", "depurar-sistematicamente"]),
    ("Validar e entregar", LARANJA, ["planejar-testes", "entregar-tarefa", "fechar-versao", "pr-audit", "security-audit", "performance-audit", "diagnosticar-ci", "loop-engineering", "receber-revisao", "verificar-antes-de-concluir"]),
    ("Segurança ofensiva", VERMELHO, ["pentest"]),
    ("Projeto e memória", TIT, ["adequar-projeto", "ai-memory-retrieval", "ai-memory-handoff", "ai-memory-durable-pages", "paralelizar-agentes", "escrever-skills"]),
]


def skills(saida: Path):
    todas = sorted({p.parent.name for p in RAIZ.glob("agents/skills/*/SKILL.md")} |
                   {p.parent.name for p in RAIZ.glob("agents/plugins/fluxo/skills/*/SKILL.md")})
    plugin = {p.parent.name for p in RAIZ.glob("agents/plugins/fluxo/skills/*/SKILL.md")}
    s = Svg("Skills", f"{len(todas)} skills agrupadas por objetivo; carregadas sob demanda.")
    y = s.cabecalho(f"{len(todas)} skills · só a descrição fica no contexto · o corpo carrega sob demanda")
    classificadas = {n for _, _, ns in GRUPOS for n in ns}
    grupos = [(t, c, [n for n in ns if n in todas]) for t, c, ns in GRUPOS]
    outras = [n for n in todas if n not in classificadas]
    if outras:
        grupos.append(("Outras", SUB, outras))
    yy = y
    for tit, cor, nomes in grupos:
        if not nomes:
            continue
        s.secao(yy, f"{tit.upper()} · {len(nomes)}", cor)
        x, ty = 55, yy + 30
        for nome in nomes:
            rotulo = nome + (" ⚙" if nome in plugin else "")
            larg = 14 + 8.6 * len(rotulo) + 14
            if x + larg > W - 55:
                x, ty = 55, ty + 46
            s.r(x, ty, larg, 36, cor, CARD2, rx=18, sw=1.5)
            s.t(x + larg / 2, ty + 24, rotulo, 14, 700, TXT, "middle")
            x += larg + 10
        yy = ty + 36 + 34
    s.t(55, yy + 6, "⚙ = plugin fluxo@pessoal  ·  pentest e fechar-versao: invocação explícita ou ao concluir a versão", 14, 400, TIT)
    s.secao(yy + 40, "COMO AS SKILLS AJUDAM OS SUBAGENTES", TIT)
    for i, l in enumerate(["Briefing curto aponta para o quadro da tarefa (.contexto/<id>.md) em vez de repetir contexto.",
                           "paralelizar-agentes: tarefas independentes em paralelo, até 3, sem disputar arquivos.",
                           "ai-memory-*: handoff e memória durável entre sessões e entre Claude e Codex.",
                           "mapear-codebase: mapa curto do projeto reutilizado em vez de reexplorar.",
                           "Ficha de delegação: tarefa, agente, skill, nível, aceite e orçamento; fechamento registra retrabalho e tokens."]):
        s.t(75, yy + 82 + i * 26, "• " + l, 15)
    s.salvar(saida / "skills.svg", yy + 226)


# ---------------------------------------------------------------- ci/cd
def ci_cd(saida: Path):
    s = Svg("CI/CD", "Pipelines: CI rápida em PR para dev; CI completa e revisão na promoção para main; pentest sob demanda; "
            "auditoria diária de dependências; métricas semanais; sincronização por PR.")
    y = s.cabecalho("Rápido nos PRs de dev · completo na promoção para main")
    s.secao(y, "PIPELINES DO DIA A DIA")
    s.caixa(55, y + 28, 325, 190, "PR → dev · ci-rapida", ["Testes automatizados do projeto", "Varredura de segredos (gitleaks)",
            "Sintaxe e limite de 30 arquivos", "Sem agentes de revisão", "Merge só com tudo verde"], LARANJA)
    s.caixa(397, y + 28, 325, 190, "PR dev → main · ci completa", ["code-review · security-review", "test-review · architecture-review",
            "gate fail-closed (falha, cancelamento", "ou ausência bloqueiam)", "+ revisão por agentes (fechar-versao)"], VERMELHO)
    s.caixa(739, y + 28, 306, 190, "Release · main", ["Merge autorizado pelo dono", "Tag vX.Y.Z automática (CHANGELOG)", "Notas curtas e riscos reais", "Deploy conforme o projeto", "Só tags revisadas são consumidas"], VERDE)
    s.linha(381, y + 123, 396, y + 123); s.linha(723, y + 123, 738, y + 123)
    y2 = y + 255
    s.secao(y2, "ROTINAS AGENDADAS E SOB DEMANDA")
    s.caixa(55, y2 + 28, 325, 160, "Dependências · diária", ["Audita libs e Actions (sem LLM)", "PR de atualização → dev", "Crítica: PR também → main", "Atualiza docs/lib.md"], AZUL)
    s.caixa(397, y2 + 28, 325, 160, "Pentest · sob demanda", ["Disparo manual ou label do dono", "Ambiente efêmero + seed", "Playwright pela tela + ZAP", "Gate com a triagem do Neo"], VERMELHO)
    s.caixa(739, y2 + 28, 306, 160, "Métricas · semanal", ["Horas até o merge", "Commits após a abertura", "Falhas de CI", "Participação de documentação"], VERDE)
    y3 = y2 + 225
    s.secao(y3, "CONFIGURAÇÃO DE IA (ESTE REPOSITÓRIO)")
    s.caixa(55, y3 + 28, 490, 140, "Sincronização · diária", ["Exporta a máquina numa worktree", "gitleaks com a config de origin/main", "Abre PR; nunca envia para main", "Nada do repositório é executado sozinho"], ROXO)
    s.caixa(555, y3 + 28, 490, 140, "Spock · segunda-feira 00:00", ["Tokens por agente, skill e atividade", "Metas: ≤ 6 turnos sem escrita/arquivo", "e ≤ 120k de contexto médio por resposta", "PR de achados; sem merge automático"], AZUL)
    s.t(55, y3 + 200, "Todos os workflows: permissions mínimas · ações por SHA imutável · persist-credentials false · sem LLM nos checks.", 14, 700, TIT)
    s.salvar(saida / "ci-cd.svg", y3 + 235)


# ---------------------------------------------------------------- escopo
def escopo(saida: Path):
    s = Svg("Escopo do projeto", "O puck instala agentes, skills, hooks e regras no Claude Code e no Codex e "
            "entrega um template para projetos novos.")
    y = s.cabecalho("Um template de IA para vários agentes · instala na máquina · adequa projetos")
    s.secao(y, "DO REPOSITÓRIO PARA A MÁQUINA E PARA OS PROJETOS")
    s.caixa(55, y + 28, 300, 230, "Repositório puck", ["agents/  → ~/.agents", "  agentes · skills · hooks", "  scripts · playbooks", "  templates (ci, docs, design…)",
            "clientes/  → ~/.claude e ~/.codex", "manutencao/  instalar · exportar", "docs/  regras e guias"], AZUL)
    s.linha(357, y + 143, 398, y + 143)
    s.caixa(400, y + 28, 300, 230, "Máquina do dono", ["~/.agents  fonte única", "~/.claude  adaptadores e hooks", "~/.codex  adaptadores e hooks", "~/.local/lib/puck  rotinas",
            "ai-memory  memória compartilhada", "Rotinas rodam das cópias", "instaladas, nunca do repo"], VERDE)
    s.linha(702, y + 143, 743, y + 143)
    s.caixa(745, y + 28, 300, 230, "Projeto novo ou existente", ["aplicar-template-projeto.py", "AGENTS.md · CLAUDE.md", ".claude/ · .codex/ · .agents/", "docs/ rules · lib · verificacao · roadmap",
            "CI: rápida · completa · métricas", "Dependências · pentest · design", "Nunca sobrescreve arquivos"], LARANJA)
    y2 = y + 295
    s.secao(y2, "O QUE O TEMPLATE ENTREGA")
    itens = [("Prioridades", "segurança > desempenho > qualidade > tempo", VERMELHO),
             ("Fluxo por versão", "roadmap · dev · promoção para main", LARANJA),
             ("Agentes e skills", "um canônico para Claude e Codex", AZUL),
             ("Memória e contexto", "ai-memory + quadro .contexto/", VERDE),
             ("CI/CD pronto", "rápida, completa, pentest, dependências", LARANJA),
             ("Padrão visual", "5 temas, componentes e animações", ROXO)]
    for i, (tit, desc, cor) in enumerate(itens):
        x, ty = 55 + (i % 3) * 331, y2 + 30 + (i // 3) * 96
        s.r(x, ty, 315, 82, cor, CARD2)
        s.t(x + 16, ty + 32, tit, 18, 700, TXT)
        s.t(x + 16, ty + 58, desc, 14)
    y3 = y2 + 245
    s.secao(y3, "NÚMEROS ATUAIS (LIDOS DO DISCO)")
    s.t(75, y3 + 40, f"{contar('agents/agentes/*.md') - 1} papéis de agente  ·  "
        f"{contar('agents/skills/*/SKILL.md') + contar('agents/plugins/fluxo/skills/*/SKILL.md')} skills  ·  "
        f"{contar('agents/hooks/*.sh')} hooks próprios  ·  {contar('.github/workflows/*.yml')} workflows neste repositório", 16, 700, TXT)
    s.salvar(saida / "escopo-projeto.svg", y3 + 80)


def main() -> int:
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "docs/assets"
    saida.mkdir(parents=True, exist_ok=True)
    for f in (fluxo_versao, agentes, skills, ci_cd, escopo):
        f(saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
