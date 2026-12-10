"""Retirada dos playbooks de consulta (v1.12.0, PR A): referências migradas para os guias da Base do Puck."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

_spec = importlib.util.spec_from_file_location("verificar_config", ROOT / "manutencao/verificar-config.py")
_verificar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_verificar)

GUIAS_DO_LOCK = {
    "Backend e APIs.md",
    "Desempenho - concorrencia dados e SQL.md",
    "Seguranca - fundamentos com condições.md",
    "Qualidade - coesao arquitetura e testes.md",
    "Automacao deterministica e qualidade.md",
    "Entrega e continuidade operacional.md",
    "00 - Indice.md",
}
# Seções conferidas com acervo.py no lock ebc8683 (ler --sumario).
SECOES_CONFERIDAS = {
    "Camadas de referência (Java, Spring Boot)",
    "Padrão obrigatório de API",
    "Decisões de integração e falhas parciais",
    "Diagnóstico de consultas, transações e pool",
    "Verificar fronteiras em uma alteração",
    "Escolher onde reduzir o custo de mudança",
    "Decidir pelo problema concreto",
    "Lista de revisão de backend",
    "Onde cada verificação roda",
    "Falha durante a entrega",
    "Migração e reversão",
    "Ensaio de restauração",
}
HISTORICOS = (
    "docs/roadmap.md", "docs/guias/mapeamento-referencias.md", "CHANGELOG.md",
    "docs/adr/004",  # prosa atualizada no PR B
)
# Descrições da pasta playbooks/ saem no PR B, junto com a pasta; playbook-redes é anexo do Jarvis e fica.
ADIADOS_PR_B = ("README.md", "agents/README.md", "docs/guias/instalacao-e-sincronizacao.md", "docs/guias/README.md")
PROSA_PLAYBOOKS_REDES = ("agents/agentes/jarvis/", "agents/agentes/neo/", "agents/agentes/jarvis.md")
HISTORICOS_PREFIXO = ("docs/analises/", "docs/referencias/", "agents/playbooks/")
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
        for path in arquivos:
            texto = path.read_text(encoding="utf-8")
            for nome in re.findall(r"Engenharia/Guias/([^`\n]+?\.md)", texto):
                if nome not in GUIAS_DO_LOCK:
                    invalidos.append(f"{path.relative_to(ROOT)}: {nome}")
            for secao in re.findall(r"seção “([^”]+)”", texto):
                if secao not in SECOES_CONFERIDAS:
                    invalidos.append(f"{path.relative_to(ROOT)}: seção {secao}")
        self.assertEqual(invalidos, [])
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


if __name__ == "__main__":
    unittest.main()
