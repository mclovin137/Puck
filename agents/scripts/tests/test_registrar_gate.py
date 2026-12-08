import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402  (o módulo, para não repetir os testes da base)


def py(codigo, timeout=30):
    return {"argv": ["python3", "-c", codigo], "timeout_s": timeout}


class ComandosTest(base.Repo):
    def trocar_testes(self, testes, extras=None):
        self.git("switch", "-q", "dev")
        self.configurar({**self.gates, "testes": testes, "extras": extras or {}})
        self.git("update-ref", "refs/remotes/origin/dev", self.commit())
        self.git("switch", "-qC", "feat/x")

    def ate_testes(self):
        self.iniciar()
        self.plano()
        self.gate("plano-valido")
        self.avancar()

    def test_registro_completo_e_log_privado(self):
        self.ate_testes()
        self.gate("testes-falham-antes")
        r = self.estado()["gates"][-1]
        self.assertEqual((r["gate"], r["etapa"], r["codigo_saida"], r["ok"], r["pendente"]),
                         ("testes-falham-antes", "testes", 1, True, False))
        self.assertEqual(r["head"], self.git("rev-parse", "HEAD"))
        self.assertEqual(r["arvore"], self.git("rev-parse", "HEAD^{tree}"))
        log = Path(r["log"])
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        self.assertEqual(log.parent, self.repo / ".puck/estado/logs")

    def test_base_verde_exige_suite_verde_na_base(self):
        marcador = "import os,sys; sys.exit(1 if os.path.exists('novo_teste') else 0)"
        self.trocar_testes({**py(marcador), "base_verde": True})
        self.ate_testes()
        self.escrever("novo_teste")
        self.commit("Teste novo")
        self.gate("testes-falham-antes")
        r = self.estado()["gates"][-1]
        self.assertEqual((r["codigo_saida"], r["ok"]), (1, True))
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        logs = sorted(p.name for p in (self.repo / ".puck/estado/logs").iterdir())
        self.assertTrue(any("testes-falham-antes-base" in n for n in logs), logs)

    def test_base_vermelha_reprova_sem_rodar_o_head(self):
        self.trocar_testes({**py("import sys; sys.exit(1)"), "base_verde": True})
        self.ate_testes()
        r = self.gate("testes-falham-antes", codigo=1)
        self.assertIn("já falha na base", r.stdout)
        g = self.estado()["gates"][-1]
        self.assertEqual((g["ok"], g["codigo_saida"]), (False, 1))
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)

    def test_base_verde_preserva_registro_de_outra_worktree(self):
        marcador = "import os,sys; sys.exit(1 if os.path.exists('novo_teste') else 0)"
        self.trocar_testes({**py(marcador), "base_verde": True, "codigos_falha": [1]})
        self.ate_testes()
        self.escrever("novo_teste")
        self.commit("Teste novo")
        with tempfile.TemporaryDirectory() as pasta:
            outra = Path(pasta) / "outra"
            self.git("worktree", "add", "--detach", str(outra), "HEAD")
            self.git("config", "gc.worktreePruneExpire", "now")
            shutil.rmtree(outra)
            antes = self.git("worktree", "list", "--porcelain")
            self.assertIn(str(outra), antes)
            self.gate("testes-falham-antes")
            self.assertEqual(self.git("worktree", "list", "--porcelain"), antes)

    def test_codigos_falha_separa_assercao_de_erro_de_coleta(self):
        self.trocar_testes({**py("import os,sys; sys.exit(int(open('codigo').read()))"), "codigos_falha": [1]})
        self.ate_testes()
        self.escrever("codigo", "2")
        self.commit("Erro de coleta")
        r = self.gate("testes-falham-antes", codigo=1)
        self.assertIn("fora de codigos_falha", r.stdout)
        self.escrever("codigo", "1")
        self.commit("Asserção")
        self.gate("testes-falham-antes")
        self.assertEqual(self.estado()["gates"][-1]["codigo_saida"], 1)

    def test_configuracao_do_vermelho_validada(self):
        for ruim in ({"codigos_falha": []}, {"codigos_falha": [0]}, {"codigos_falha": [127]},
                     {"codigos_falha": ["1"]}, {"codigos_falha": [1, 1]}, {"base_verde": "sim"},
                     {"base_verde": 1}):
            with self.subTest(ruim=ruim):
                self.trocar_testes({**py("import sys; sys.exit(1)"), **ruim})
                self.iniciar(codigo=2)

    def test_codigos_falha_recusa_elemento_que_nao_e_inteiro(self):
        for valor in ({}, []):
            with self.subTest(valor=valor):
                self.trocar_testes({**py("pass"), "codigos_falha": [valor]})
                proc = self.iniciar(codigo=2)
                self.assertIn("codigos_falha deve listar códigos", proc.stderr)

    def test_nao_existe_opcao_de_resultado(self):
        self.ate_testes()
        for opcao in ("--ok", "--resultado=ok", "--codigo-saida=0"):
            self.gate("testes-falham-antes", opcao, codigo=2)
        self.assertEqual(len(self.estado()["gates"]), 1)

    def test_terceira_reprovacao_grava_needs_decision(self):  # prova (d)
        self.ate_implementar()
        for n in (1, 2, 3):
            self.gate("testes-passam", codigo=1)
            self.assertEqual(self.estado()["tentativas"], {"implementar": n})
        self.assertEqual(self.estado()["status"], "needs_decision")
        antes = self.arquivo_estado().read_text()
        self.avancar(codigo=1)
        self.gate("testes-passam", codigo=2)
        self.fluxo("concluir", codigo=1)
        self.assertEqual(self.arquivo_estado().read_text(), antes)

    def test_tentativa_conta_na_etapa_dona(self):
        self.implementado()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()
        (self.repo / "verde").unlink()
        self.commit()
        self.gate("testes-passam", codigo=1)
        self.assertEqual(self.estado()["tentativas"], {"implementar": 1})

    def test_plano_valido_so_em_refinar_e_etapa_futura_recusada(self):
        self.iniciar()
        self.gate("testes-passam", codigo=2)
        self.gate("inventado", codigo=2)
        self.gate("plano-valido", codigo=2)  # plano ausente: erro, sem tentativa
        self.plano(["../x"])
        self.gate("plano-valido", codigo=1)
        self.assertEqual(self.estado()["tentativas"], {"refinar": 1})
        self.plano()
        self.gate("plano-valido")
        self.assertRegex(self.estado()["plano_sha256"], r"^[0-9a-f]{64}$")
        self.avancar()
        total = len(self.estado()["gates"])
        self.gate("plano-valido", codigo=2)
        self.assertEqual(len(self.estado()["gates"]), total)

    def test_branch_diferente_e_tarefa_inexistente(self):
        self.ate_testes()
        self.gate("testes-falham-antes", task="T-9", codigo=2)
        self.git("switch", "-qc", "feat/y")
        self.gate("testes-falham-antes", codigo=2)

    def test_arvore_suja_antes_lista_arquivos(self):
        self.ate_testes()
        for n in range(25):
            self.escrever(f"novo{n:02}")
        r = self.gate("testes-falham-antes", codigo=2)
        self.assertIn("novo00", r.stderr)
        self.assertNotIn("novo20", r.stderr)
        for n in range(25):
            (self.repo / f"novo{n:02}").unlink()
        self.escrever(".gitignore", ".contexto/\nmudou\n")
        self.assertIn(".gitignore", self.gate("testes-falham-antes", codigo=2).stderr)
        self.assertEqual((len(self.estado()["gates"]), self.estado()["tentativas"]), (1, {}))

    def test_arvore_suja_depois(self):
        self.trocar_testes(py("open('rastro','w').close(); raise SystemExit(1)"))
        self.ate_testes()
        self.assertIn("rastro", self.gate("testes-falham-antes", codigo=2).stderr)
        self.assertEqual(len(self.estado()["gates"]), 1)

    def test_comando_que_muda_head(self):
        self.trocar_testes(py("import subprocess as s; s.run(['git','commit','-qm','x','--allow-empty']);"
                              "raise SystemExit(1)"))
        self.ate_testes()
        self.gate("testes-falham-antes", codigo=2)

    def test_comando_inexistente(self):
        self.trocar_testes({"argv": ["nao-existe-puck"], "timeout_s": 5})
        self.ate_testes()
        self.gate("testes-falham-antes", codigo=2)
        self.assertEqual((len(self.estado()["gates"]), self.estado()["tentativas"]), (1, {}))

    def test_codigo_127_e_sinal_sao_erro(self):
        for codigo in ("raise SystemExit(127)", "import os; os.kill(os.getpid(), 9)"):
            with self.subTest(codigo=codigo):
                self.trocar_testes(py(codigo))
                self.iniciar(task="T-1")
                self.plano()
                self.gate("plano-valido")
                self.avancar()
                self.gate("testes-falham-antes", codigo=2)
                self.arquivo_estado().unlink()

    def test_timeout_reprova_mesmo_em_falham_antes(self):
        self.trocar_testes(py("import time; time.sleep(30)", timeout=1))
        self.ate_testes()
        self.gate("testes-falham-antes", codigo=1)
        self.assertEqual(self.estado()["tentativas"], {"testes": 1})

    def test_gates_politica_e_revisores_vem_da_base(self):
        self.ate_testes()
        self.configurar({**self.gates, "testes": py("raise SystemExit(0)"), "revisores_criticos": ["yoda"]})
        self.commit()
        self.gate("testes-falham-antes")  # na árvore passaria (exit 0); vale a base, que falha
        self.assertEqual(self.estado()["gates"][-1]["argv"], base.TESTES)

    def test_extras_com_vinculo_de_arvore(self):
        self.trocar_testes(self.gates["testes"], {"implementar": [{"id": "config", **py(
            "import os,sys; sys.exit(0 if os.path.exists('src/a.py') else 1)")}]})
        self.implementado()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar(codigo=1)
        self.gate("config")
        self.avancar()

    def test_crlf_com_autocrlf(self):
        self.ate_testes()
        self.git("config", "core.autocrlf", "true")
        (self.repo / "texto.txt").write_bytes(b"a\r\nb\r\n")
        self.commit()
        self.gate("testes-falham-antes")
        self.assertEqual(self.estado()["gates"][-1]["arvore"], self.git("rev-parse", "HEAD^{tree}"))

    def test_escopo_do_plano(self):
        self.implementado()
        self.gate("escopo-do-plano")
        self.escrever("fora.txt")
        self.commit()
        self.assertIn("fora.txt", self.gate("escopo-do-plano", codigo=1).stdout)
        self.git("rm", "-q", "fora.txt")
        self.commit()
        self.gate("escopo-do-plano")
        self.plano(["src/a.py", "verde", "fora.txt"])
        self.gate("escopo-do-plano", codigo=1)  # sha do plano mudou
        (self.repo / ".contexto/T-1-plano.json").unlink()
        self.gate("escopo-do-plano", codigo=2)

    def test_escopo_sensivel_exige_literal_e_rename_conta_os_dois(self):
        self.ate_implementar(["src/**", "verde"])
        self.escrever("verde")
        self.escrever("src/.claude/x")
        self.commit()
        self.gate("escopo-do-plano", codigo=1)
        self.git("rm", "-qr", "src/.claude")
        (self.repo / "src").mkdir(exist_ok=True)
        self.git("mv", ".gitignore", "src/ignore")
        self.escrever(".git/info/exclude", ".contexto/\n.puck/estado/\n")
        self.commit()
        self.assertIn(".gitignore", self.gate("escopo-do-plano", codigo=1).stdout)


