"""Retirada dos playbooks de consulta (v1.12.0): PR A migrou as referências; PR B remove a pasta e as descrições."""
import importlib.util
import os
import re
import subprocess
import tempfile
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
        if rel in ("agents/AGENTS.md", "agents/README.md") or _verificar.is_active_markdown(path):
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



GERENCIADOS = (
    "README.md", "playbook-backend.md", "playbook-coesao-acoplamento.md", "playbook-database.md",
    "playbook-documentacao.md", "playbook-security.md", "playbook-sre.md",
)
MARCA_INICIO = "# >>> retirada-playbooks"
MARCA_FIM = "# <<< retirada-playbooks"


def bloco_retirada():
    """Extrai do instalar.sh o bloco entre as marcas; falha com mensagem clara se não houver exatamente um."""
    linhas = (ROOT / "manutencao/instalar.sh").read_text(encoding="utf-8").splitlines()
    inicios = [i for i, l in enumerate(linhas) if l.strip() == MARCA_INICIO]
    fins = [i for i, l in enumerate(linhas) if l.strip() == MARCA_FIM]
    if len(inicios) != 1 or len(fins) != 1 or inicios[0] >= fins[0]:
        raise AssertionError(
            f"manutencao/instalar.sh deve ter exatamente um bloco '{MARCA_INICIO}' ... '{MARCA_FIM}' "
            f"(encontrados: {len(inicios)} inícios, {len(fins)} fins)"
        )
    return "\n".join(linhas[inicios[0] + 1:fins[0]])


class RetiradaPrBTest(unittest.TestCase):
    def test_b1_pasta_de_playbooks_removida(self):
        self.assertFalse(os.path.lexists(ROOT / "agents/playbooks"))

    def test_b2_bloco_existe_uma_vez_e_sem_rm_rf(self):
        bloco = bloco_retirada()
        self.assertNotIn("rm -rf", bloco)
        self.assertNotRegex(bloco, r"rm\s+-[a-zA-Z]*r[a-zA-Z]*f|rm\s+-[a-zA-Z]*f[a-zA-Z]*r")

    def _rodar(self, home):
        bloco = bloco_retirada()
        script = "set -euo pipefail\n" + bloco
        ultimo = None
        for _ in range(2):
            ultimo = subprocess.run(
                ["bash", "-c", script], env={"HOME": str(home), "PATH": os.environ["PATH"]},
                capture_output=True, text=True,
            )
            self.assertEqual(ultimo.returncode, 0, ultimo.stderr)
        return ultimo

    def _home(self, extras=(), gerenciados=GERENCIADOS, criar_pasta=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        pasta = home / ".agents/playbooks"
        if criar_pasta:
            pasta.mkdir(parents=True)
            for nome in (*gerenciados, *extras):
                (pasta / nome).write_text("x\n", encoding="utf-8")
        return home, pasta

    def test_b2a_so_gerenciados_somem_com_a_pasta(self):
        home, pasta = self._home()
        self._rodar(home)
        self.assertFalse(pasta.exists())

    def test_b2b_arquivo_do_operador_preserva_pasta(self):
        home, pasta = self._home(extras=("meu.md",))
        self._rodar(home)
        self.assertEqual(sorted(p.name for p in pasta.iterdir()), ["meu.md"])

    def test_b2c_pasta_ausente_codigo_zero(self):
        home, pasta = self._home(criar_pasta=False)
        self._rodar(home)
        self.assertFalse(pasta.exists())

    def test_b2d_playbook_redes_do_jarvis_intacto(self):
        home, pasta = self._home()
        redes = home / ".agents/agentes/jarvis/playbook-redes.md"
        redes.parent.mkdir(parents=True)
        redes.write_text("redes\n", encoding="utf-8")
        self._rodar(home)
        self.assertEqual(redes.read_text(encoding="utf-8"), "redes\n")
        self.assertFalse(pasta.exists())

    def test_b3_verificar_config_sem_prefixo_da_pasta(self):
        self.assertNotIn("agents/playbooks/", (ROOT / "manutencao/verificar-config.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
