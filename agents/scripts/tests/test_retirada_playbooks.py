"""Retirada dos playbooks de consulta (v1.12.0): PR A migrou as referências; PR B remove a pasta e as descrições."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

_spec = importlib.util.spec_from_file_location("verificar_config", ROOT / "manutencao/verificar-config.py")
_verificar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_verificar)

# Guias do lock ebc8683 e seções conferidas com acervo.py (ler --sumario), por guia.
SECOES_POR_GUIA = {
    "Backend e APIs.md": {
        "Camadas de referência (Java, Spring Boot)",
        "Padrão obrigatório de API",
        "Decisões de integração e falhas parciais",
        "Lista de revisão de backend",
    },
    "Desempenho - concorrencia dados e SQL.md": {
        "Concorrência e paralelismo",
        "Diagnóstico de consultas, transações e pool",
    },
    "Seguranca - fundamentos com condições.md": {"Verificar fronteiras em uma alteração"},
    "Qualidade - coesao arquitetura e testes.md": {
        "Escolher onde reduzir o custo de mudança",
        "Decidir pelo problema concreto",
    },
    "Automacao deterministica e qualidade.md": {"Onde cada verificação roda"},
    "Entrega e continuidade operacional.md": {
        "Falha durante a entrega",
        "Migração e reversão",
        "Ensaio de restauração",
    },
    "00 - Indice.md": set(),
}
# Citação: `Engenharia/Guias/<guia>` seguida, opcionalmente, de “seção “X”” ou “seções “X”, “Y” e “Z””.
CITACAO = re.compile(r"Engenharia/Guias/([^`\n]+?\.md)`?(?:,? seç(?:ão|ões) ((?:“[^”]+”(?:,? e |, )?)+))?")
HISTORICOS = (
    "docs/roadmap.md", "docs/guias/mapeamento-referencias.md", "CHANGELOG.md",
    "docs/adr/004",  # prosa atualizada no PR B
)
# PR B: as descrições da pasta saíram junto com ela; playbook-redes é anexo do Jarvis e fica.
ADIADOS_PR_B = ()
PROSA_PLAYBOOKS_REDES = ("agents/agentes/jarvis/", "agents/agentes/neo/", "agents/agentes/jarvis.md")
HISTORICOS_PREFIXO = ("docs/analises/", "docs/referencias/")
ANTIGAS = re.compile(
    r"playbooks/playbook-|~/\.agents/playbooks|"
    r"playbook-(backend|database|security|sre|coesao-acoplamento|documentacao)|"
    r"playbooks? (de |do )?(backend|banco|seguran\w*|SRE|document\w*)|"
    r"skills e playbooks|dos playbooks|playbooks de consulta|, playbooks e |\]\((\.\./)*playbooks/",
    re.IGNORECASE,
)


def markdown_ativo():
    for path in sorted(ROOT.rglob("*.md")):
        if ".git" in path.parts or ".contexto" in path.parts or ".puck" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(HISTORICOS_PREFIXO) or rel.startswith(HISTORICOS):
            continue
        if rel in ADIADOS_PR_B or rel.startswith(PROSA_PLAYBOOKS_REDES):
            continue
        if rel == "agents/AGENTS.md" or _verificar.is_active_markdown(path):
            yield rel, path


class RetiradaPlaybooksA(unittest.TestCase):
    def test_a1_nenhuma_referencia_ativa_aos_playbooks_de_consulta(self):
        achados = []
        for rel, path in markdown_ativo():
            for n, linha in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if ANTIGAS.search(linha):
                    achados.append(f"{rel}:{n}")
        diagrama = (ROOT / "manutencao/gerar-diagramas.py").read_text(encoding="utf-8")
        if re.search(r"playbooks", diagrama, re.IGNORECASE):
            achados.append("manutencao/gerar-diagramas.py")
        self.assertEqual(achados, [], "referências ativas a playbooks de consulta")

    def test_a2_citacoes_de_guia_usam_nomes_do_lock(self):
        arquivos = list((ROOT / "agents/skills").glob("*/SKILL.md")) + list((ROOT / "agents/agentes").rglob("*.md"))
        invalidos = []
        citadas = 0
        for path in arquivos:
            texto = path.read_text(encoding="utf-8")
            for guia, secoes in CITACAO.findall(texto):
                rel = path.relative_to(ROOT)
                if guia not in SECOES_POR_GUIA:
                    invalidos.append(f"{rel}: guia fora do lock: {guia}")
                    continue
                for secao in re.findall(r"“([^”]+)”", secoes):
                    citadas += 1
                    if secao not in SECOES_POR_GUIA[guia]:
                        invalidos.append(f"{rel}: seção “{secao}” não pertence a {guia}")
        self.assertEqual(invalidos, [])
        self.assertGreaterEqual(citadas, 10, "citações com seção esperadas nas skills e no Severino")
        for skill in ("padroes-backend", "performance-audit"):
            texto = (ROOT / f"agents/skills/{skill}/SKILL.md").read_text(encoding="utf-8")
            self.assertIn("Engenharia/Guias/", texto, f"{skill} deve citar os guias da base")
        self.assertIn("Engenharia/Guias/", (ROOT / "agents/agentes/severino.md").read_text(encoding="utf-8"))

    def test_a3_rules_absorve_a_taxonomia_documental(self):
        texto = (ROOT / "agents/rules.md").read_text(encoding="utf-8")
        self.assertIn("### Síntese documental opcional", texto)
        secao = texto.split("## Documentação por necessidade", 1)[1].split("\n## ", 1)[0]
        for categoria in ("Segurança", "Operação", "Referência"):
            self.assertRegex(secao, rf"(?m)^\| {categoria}")
        # Regras do playbook documental que precisam sobreviver à migração.
        for trecho in (
            "Prompt Spec", "Plano ou caso de teste formal separado", "Fonte de verdade por tipo",
            "**O quê:**", "**Como:**", "**Por quê:**", "**Pendências:**", "localizador estável",
            "aplicabilidade, custo e contraexemplo", "Fonte externa não cria regra local",
            "Fluência textual não compensa", "cadeia interna de pensamento", "Relatórios para pessoas",
        ):
            self.assertIn(trecho, secao)



class RetiradaPrBTest(unittest.TestCase):
    def test_b1_pasta_de_playbooks_removida(self):
        self.assertFalse((ROOT / "agents/playbooks").exists())

    def test_b2_instalador_remove_copia_instalada(self):
        instalador = (ROOT / "manutencao/instalar.sh").read_text(encoding="utf-8")
        self.assertIn('"$HOME/.agents/playbooks"', instalador)

    def test_b3_verificar_config_sem_prefixo_da_pasta(self):
        self.assertNotIn("agents/playbooks/", (ROOT / "manutencao/verificar-config.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