class CiRapidaTest(base.Repo):
    def ate_entregar(self):
        self.implementado()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()

    def test_resultados(self):
        self.ate_entregar()
        for esperado, args in ((3, {"checks": ()}), (1, {"head": "0" * 40}), (1, {"state": "CLOSED"}),
                               (3, {"head": self.git("rev-parse", "HEAD~1")}), (1, {"ramo": "main"}),
                               (3, {"checks": ("pass", "pending")}), (3, {"checks": ("fail", "pending")}),
                               (1, {"checks": ("pass", "fail")}), (1, {"checks": ("skipping",)})):
            with self.subTest(args=args):
                antes = self.estado()["tentativas"].get("entregar", 0)
                estado = self.estado()
                estado["tentativas"] = {}
                self.arquivo_estado().write_text(json.dumps(estado))
                self.gh(**args)
                self.gate("ci-rapida", codigo=esperado)
                self.assertEqual(self.estado()["tentativas"].get("entregar", 0), int(esperado == 1), antes)
                self.assertEqual(self.estado()["gates"][-1]["pendente"], esperado == 3)
                self.avancar(codigo=1)
        self.gh(checks=("pass", "pass"))
        self.gate("ci-rapida")
        self.assertEqual((self.estado()["pr"], self.estado()["gates"][-1]["pr_base"]), (7, "dev"))
        self.avancar()

    def test_status_context_e_formato_desconhecido(self):
        self.ate_entregar()
        contexto = lambda estado: {"__typename": "StatusContext", "context": "s", "state": estado}
        run = lambda status, fim, nome="c0": {"__typename": "CheckRun", "name": nome, "status": status,
                                             "conclusion": fim}
        for esperado, rollup in ((3, [contexto("PENDING")]), (3, [contexto("EXPECTED")]),
                                 (3, [run("QUEUED", "")]), (1, [contexto("FAILURE")]), (1, [contexto("ERROR")]),
                                 (1, [run("COMPLETED", "NEUTRAL")]), (1, [run("COMPLETED", "CANCELLED")]),
                                 (2, [{"__typename": "Outro"}]), (2, ["x"]), (2, {}),
                                 (3, [run("COMPLETED", "SUCCESS", "outro")]),
                                 (3, [{**contexto("SUCCESS"), "context": "c0"}]),
                                 (1, [run("COMPLETED", "SUCCESS"), run("COMPLETED", "FAILURE", "outro")]),
                                 (1, [run("COMPLETED", "SUCCESS"), run("COMPLETED", "FAILURE")]),
                                 (0, [contexto("SUCCESS"), run("COMPLETED", "SUCCESS")])):
            with self.subTest(rollup=rollup):
                estado = self.estado()
                estado["tentativas"] = {}
                self.arquivo_estado().write_text(json.dumps(estado))
                self.gh(rollup=rollup)
                self.gate("ci-rapida", codigo=esperado)

    def test_gh_com_erro_ou_ausente(self):
        self.ate_entregar()
        self.gh()
        (self.bin / "gh").write_text("#!/bin/sh\necho 'unknown flag: --json' >&2\nexit 1\n")
        self.gate("ci-rapida", codigo=2)
        self.assertEqual(self.estado()["tentativas"], {})


