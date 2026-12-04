"""Fluxo `arquitetura`: gates `fronteiras` e `adr-aceito` (v1.9.0 D5), em Git temporário, com `gh` falso.

Contrato seguido (decisão do Yoda):
- `fronteiras` roda o verificador instalado (`agents/scripts/verificar-arquitetura.py`) duas vezes, `--raiz`
  esperando 0 e `--raiz ... --semear` esperando 1; saída 2 em qualquer uma é erro sem registro. O registro
  é interno (`espera="interno"`), guarda o hash combinado dos dois logs e reprova sem restricoes.json, com
  diff fora do escopo de arquitetura ou com `.github/workflows/ci-rapida.yml` do HEAD sem `verificar-arquitetura.py`.
- `adr-aceito` exige ADR alterado em `docs/adr/`, nenhum com `status: proposta` e ao menos um `aceita`;
  depois chama `fluxo.confirmar_no_terminal(task)`. Sem TTY ou com resposta errada: 2, sem registro.
"""

import hashlib
import json
import os
import pty
import select
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402
import test_gates_documentais as docs  # noqa: E402  (só a base Documental; os testes de lá não são reexportados)

VERIFICADOR = base.SCRIPTS / "verificar-arquitetura.py"
HLD = "docs/arquitetura/hld-pedidos.md"
HLD_TEXTO = "# HLD pedidos\n\n## Restrições verificáveis\n\n- RA-001: rest não importa dao.\n"
RESTRICOES = "docs/arquitetura/restricoes.json"
REGRA = {"id": "RA-001", "fonte": HLD, "de": ["src/app/rest/**"], "nao_importa": ["src/app/dao/**"],
         "excecoes": []}
RESTRICOES_TEXTO = json.dumps({"versao": 1, "raizes": {"python": ["src"]}, "regras": [REGRA]}, indent=1)
CI = ".github/workflows/ci-rapida.yml"
CI_COM_PASSO = ("name: ci-rapida\njobs:\n  testes-e-segredos:\n    steps:\n"
                "      - name: Fronteiras de arquitetura\n"
                "        run: python3 -I scripts/ci/verificar-arquitetura.py --raiz . --se-existir\n")
CI_SEM_PASSO = "name: ci-rapida\njobs:\n  testes-e-segredos:\n    steps:\n      - run: scripts/ci/test-review.sh\n"
CODIGO = {"src/app/__init__.py": "", "src/app/rest/__init__.py": "", "src/app/rest/h.py": "import os\n",
          "src/app/dao/__init__.py": "", "src/app/dao/x.py": "VALOR = 1\n", CI: CI_COM_PASSO}
ADR = "docs/adr/0001-camadas.md"
ADR_2 = "docs/adr/0002-fila.md"


def adr(status, titulo="Camadas"):
    return f"---\nstatus: {status}\ndata: 2026-12-03\n---\n# {titulo}\n\nContexto e decisão.\n"


class Arquitetura(docs.Documental):
    def preparar(self, codigo=None):
        arquivos = {**CODIGO, **(codigo or {})}
        self.na_base({c: v for c, v in arquivos.items() if v is not None})
        self.iniciar("arquitetura")
        self.assertEqual(self.estado()["etapa_atual"], "desenhar")

    def desenho(self, **extra):
        return {HLD: HLD_TEXTO, RESTRICOES: RESTRICOES_TEXTO, **extra}

    def aprova_fronteiras(self):
        saida = self.gate("fronteiras")
        registro = self.estado()["gates"][-1]
        self.assertEqual((registro["gate"], registro["ok"], registro["pendente"], registro["espera"]),
                         ("fronteiras", True, False, "interno"), saida.stdout)
        self.assertEqual(self.estado()["tentativas"], {})
        return registro


class FronteirasTest(Arquitetura):
    def test_regra_efetiva_e_ci_com_passo_aprova(self):
        self.preparar()
        self.mudar(self.desenho())
        registro = self.aprova_fronteiras()
        self.assertIn(str(VERIFICADOR), registro["argv"])
        self.assertEqual(registro["argv"][registro["argv"].index("--raiz") + 1], str(self.repo))
        self.assertEqual((registro["etapa"], registro["arvore"]),
                         ("desenhar", self.git("rev-parse", "HEAD^{tree}")))
        logs = self.logs("fronteiras")
        self.assertEqual(len(logs), 2)  # modo normal e --semear
        hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in logs]
        self.assertEqual(registro["saida_sha256"], hashlib.sha256("\n".join(hashes).encode()).hexdigest())

    def test_adr_e_indices_no_escopo(self):
        self.preparar()
        self.mudar(self.desenho(**{ADR: adr("proposta"), "docs/adr/README.md": "índice\n",
                                   "docs/arquitetura/sub/contexto.md": "# c\n"}))
        self.aprova_fronteiras()

    def test_violacao_real_reprova(self):
        self.preparar({"src/app/rest/h.py": "import app.dao.x\n"})
        self.mudar(self.desenho())
        registro, saida = self.reprova("fronteiras", "desenhar", "RA-001")
        self.assertEqual(registro["codigo_saida"], 1)
        self.assertIn(str(VERIFICADOR), registro["argv"])

    def test_violacao_soma_tentativas_ate_needs_decision(self):
        self.preparar({"src/app/rest/h.py": "import app.dao.x\n"})
        self.mudar(self.desenho())
        for _ in range(3):
            self.reprova("fronteiras", "desenhar")
        self.assertEqual(self.estado()["status"], "needs_decision")

    def test_sem_restricoes_reprova(self):
        self.preparar()
        self.mudar({HLD: HLD_TEXTO})
        registro, _ = self.reprova("fronteiras", "desenhar", RESTRICOES)
        self.assertEqual((registro["argv"], registro["codigo_saida"]), (None, None))

    def test_fora_do_escopo_reprova_sem_executar(self):
        self.preparar()
        for caminho in ("src/x.py", "docs/prd/a.md", "docs/rules.md", "docs/arquitetura/notas.txt",
                        "docs/adr/sub/0003.md", "docs/arquitetura/AGENTS.md", "docs/adr/CLAUDE.md",
                        "docs/arquitetura/.oculto.md", "docs/arquitetura/x.override.md", CI, ".puck/gates.json"):
            with self.subTest(caminho=caminho):
                self.limpar()
                # indent=1: o conteúdo precisa diferir do gates.json da base para entrar no diff.
                conteudo = json.dumps(self.gates, indent=1) if caminho == ".puck/gates.json" else "x\n"
                self.mudar(self.desenho(**{caminho: conteudo}))
                registro, _ = self.reprova("fronteiras", "desenhar", caminho)
                self.assertEqual((registro["argv"], registro["codigo_saida"]), (None, None))

    def test_ci_sem_o_passo_reprova(self):
        self.preparar({CI: CI_SEM_PASSO})
        self.mudar(self.desenho())
        self.reprova("fronteiras", "desenhar", "verificar-arquitetura")

    def test_ci_ausente_reprova(self):
        self.preparar({CI: None})
        self.mudar(self.desenho())
        self.reprova("fronteiras", "desenhar", CI)

    def test_verificador_com_erro_nao_registra(self):
        self.preparar()
        invalido = json.dumps({"versao": 1, "regras": [REGRA], "camadas": []})
        self.mudar(self.desenho(**{RESTRICOES: invalido}))
        self.sem_registro("fronteiras")

    def test_usa_o_verificador_instalado_e_nao_a_copia_do_pr(self):
        self.preparar({"scripts/ci/verificar-arquitetura.py": "import sys\nsys.exit(0)\n",
                       "src/app/rest/h.py": "import app.dao.x\n"})
        self.mudar(self.desenho())
        registro, _ = self.reprova("fronteiras", "desenhar", "RA-001")
        self.assertNotIn(str(self.repo / "scripts/ci/verificar-arquitetura.py"), registro["argv"])

    def test_commit_novo_exige_refazer(self):
        self.preparar()
        self.mudar(self.desenho())
        self.aprova_fronteiras()
        self.mudar({HLD: HLD_TEXTO + "\nMais contexto.\n"})
        r = self.avancar(codigo=1)
        self.assertIn("fronteiras: registrado em outra árvore", r.stderr)
        self.aprova_fronteiras()
        self.avancar()

    def test_fora_do_fluxo_arquitetura_e_desconhecido(self):
        self.iniciar("desenvolvimento")
        self.gate("fronteiras", codigo=2)
        self.gate("adr-aceito", codigo=2)