class ParecerTest(base.Repo):
    relatorio = ".contexto/relatorios/neo.md"

    def julgar(self, codigo=0, agente="neo"):
        return self.gate("parecer-sem-bloqueante", "--relatorio", f".contexto/relatorios/{agente}.md",
                         codigo=codigo)

    def test_formato_invalido_e_erro(self):
        self.ate_revisar()
        head = self.git("rev-parse", "HEAD")
        ficha = "Ficha: tarefa=T-1 agente=neo\n"
        for texto in ("Commit: " + head + "\nBloqueantes: 0\n", ficha + "Bloqueantes: 0\n",
                      ficha + f"Commit: {head}\n", ficha + f"Commit: {head}\nBloqueantes: 0\nBloqueantes: 0\n",
                      ficha + f"Commit: {head}\nBloqueantes: 1\nbloqueantes: 0\n",
                      ficha + f"Commit: {head}\nBloqueantes: nenhum\n",
                      ficha + f"Commit: {head[:12]}\nBloqueantes: 0\n",
                      "Ficha: tarefa=T-2 agente=neo\n" + f"Commit: {head}\nBloqueantes: 0\n",
                      ficha + f"Commit: {head}\nBloqueantes: 0\n" + "a" * 70000):
            with self.subTest(texto=texto[:80]):
                self.parecer(texto=texto)
                self.julgar(codigo=2)
        self.parecer(commit="0" * 40)
        self.julgar(codigo=2)
        self.parecer(agente="severino")
        self.julgar(codigo=2, agente="severino")  # autor
        self.parecer(agente="jarvis")
        self.julgar(codigo=2, agente="jarvis")  # fora dos papéis da etapa
        self.gate("parecer-sem-bloqueante", codigo=2)

    def test_local_do_relatorio(self):
        self.ate_revisar()
        bom = self.parecer()
        fora = self.tmp / "r.md"
        fora.write_bytes(bom.read_bytes())
        self.gate("parecer-sem-bloqueante", "--relatorio", str(fora), codigo=2)
        link = self.repo / ".contexto/relatorios/link.md"
        link.symlink_to(bom)
        self.gate("parecer-sem-bloqueante", "--relatorio", str(link), codigo=2)
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/../.contexto/relatorios/neo.md", codigo=2)
        self.gate("parecer-sem-bloqueante", "--relatorio", str(bom))

    def test_ultimo_parecer_por_revisor(self):
        self.ate_revisar()
        self.parecer("patrick-jane", "2")
        self.julgar(1, "patrick-jane")
        self.parecer("mcqueen")
        self.julgar(3, "mcqueen")  # outro revisor ainda reprova
        self.avancar(codigo=1)
        self.assertEqual(self.estado()["tentativas"], {"revisar": 1})
        self.parecer("patrick-jane")
        self.julgar(0, "patrick-jane")
        self.avancar()

    def critico(self, caminho):
        self.ate_implementar(["src/a.py", "verde", caminho])
        self.escrever("verde")
        self.escrever(caminho)
        self.commit()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()
        self.gh()
        self.gate("ci-rapida")
        self.avancar()

    def test_obrigatorio_ausente_em_critica_reclassificada_pelo_diff(self):
        self.critico("auth/login.py")
        estado = self.estado()
        estado["nivel"] = "leve"  # o nível do diff real vale mesmo com o estado menor
        self.arquivo_estado().write_text(json.dumps(estado))
        self.parecer("patrick-jane")
        self.julgar(3, "patrick-jane")
        self.avancar(codigo=1)
        self.assertEqual(self.estado()["nivel"], "critica")
        self.parecer("neo")
        self.julgar()
        self.avancar()

    def test_politica_da_base_mesmo_alterada_na_branch(self):
        self.git("switch", "-q", "dev")
        self.configurar(politica={"regras": [{"padrao": "src/*", "nivel": "critica", "area": "a", "checks": []}]})
        self.git("update-ref", "refs/remotes/origin/dev", self.commit())
        self.git("switch", "-qC", "feat/x")
        self.ate_implementar(["src/a.py", "verde", "politica.json"])
        self.escrever("verde")
        self.escrever("src/a.py")
        self.escrever("politica.json", '{"regras": []}')
        self.commit()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()
        self.gh()
        self.gate("ci-rapida")
        self.avancar()
        self.parecer("patrick-jane")
        self.julgar(3, "patrick-jane")

    def test_parecer_de_commit_anterior_nao_vale(self):
        self.ate_revisar()
        self.parecer()
        self.julgar()
        self.escrever("src/a.py", "y\n")
        self.commit()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.gh()
        self.gate("ci-rapida")
        self.avancar(codigo=1)


if __name__ == "__main__":
    unittest.main()