class AdrAceitoTest(Arquitetura):
    def ate_aceitar(self, extra=None):
        self.preparar()
        self.mudar(self.desenho(**(extra or {})))
        self.aprova_fronteiras()
        self.avancar()
        self.gh()
        self.gate("ci-rapida")
        self.avancar()
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()
        self.assertEqual(self.estado()["etapa_atual"], "aceitar")

    def com_tty(self, resposta):
        """registrar-gate em pty, como o `decidir` em test_fluxo: o dono digita a resposta no terminal."""
        pid, mestre = pty.fork()
        if pid == 0:
            os.chdir(self.repo)
            os.execve(sys.executable, [sys.executable, "-B", str(base.GATE), "--task", "T-1", "adr-aceito"],
                      self.env)
        saida, enviado = b"", False
        while True:
            if not select.select([mestre], [], [], 30)[0]:
                os.kill(pid, 9)
                break
            try:
                parte = os.read(mestre, 1024)
            except OSError:
                break
            if not parte:
                break
            saida += parte
            if not enviado and b"confirmar" in saida:
                os.write(mestre, resposta.encode() + b"\n")
                enviado = True
        os.close(mestre)
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), saida.decode(errors="replace")

    def test_adr_proposta_reprova(self):
        self.ate_aceitar({ADR: adr("proposta")})
        registro, _ = self.reprova("adr-aceito", "aceitar", ADR)
        self.assertEqual(registro["espera"], "interno")

    def test_status_sem_aceita_ou_misturado_reprova(self):
        self.ate_aceitar()
        for adrs in ({ADR: adr("aceita"), ADR_2: adr("proposta", "Fila")}, {ADR: adr("rejeitada")},
                     {ADR: "# sem frontmatter\n"}):
            with self.subTest(adrs=list(adrs.values())):
                self.limpar()
                self.mudar(adrs)
                self.reprova("adr-aceito", "aceitar")

    def test_sem_adr_alterado_reprova(self):
        self.ate_aceitar()
        self.reprova("adr-aceito", "aceitar")

    def test_sem_tty_e_erro_sem_registro(self):
        self.ate_aceitar({ADR: adr("aceita")})
        self.sem_registro("adr-aceito")

    def test_resposta_errada_no_terminal_nao_registra(self):
        self.ate_aceitar({ADR: adr("aceita")})
        antes = self.estado()
        codigo, saida = self.com_tty("T-2")
        self.assertEqual(codigo, 2, saida)
        self.assertEqual(self.estado(), antes)

    def test_confirmado_no_terminal_aprova(self):
        # O ADR chega a `aceitar` já revisado com o status final: mudar depois invalida fronteiras e ci-rapida.
        self.ate_aceitar({ADR: adr("aceita"), ADR_2: adr("substituida", "Fila")})
        codigo, saida = self.com_tty("T-1")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("adr-aceito: ok", saida)
        conteudo = (self.repo / ADR).read_bytes()
        self.assertIn(ADR, saida)
        self.assertIn(hashlib.sha256(conteudo).hexdigest(), saida)
        registro = self.estado()["gates"][-1]
        self.assertEqual((registro["gate"], registro["ok"], registro["etapa"], registro["espera"]),
                         ("adr-aceito", True, "aceitar", "interno"))
        self.assertRegex(registro["relatorio_sha256"] or "", r"^[0-9a-f]{64}$")
        self.avancar()
        self.assertEqual(self.estado()["etapa_atual"], "integrar")

    def test_adr_alterado_depois_invalida(self):
        self.ate_aceitar({ADR: adr("aceita")})
        codigo, saida = self.com_tty("T-1")
        self.assertEqual(codigo, 0, saida)
        self.mudar({ADR: adr("aceita") + "\nNota posterior.\n"})
        r = self.avancar(codigo=1)
        self.assertIn("adr-aceito: registrado em outra árvore", r.stderr)


class CatalogoTest(unittest.TestCase):
    def test_gates_novos_vinculam_a_arvore(self):
        modulo = base.carregar("fluxo_arq", base.FLUXO)
        for gate in ("fronteiras", "adr-aceito"):
            with self.subTest(gate):
                self.assertEqual(modulo.CATALOGO.get(gate), "arvore")


if __name__ == "__main__":
    unittest.main()
