"""guarda-gate.py com payloads sintéticos, Git temporário e sem rede."""

import importlib.util
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
HOOK = ROOT / "agents/hooks/guarda-gate.py"
COMANDO = "python3 -I __HOME__/.agents/hooks/guarda-gate.py"


class Guarda(base.Repo):
    def hook(self, ferramenta, entrada, cwd=None, bruto=None, **extra):
        dados = {"hook_event_name": "PreToolUse", "tool_name": ferramenta, "tool_input": entrada,
                 "cwd": str(cwd or self.repo), **extra}
        return subprocess.run([sys.executable, "-I", "-B", str(HOOK)], env=self.env, cwd=self.tmp,
                              input=bruto if bruto is not None else json.dumps(dados),
                              capture_output=True, text=True, timeout=30)

    def passa(self, comando, **kw):
        r = self.hook("Bash", {"command": comando}, **kw)
        self.assertEqual(r.returncode, 0, f"{comando!r}: {r.stderr}")

    def nega(self, comando, motivo="", **kw):
        r = self.hook("Bash", {"command": comando}, **kw)
        self.assertEqual(r.returncode, 2, f"{comando!r}: {r.stderr}")
        self.assertIn("BLOQUEADO (guarda-gate)", r.stderr)
        self.assertIn("Próximo passo:", r.stderr)
        self.assertIn(motivo, r.stderr, comando)

    def escrita(self, caminho, texto="x", ferramenta="Write", **kw):
        campos = {"Write": {"content": texto}, "Edit": {"new_string": texto, "old_string": "a"},
                  "MultiEdit": {"edits": [{"old_string": "a", "new_string": texto}]},
                  "NotebookEdit": {"new_source": texto}}[ferramenta]
        chave = "notebook_path" if ferramenta == "NotebookEdit" else "file_path"
        return self.hook(ferramenta, {chave: str(caminho), **campos}, **kw).returncode


def carregar_guarda():
    spec = importlib.util.spec_from_file_location("guarda_gate_testado", HOOK)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def executar_main(modulo, bruto):
    erro = io.StringIO()
    with mock.patch.object(modulo.sys, "stdin", io.StringIO(bruto)), \
         mock.patch.object(modulo.sys, "stderr", erro):
        codigo = modulo.main()
    return codigo, erro.getvalue()


class InfraestruturaDecisaoTest(unittest.TestCase):
    """Provas internas determinísticas do orçamento e do watchdog B2."""

    @classmethod
    def setUpClass(cls):
        cls.modulo = carregar_guarda()

    def test_falha_parcial_ao_armar_timer_restaura_handler_e_contexto(self):
        m = self.modulo
        handler_original = signal.getsignal(signal.SIGALRM)
        chamadas = []

        def instalar(_sinal, handler):
            chamadas.append(handler)
            return handler_original

        def timer(_qual, _segundos, _intervalo=0):
            raise OSError("falha simulada no timer")

        with mock.patch.object(m.signal, "getsignal", return_value=handler_original), \
             mock.patch.object(m.signal, "getitimer", return_value=(0.0, 0.0)), \
             mock.patch.object(m.signal, "signal", side_effect=instalar) as troca, \
             mock.patch.object(m.signal, "setitimer", side_effect=timer):
            with self.assertRaises(m.AnaliseIncompleta):
                with m.fronteira_decisao():
                    self.fail("fronteira não deve prosseguir sem timer")

        self.assertEqual(m.contexto_atual(), None)
        self.assertGreaterEqual(troca.call_count, 2, "o handler deve ser restaurado mesmo após falha parcial")
        self.assertIs(chamadas[-1], handler_original)

    def test_operacoes_de_filesystem_somam_no_mesmo_orcamento(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta, \
             mock.patch.object(m, "UNIDADES_FS", 1):
            primeiro = os.path.join(pasta, "a")
            segundo = os.path.join(pasta, "b")
            with m.fronteira_decisao():
                m.realpath(primeiro)
                with self.assertRaises(m.AnaliseIncompleta):
                    m.realpath(segundo)

    def test_cache_e_limites_agregados_contam_unicos_e_nao_resetam(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta, \
             mock.patch.object(m, "FORMAS_FINAIS", 2), \
             mock.patch.object(m, "DESTINOS", 1), \
             mock.patch.object(m, "PASSOS", 5):
            caminho = os.path.join(pasta, "mesmo")
            original = os.path.realpath
            with m.fronteira_decisao():
                with mock.patch.object(m.os.path, "realpath", wraps=original) as real:
                    m.realpath(caminho)
                    m.realpath(caminho)
                    self.assertEqual(real.call_count, 1, "repetição deve usar o cache")
                m.cobrar_forma("forma-a")
                m.cobrar_forma("forma-a")
                m.cobrar_forma("forma-b")
                self.assertEqual(m.contexto_atual().formas, 2)
                m.cobrar_destino("destino-a")
                m.cobrar_destino("destino-a")
                with self.assertRaises(m.AnaliseIncompleta):
                    m.cobrar_destino("destino-b")
                m.cobrar_passo(3)
                with self.assertRaises(m.AnaliseIncompleta):
                    m.cobrar_passo(3)

    def test_erro_ao_consultar_ativacao_nao_vira_negativo_cacheado(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            chamadas = []

            def git_seguro(argv, *_args, **_kwargs):
                chamadas.append(tuple(argv))
                if argv[0] == "rev-parse":
                    raise OSError("falha simulada ao ler HEAD")
                return types.SimpleNamespace(stdout="")

            fake = types.SimpleNamespace(git_seguro=git_seguro)
            with mock.patch.dict(sys.modules, {"docflow": fake}):
                with m.fronteira_decisao():
                    self.assertFalse(m.ativado(str(raiz)))
                    self.assertFalse(m.ativado(str(raiz)))
            self.assertEqual(sum(argv[0] == "for-each-ref" for argv in chamadas), 2,
                             "falha ao verificar HEAD deve permitir nova consulta")

    def test_timeout_de_ativacao_negar_por_main_preserva_legacy_none(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = str(Path(pasta))
            for etapa in ("for-each-ref", "rev-parse", "ls-tree"):
                chamadas = []

                def git_seguro(argv, *_args, _etapa=etapa, **_kwargs):
                    chamadas.append(tuple(argv))
                    if argv[0] == _etapa:
                        raise subprocess.TimeoutExpired(argv, 5)
                    if argv[0] == "for-each-ref":
                        return types.SimpleNamespace(stdout="refs/remotes/origin/dev\\n")
                    if argv[0] == "rev-parse":
                        return types.SimpleNamespace(stdout="commit\\n")
                    return types.SimpleNamespace(stdout="")

                fake = types.SimpleNamespace(git_seguro=git_seguro)
                with self.subTest(etapa=etapa), \
                     mock.patch.object(m, "raiz_do_repo", return_value=raiz), \
                     mock.patch.object(m.os.path, "lexists", return_value=False), \
                     mock.patch.dict(sys.modules, {"docflow": fake}):
                    self.assertIsNone(m.primeira_ativada([raiz]),
                                      "API legada fora da fronteira mantém resultado inconclusivo None")
                    bruto = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                        "tool_input": {"command": "git push -f"}, "cwd": raiz})
                    codigo, stderr = executar_main(m, bruto)
                    self.assertEqual(codigo, 2, f"TimeoutExpired em {etapa}: {stderr}")
                    self.assertIn("análise incompleta", stderr)

    def test_recursionerror_de_parser_negar_por_main(self):
        m = self.modulo
        comando = "echo " + "$(" * 1000 + "true" + ")" * 1000
        bruto = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                            "tool_input": {"command": comando}, "cwd": str(ROOT)})
        codigo, stderr = executar_main(m, bruto)
        self.assertEqual(codigo, 2, stderr)
        self.assertIn("análise incompleta", stderr)

        niveis = max(100_000, sys.getrecursionlimit() + 50)
        profundo = ('{"campo":' + "[" * niveis + "0" + "]" * niveis
                    + ',"tool_name":"Bash","tool_input":{"command":"echo seguro"}'
                    + ',"cwd":' + json.dumps(str(ROOT)) + "}")
        # A profundidade suportada pelo decoder depende do runtime e da pilha disponível.
        try:
            json.loads(profundo)
        except RecursionError:
            esperado = 2
        else:
            esperado = 0  # JSON completo com comando benigno mantém o no-op.
        codigo, stderr = executar_main(m, profundo)
        self.assertEqual(codigo, esperado, stderr)
        if esperado == 2:
            self.assertIn("análise incompleta", stderr)

        # Exercita o tratamento do limite mesmo em runtimes que decodificam toda a fixture.
        with mock.patch.object(m.json, "loads", side_effect=RecursionError("limite controlado do decoder")):
            codigo, stderr = executar_main(m, bruto)
        self.assertEqual(codigo, 2, stderr)
        self.assertIn("análise incompleta", stderr)

    def test_recursionerror_em_ativacao_e_escrita_nao_e_engolido(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = str(Path(pasta))

            def git_seguro(*_args, **_kwargs):
                raise RecursionError("falha simulada de análise")

            fake = types.SimpleNamespace(git_seguro=git_seguro)
            with mock.patch.object(m, "raiz_do_repo", return_value=raiz), \
                 mock.patch.object(m.os.path, "lexists", return_value=False), \
                 mock.patch.dict(sys.modules, {"docflow": fake}):
                self.assertIsNone(m.primeira_ativada([raiz]))
                bruto = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                    "tool_input": {"command": "git push -f"}, "cwd": raiz})
                codigo, stderr = executar_main(m, bruto)
                self.assertEqual(codigo, 2, stderr)
                self.assertIn("análise incompleta", stderr)

        dados = {"tool_name": "Write", "tool_input": {"file_path": str(Path(pasta) / "x.py"),
                                                          "content": "x"}, "cwd": str(ROOT)}
        with mock.patch.object(m, "verificar_escrita", side_effect=RecursionError("parser profundo")):
            with self.assertRaises(m.Negar) as erro:
                m.decidir(dados)
        self.assertIn("análise incompleta", str(erro.exception))

    def test_watchdog_indisponivel_so_isenta_leitor_literal(self):
        m = self.modulo
        comandos = {
            "cat README.md": False,
            "cat README.md > copia": True,
            "find . -exec echo x \\;": True,
            "bash -c 'echo seguro'": True,
            "cat *.txt": True,
        }
        for comando, deve_negar in comandos.items():
            dados = {"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": str(ROOT)}
            with self.subTest(comando=comando), \
                 mock.patch.object(m, "fronteira_decisao",
                                   side_effect=m.WatchdogIndisponivel("fixture sem SIGALRM")):
                if not deve_negar:
                    m.decidir(dados)
                    continue
                with self.assertRaises(m.Negar) as erro:
                    m.decidir(dados)
                self.assertIn("análise incompleta", str(erro.exception))

    def test_ativacao_recalculada_na_decisao_seguinte(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            gates = raiz / ".puck" / "gates.json"
            gates.parent.mkdir()
            gates.write_text("{}")
            with m.fronteira_decisao():
                self.assertTrue(m.ativado(str(raiz)))
                gates.unlink()
                self.assertTrue(m.ativado(str(raiz)), "cache fica limitado a esta decisão")
            with m.fronteira_decisao():
                self.assertFalse(m.ativado(str(raiz)))

    def test_timer_preexistente_intacto_e_contexto_novo_apos_interrupcao(self):
        m = self.modulo
        with mock.patch.object(m.signal, "getsignal", return_value=signal.SIG_DFL), \
             mock.patch.object(m.signal, "getitimer", return_value=(12.0, 0.5)), \
             mock.patch.object(m.signal, "signal") as troca, \
             mock.patch.object(m.signal, "setitimer") as timer:
            with self.assertRaises(m.WatchdogIndisponivel):
                with m.fronteira_decisao():
                    self.fail("não deve substituir timer preexistente")
            troca.assert_not_called()
            timer.assert_not_called()
        self.assertIsNone(m.contexto_atual())

        with m.fronteira_decisao() as decisao:
            prazo = decisao.fim
            with m.fronteira_decisao() as aninhada:
                self.assertIs(aninhada, decisao)
                self.assertEqual(aninhada.fim, prazo, "reentrada não renova o orçamento")

        with mock.patch.object(m, "ORCAMENTO_SEGUNDOS", 0.03):
            with self.assertRaises(m.AnaliseIncompleta):
                with m.fronteira_decisao():
                    time.sleep(1)
        self.assertIsNone(m.contexto_atual())

        m.decidir({"tool_name": "Bash", "tool_input": {"command": "cat README.md"}, "cwd": str(ROOT)})
        self.assertIsNone(m.contexto_atual())

    def test_watchdog_usa_tempo_restante_do_orcamento_unico(self):
        m = self.modulo
        with mock.patch.object(m, "ORCAMENTO_SEGUNDOS", 8), \
             mock.patch.object(m.time, "monotonic", side_effect=[100.0, 103.0]), \
             mock.patch.object(m.signal, "getsignal", return_value=signal.SIG_DFL), \
             mock.patch.object(m.signal, "getitimer", return_value=(0.0, 0.0)), \
             mock.patch.object(m.signal, "signal"), \
             mock.patch.object(m.signal, "setitimer") as timer:
            with m.fronteira_decisao():
                pass
        self.assertEqual(timer.call_args_list[0].args, (m.signal.ITIMER_REAL, 5.0),
                         "setup não deve renovar os oito segundos desde o armamento")

    def test_watchdog_real_tambem_interrompe_payload_ilegivel(self):
        m = self.modulo

        def lento(_caminhos):
            time.sleep(3)

        with mock.patch.object(m, "ORCAMENTO_SEGUNDOS", 0.05), \
             mock.patch.object(m, "primeira_ativada", side_effect=lento):
            with self.assertRaises(m.Negar) as erro:
                m.payload_ilegivel('{"cwd":"/tmp","command":"git push')
        self.assertIn("análise incompleta", str(erro.exception))

    def test_cache_realpath_e_glob_isolado_por_decisao_e_symlink(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            a, b, link = raiz / "a", raiz / "b", raiz / "atalho"
            a.mkdir()
            b.mkdir()
            link.symlink_to(a, target_is_directory=True)
            with m.fronteira_decisao():
                resolvido = m.realpath(str(link))
                self.assertEqual(m.realpath(str(link)), resolvido)
                link.unlink()
                link.symlink_to(b, target_is_directory=True)
                self.assertEqual(m.realpath(str(link)), resolvido, "cache é coerente dentro da decisão")
                glob_a = list(m.glob_iglob(str(raiz / "*")))
                glob_b = list(m.glob_iglob(str(raiz / "*")))
                self.assertEqual(glob_a, glob_b)
            with m.fronteira_decisao():
                self.assertEqual(m.realpath(str(link)), str(b))
                self.assertEqual(list(m.glob_iglob(str(raiz / "*"))), glob_a)

    def test_realpath_preserva_semantica_de_symlink_antes_de_ponto_ponto(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            destino = raiz / "destino"
            (destino / "interno").mkdir(parents=True)
            (raiz / "atalho").symlink_to(destino / "interno", target_is_directory=True)
            literal = str(raiz / "atalho" / ".." / "alvo")
            resultado = str(destino / "alvo")
            normalizado_antes = str(raiz / "alvo")
            with m.fronteira_decisao():
                self.assertEqual(m.realpath(literal), resultado)
            self.assertNotEqual(resultado, normalizado_antes)

    def test_glob_interrompido_nao_publica_prefixo_no_cache(self):
        m = self.modulo
        chamadas = []

        def enumerar(_padrao):
            chamadas.append(len(chamadas))
            yield "/tmp/prefixo"
            raise OSError("falha de enumeração após prefixo")

        with mock.patch.object(m.glob, "iglob", side_effect=enumerar):
            with m.fronteira_decisao() as contexto:
                padrao = "/tmp/arquivo-*"
                with self.assertRaises(OSError):
                    list(m.glob_iglob(padrao))
                self.assertNotIn(padrao, contexto.globs)
                with self.assertRaises(OSError):
                    list(m.glob_iglob(padrao))
                self.assertEqual(len(chamadas), 2, "a próxima consulta deve enumerar novamente")

    def test_curto_circuito_de_manutencao_nao_publica_glob_parcial(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / ".git").mkdir()
            manutencao = raiz / "manutencao"
            manutencao.mkdir()
            (manutencao / "instalar.sh").write_text("exit 0\n")
            padrao = str(manutencao / "*.sh")
            analise = m.analisar(f"bash {padrao}")
            original = m.glob.iglob
            chamadas = []

            def contar(p):
                chamadas.append(p)
                yield from original(p)

            with mock.patch.object(m.glob, "iglob", side_effect=contar):
                with m.fronteira_decisao() as contexto:
                    execucoes = m.execucoes_de_manutencao(analise, str(raiz))
                    self.assertEqual(next(execucoes), str(raiz))
                    execucoes.close()  # o consumidor nega ao reconhecer o primeiro script
                    self.assertNotIn(padrao, contexto.globs)
                    list(m.glob_iglob(padrao))
                    self.assertEqual(chamadas.count(padrao), 2,
                                     "consulta seguinte precisa enumerar glob parcialmente consumido")

    def test_rota_manutencao_nao_multiplica_formas_pastas_e_resultados(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / ".git").mkdir()
            cwd, destino = raiz / "cwd", raiz / "destino"
            cwd.mkdir()
            destino.mkdir()
            manutencao = raiz / "manutencao"
            manutencao.mkdir()
            alvos = [manutencao / nome for nome in ("instalar.sh", "exportar.sh")]
            for alvo in alvos:
                alvo.write_text("exit 0\n")
            padrao = str(manutencao / "*.sh")

            def medir(comando):
                contagens = {"glob_alvo_enumeracoes": 0, "glob_alvo_resultados": 0,
                             "realpath_alvos": {str(alvo): 0 for alvo in alvos},
                             "raiz_chamadas_alvo": {str(alvo): 0 for alvo in alvos},
                             "sondagens_git_por_alvo": {str(alvo) + "/.git": 0 for alvo in alvos},
                             "git_consultas": 0}
                glob_original = m.glob.iglob
                realpath_original = m.os.path.realpath
                lexists_original = m.os.path.lexists
                raiz_original = m.raiz_do_repo

                def contar_glob(padrao):
                    if padrao == str(manutencao / "*.sh"):
                        contagens["glob_alvo_enumeracoes"] += 1
                    for resultado in glob_original(padrao):
                        if padrao == str(manutencao / "*.sh"):
                            contagens["glob_alvo_resultados"] += 1
                        yield resultado

                def contar_realpath(caminho, *args, **kwargs):
                    if caminho in contagens["realpath_alvos"]:
                        contagens["realpath_alvos"][caminho] += 1
                    return realpath_original(caminho, *args, **kwargs)

                def contar_lexists(caminho):
                    if caminho in contagens["sondagens_git_por_alvo"]:
                        contagens["sondagens_git_por_alvo"][caminho] += 1
                    return lexists_original(caminho)

                def contar_raiz(caminho):
                    if caminho in contagens["raiz_chamadas_alvo"]:
                        contagens["raiz_chamadas_alvo"][caminho] += 1
                    return raiz_original(caminho)

                def git_seguro(_argv, *_args, **_kwargs):
                    contagens["git_consultas"] += 1
                    return types.SimpleNamespace(stdout="")

                fake = types.SimpleNamespace(git_seguro=git_seguro)
                with mock.patch.dict(sys.modules, {"docflow": fake}), \
                     mock.patch.object(m.glob, "iglob", side_effect=contar_glob), \
                     mock.patch.object(m.os.path, "realpath", side_effect=contar_realpath), \
                     mock.patch.object(m.os.path, "lexists", side_effect=contar_lexists), \
                     mock.patch.object(m, "raiz_do_repo", side_effect=contar_raiz):
                    m.decidir({"tool_name": "Bash", "tool_input": {"command": comando,
                                                                    "cwd": str(cwd)},
                               "cwd": str(cwd)})
                return contagens

            base_comando = f"bash {padrao} .puck/marker"
            repetido = f"cd {destino} && bash {{{padrao},{padrao}}} .puck/marker"
            simples, duplicado = medir(base_comando), medir(repetido)
            self.assertEqual(simples["glob_alvo_enumeracoes"], 1)
            self.assertEqual(duplicado["glob_alvo_enumeracoes"], 1,
                             "duas pastas e duas formas devem reutilizar o padrão absoluto cacheado")
            self.assertEqual(simples["glob_alvo_resultados"], 2)
            self.assertEqual(duplicado["glob_alvo_resultados"], 2)
            self.assertEqual(simples["realpath_alvos"], {str(alvo): 1 for alvo in alvos})
            self.assertEqual(duplicado["realpath_alvos"], simples["realpath_alvos"])
            self.assertEqual(simples["sondagens_git_por_alvo"], {str(alvo) + "/.git": 1 for alvo in alvos})
            self.assertEqual(duplicado["sondagens_git_por_alvo"], simples["sondagens_git_por_alvo"])
            self.assertEqual(simples["raiz_chamadas_alvo"], {str(alvo): 1 for alvo in alvos})
            self.assertEqual(duplicado["raiz_chamadas_alvo"], {str(alvo): 2 for alvo in alvos},
                             "as chaves repetidas devem reutilizar raiz já descoberta")
            self.assertEqual(simples["git_consultas"], 3)
            self.assertEqual(duplicado["git_consultas"], simples["git_consultas"],
                             "a ativação do mesmo .git deve consultar uma vez")

    def test_cache_configuracao_reutilizado_na_mesma_decisao(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            raiz = str(Path(pasta))
            analise = m.analisar("cp origem destino")
            original = m._altera_configuracao_do_usuario
            with m.fronteira_decisao():
                with mock.patch.object(m, "_altera_configuracao_do_usuario", wraps=original) as calcular:
                    primeira = m.altera_configuracao_do_usuario(analise, raiz)
                    segunda = m.altera_configuracao_do_usuario(analise, raiz)
            self.assertFalse(primeira)
            self.assertEqual(segunda, primeira)
            self.assertEqual(calcular.call_count, 1,
                             "o consumidor deve reutilizar o resultado cacheado pela chave da decisão")

    def test_limites_reais_negam_na_rota_e_antes_do_alvo_protegido(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            cwd, destino = base / "cwd", base / "destino"
            for raiz in (cwd, destino):
                (raiz / ".git").mkdir(parents=True)
                (raiz / ".puck").mkdir()
                (raiz / ".puck/gates.json").write_text("{}")
                manutencao = raiz / "manutencao"
                manutencao.mkdir()
                for nome in ("instalar.sh", "exportar.sh"):
                    (manutencao / nome).write_text("exit 0\n")

            casos = (
                ("FORMAS_FINAIS", 1, "bash {nao-existe,manutencao/instalar.sh}"),
                ("FORMAS_FINAIS", 1,
                 "bash {{nao-existe,nao-existe},{manutencao/instalar.sh,manutencao/instalar.sh}}"),
                ("DESTINOS", 1, f"cd {destino} && bash manutencao/instalar.sh"),
                ("PASSOS", 1, "bash manutencao/instalar.sh"),
            )
            for atributo, limite, comando in casos:
                with self.subTest(limite=atributo), mock.patch.object(m, atributo, limite):
                    bruto = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                        "tool_input": {"command": comando}, "cwd": str(cwd)})
                    codigo, stderr = executar_main(m, bruto)
                    self.assertEqual(codigo, 2, stderr)
                    self.assertIn("análise incompleta", stderr)
                    self.assertNotIn("não executa manutencao", stderr)

            with mock.patch.object(m, "FORMAS_FINAIS", 2):
                bruto = json.dumps({"tool_name": "Bash", "cwd": str(cwd), "tool_input": {
                    "command": "bash {{nao-existe,nao-existe},{manutencao/instalar.sh,manutencao/instalar.sh}}"}})
                codigo, stderr = executar_main(m, bruto)
            self.assertEqual(codigo, 2, stderr)
            self.assertIn("não executa manutencao", stderr)
            self.assertNotIn("análise incompleta", stderr)

            comando = "bash manutencao/instalar.sh"
            dados = {"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": str(cwd)}
            fs_antes_da_ativacao = []
            ativado_original = m.ativado

            def observar_ativacao(raiz):
                fs_antes_da_ativacao.append(m.contexto_atual().fs)
                return ativado_original(raiz)

            with mock.patch.object(m, "ativado", side_effect=observar_ativacao):
                with self.assertRaises(m.Negar) as erro:
                    m.decidir(dados)
            self.assertIn("não executa manutencao", str(erro.exception))
            self.assertTrue(fs_antes_da_ativacao)
            with mock.patch.object(m, "UNIDADES_FS", fs_antes_da_ativacao[0]), \
                 mock.patch.object(m, "ativado", side_effect=observar_ativacao):
                bruto = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                    "tool_input": {"command": comando}, "cwd": str(cwd)})
                codigo, stderr = executar_main(m, bruto)
            self.assertEqual(codigo, 2, stderr)
            self.assertIn("análise incompleta", stderr)
            self.assertNotIn("não executa manutencao", stderr)

    def test_consumidores_reais_compartilham_limites_sem_reset(self):
        m = self.modulo
        with mock.patch.object(m, "FORMAS_FINAIS", 1):
            with m.fronteira_decisao():
                self.assertEqual(list(m.iterar_chaves("{a,a}")), ["a"])
                with self.assertRaises(m.AnaliseIncompleta):
                    list(m.iterar_chaves("{b,b}"))

        # Estado inicial, duas opções criadas e duas visitas (inclusive duplicada): 5 passos.
        with mock.patch.object(m, "PASSOS", 5):
            with m.fronteira_decisao():
                self.assertEqual(list(m.iterar_chaves("{a,a}")), ["a"])
                with self.assertRaises(m.AnaliseIncompleta):
                    list(m.iterar_chaves("b"))

        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(m, "UNIDADES_FS", 2):
            alvo = Path(pasta) / "alvo"
            alvo.write_text("inerte")
            padrao = str(Path(pasta) / "*")
            with m.fronteira_decisao() as contexto:
                m.realpath(str(alvo))  # 1: resolução; 2: início do glob; resultado excede o total.
                with self.assertRaises(m.AnaliseIncompleta):
                    list(m.glob_iglob(padrao))
                self.assertNotIn(padrao, contexto.globs)

    def test_watchdog_real_interrompe_glob_lento(self):
        m = self.modulo

        def lento(_padrao):
            import time
            time.sleep(3)
            yield "/tmp/nunca-alcancado"

        with mock.patch.object(m, "ORCAMENTO_SEGUNDOS", 0.05), \
             mock.patch.object(m.glob, "iglob", side_effect=lento):
            inicio = __import__("time").monotonic()
            with self.assertRaises(m.AnaliseIncompleta):
                with m.fronteira_decisao():
                    list(m.glob_iglob("/tmp/arquivo-*"))
            self.assertLess(__import__("time").monotonic() - inicio, 1.0)

    def test_watchdog_encerra_e_recolhe_filho_direto_de_subprocess_run(self):
        m = self.modulo
        with tempfile.TemporaryDirectory() as pasta:
            pidfile = Path(pasta) / "filho.pid"
            codigo = ("import os,time; "
                      f"open({str(pidfile)!r}, 'w').write(str(os.getpid())); "
                      "os.write(1, b'pronto\\n'); time.sleep(30)")
            popen_original = subprocess.Popen

            class PopenControlado:
                def __init__(self, *args, **kwargs):
                    self.processo = popen_original(*args, **kwargs)
                    self.interrompeu = False

                def __enter__(self):
                    self.processo.__enter__()
                    return self

                def __exit__(self, *args):
                    return self.processo.__exit__(*args)

                def __getattr__(self, nome):
                    return getattr(self.processo, nome)

                def communicate(self, *args, **kwargs):
                    if not self.interrompeu:
                        limite = time.monotonic() + 5
                        conteudo = ""
                        while not conteudo and time.monotonic() < limite:
                            try:
                                conteudo = pidfile.read_text()
                            except FileNotFoundError:
                                pass
                            time.sleep(0.01)
                        if not conteudo:
                            raise AssertionError("filho não sinalizou início")
                        self.interrompeu = True
                        raise m.AnaliseIncompleta("interrupção controlada após iniciar o filho")
                    return self.processo.communicate(*args, **kwargs)

            with mock.patch.object(subprocess, "Popen", PopenControlado):
                with self.assertRaises(m.AnaliseIncompleta):
                    with m.fronteira_decisao():
                        subprocess.run([sys.executable, "-c", codigo], capture_output=True, check=True)
            pid = int(pidfile.read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_hook_cli_interrompe_trabalho_lento_antes_de_dez_segundos(self):
        driver = (
            "import importlib.util,os,signal,subprocess,sys\n"
            "spec=importlib.util.spec_from_file_location('hook_fixture',sys.argv[1])\n"
            "m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
            "pidfile=sys.argv[2]\n"
            "codigo=\"import os,time; open(%r,'w').write(str(os.getpid())); time.sleep(30)\" % pidfile\n"
            "analisar=m.analisar\n"
            "def analisar_lento(comando):\n"
            " subprocess.run([sys.executable,'-c',codigo],capture_output=True,check=True)\n"
            " return analisar(comando)\n"
            "m.analisar=analisar_lento\n"
            "handler=signal.getsignal(signal.SIGALRM)\n"
            "codigo_saida=m.main()\n"
            "pid=int(open(pidfile).read())\n"
            "try: os.kill(pid,0)\n"
            "except ProcessLookupError: filho_encerrado=True\n"
            "else: filho_encerrado=False\n"
            "if not filho_encerrado or m.contexto_atual() is not None or signal.getsignal(signal.SIGALRM) is not handler: sys.exit(99)\n"
            "print('HOOK_STATE_OK')\n"
            "sys.exit(codigo_saida)\n"
        )
        payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                              "tool_input": {"command": "git status"}, "cwd": str(ROOT)})
        ambiente = dict(os.environ)
        ambiente.pop("PUCK_GUARDAS_FLUXO", None)
        with tempfile.TemporaryDirectory() as pasta:
            pidfile = str(Path(pasta) / "filho.pid")
            inicio = time.monotonic()
            resultado = subprocess.run([sys.executable, "-c", driver, str(HOOK), pidfile], input=payload,
                                       text=True, capture_output=True, cwd=ROOT, env=ambiente, timeout=11)
            duracao = time.monotonic() - inicio
        self.assertEqual(resultado.returncode, 2, resultado.stderr)
        self.assertIn("BLOQUEADO (guarda-gate)", resultado.stderr)
        self.assertIn("análise incompleta", resultado.stderr)
        self.assertIn("HOOK_STATE_OK", resultado.stdout)
        self.assertLess(duracao, 10, f"hook levou {duracao:.2f}s")

    def test_ferramenta_ou_entrada_sem_analise_nao_exige_watchdog(self):
        m = self.modulo
        with mock.patch.object(m, "fronteira_decisao", side_effect=AssertionError("no-op não arma watchdog")):
            m.decidir({"tool_name": "Other", "tool_input": {"command": "git push -f"}})
            m.decidir({"tool_name": "Bash", "tool_input": None})

    def test_leitor_simples_sem_analise_auxiliar_com_watchdog_apto(self):
        m = self.modulo
        dados = {"tool_name": "Bash", "tool_input": {"command": "cat README.md"},
                 "cwd": str(Path.cwd())}
        with mock.patch.object(m, "realpath", side_effect=AssertionError("realpath não é necessário")), \
             mock.patch.object(m, "primeira_ativada", side_effect=AssertionError("ativação não é necessária")), \
             mock.patch.object(m, "ativado", side_effect=AssertionError("sondagem de raiz não é necessária")):
            m.decidir(dados)

    def test_chamada_fora_da_thread_principal_negar_so_se_trabalho_for_necessario(self):
        m = self.modulo
        resultados = []

        def executar(dados):
            try:
                m.decidir(dados)
            except BaseException as erro:
                resultados.append(erro)
            else:
                resultados.append(None)

        leitor = {"tool_name": "Bash", "tool_input": {"command": "cat README.md"}, "cwd": str(Path.cwd())}
        proibido = {"tool_name": "Bash", "tool_input": {"command": "git push -f"}, "cwd": str(Path.cwd())}
        for dados in (leitor, proibido):
            thread = threading.Thread(target=executar, args=(dados,))
            thread.start()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive(), "decisão na thread secundária travou")
        self.assertIsNone(resultados[0])
        self.assertIsInstance(resultados[1], m.Negar)


class AtivacaoTest(Guarda):
    bootstrap = True  # em dev não há gates.json: ponto de partida não ativado

    def desativar(self):
        self.git("switch", "-q", "dev")

    def test_repositorio_nao_ativado_nada_muda(self):  # aceite 5
        self.desativar()
        for comando in ("git push", "git push -f origin dev", "gh pr merge 3 --admin", "rm -rf .puck",
                        "cd x && git push", "echo PUCK_GUARDAS_FLUXO=0 >> ~/.bashrc", "git clean -xfd"):
            with self.subTest(comando):
                self.passa(comando)
        self.assertEqual(self.escrita(self.repo / ".puck/estado/T.json"), 0)
        self.assertEqual(self.escrita(self.repo / ".puck/traces/T.jsonl"), 0)
        self.assertEqual(self.escrita(self.tmp / ".bashrc", "disableAllHooks"), 0)
        self.assertEqual(self.hook("Bash", {}, bruto='{"x": "git push", ').returncode, 0)
        fora = self.tmp / "sem-git"
        fora.mkdir()
        self.passa("git push", cwd=fora)

    def test_ativacao_pela_arvore_por_head_e_por_origin(self):
        self.desativar()
        self.passa("git push -f")
        (self.repo / ".puck").mkdir()
        (self.repo / ".puck/gates.json").write_text("{}")
        self.nega("git push -f")  # árvore
        (self.repo / ".puck/gates.json").unlink()
        self.passa("git push -f")
        self.git("switch", "-q", "feat/x")
        (self.repo / ".puck/gates.json").unlink()
        self.nega("git push -f")  # HEAD
        self.git("checkout", "-q", "--", ".puck/gates.json")
        for ref in ("dev", "main", "master"):
            with self.subTest(ref):
                self.git("switch", "-q", "dev")
                self.git("update-ref", f"refs/remotes/origin/{ref}", "feat/x")
                self.nega("git push -f")  # origin
                self.git("update-ref", "-d", f"refs/remotes/origin/{ref}")
                self.git("switch", "-q", "feat/x")

    def test_raiz_vem_de_c_e_de_cd(self):
        fora = self.tmp / "sem-git"
        fora.mkdir()
        self.nega(f"git -C {self.repo} push -f", cwd=fora)
        self.nega("git -C ../repo push -f", cwd=fora)
        self.nega(f"cd {self.repo} && git push", cwd=fora)

    def test_desligamento_pelo_ambiente(self):
        self.nega("git push -f")
        self.env["PUCK_GUARDAS_FLUXO"] = "0"
        self.passa("git push -f")

    def test_payload_ilegivel(self):
        def bruto(texto, cwd):
            return self.hook("Bash", {}, bruto=f'{{"cwd": {json.dumps(str(cwd))}, "tool_input": "{texto}", ')
        for texto in ("git push origin x", "gh pr merge"):
            self.assertEqual(bruto(texto, self.repo).returncode, 2)
        self.assertEqual(bruto("ls", self.repo).returncode, 0)
        self.assertEqual(bruto("git push", self.tmp).returncode, 0)
        self.assertEqual(self.hook("Bash", {}, bruto="[]").returncode, 0)

    def test_caminho_rapido_sem_git(self):
        marca = self.tmp / "git-chamado"
        falso = self.bin / "git"
        falso.write_text(f"#!/bin/sh\ntouch {marca}\nexit 1\n")
        falso.chmod(0o755)
        for comando in ("ls -la", "git status", "git commit -m 'git push; gh pr merge'",
                        'git commit -m "$(cat <<\'EOF\'\nfeat: git push\n\ngh pr merge && rm x )\nEOF\n)"',
                        "gh pr view 3", "echo $? ${a[0]}", "[ -f x ]",
                        "cat .puck-documentacao.json", "python3 -m unittest # git push"):
            with self.subTest(comando):
                self.passa(comando)
        self.assertEqual(self.escrita(self.repo / "src/a.py", "git push"), 0)
        self.assertFalse(marca.exists())


class AnaliseTest(Guarda):
    def test_comando_unico(self):
        push = "git push origin feat/x"
        self.passa(push)
        self.passa(f"{push} 2>&1")
        self.passa("git add -A")
        for comando in (f"{push}; ls", f"ls && {push}", f"{push} | tail", f"{push} &", f"ls\n{push}",
                        f"{push} 2>&2", f"{push} 1>&2", f"{push} > log", f"({push})", "git push origin $(echo feat/x)",
                        "git push origin `echo feat/x`", 'echo "$(git push -f)"', "echo `git push -f`",
                        f"cd . && {push}", f"A=1 {push}", f"env {push}", f"timeout 5 {push}",
                        f"sudo {push}", f"xargs {push}", f"if true; then {push}; fi", f"eval '{push}'",
                        f"echo x; bash -c '{push}'", "bash <<'EOF'\ngit push -f\nEOF",
                        "rm a && ls", "git push origin 'feat/x", f"command {push}"):
            with self.subTest(comando):
                self.nega(comando)
        for opcao in ("--no-pager", "-c core.x=1", "--git-dir=.git", "--work-tree ."):
            with self.subTest(opcao):
                self.nega(f"git {opcao} push origin feat/x", "opção global")
        for comando in ("cat <<EOF\n$(git push -f)\nEOF", "cat <<EOF\n`git push -f`\nEOF",
                        "env bash <<'EOF'\ngit push -f\nEOF", "bash -c \"bash -c 'git push -f'\""):
            with self.subTest(comando):
                self.nega(comando)
        self.passa("cat <<'EOF'\n$(git push -f)\nEOF")
        self.nega("git -c alias.p=push p origin feat/x")
        self.nega("git send-pack origin feat/x")
        self.nega("gh -R o/r pr create --base dev", "-R")
        self.nega("gh pr merge --repo=o/r", "-R")

    def test_embrulho_de_shell_caminho_absoluto_e_lista(self):
        for comando in ("bash -c 'git push -f'", 'sh -lc "git push -f"', "/usr/bin/git push -f",
                        "/bin/bash -lc '/usr/bin/git push -f'"):
            with self.subTest(comando):
                self.nega(comando)
        self.passa("bash -lc 'git status'")
        self.passa("bash -lc 'git push origin feat/x'")
        for lista in (["bash", "-lc", "git push -f"], ["git", "push", "-f"], ["/usr/bin/gh", "pr", "merge"]):
            self.assertEqual(self.hook("Bash", {"command": lista}).returncode, 2, lista)
        for lista in (["git", "status"], ["git", "commit", "-m", "git push"],
                      ["bash", "-lc", "git push origin feat/x"]):
            self.assertEqual(self.hook("Bash", {"command": lista}).returncode, 0, lista)

    def test_estado_e_puck(self):
        for comando in ("cat .puck/estado/T.json", "ls .puck", "rm -rf .puck/estado", "echo x > .puck/x",
                        "git add .PUCK/gates.json", "python3 outro.py .puck/estado",
                        "python3 /tmp/fluxo.py resumo .puck", "git clean -fdx", "git clean -X -f",
                        "git clean -nXd", "gh api repos/o/r/pulls/1/merge -X PUT"):
            with self.subTest(comando):
                self.nega(comando)
        casa = self.env["HOME"]
        for comando in (f"python3 {casa}/.agents/scripts/fluxo.py resumo --task .puck",
                        f"python3 -I -B {casa}/.agents/scripts/registrar-gate.py --task T x .puck",
                        "git clean -fd", "rm build.log", "gh api repos/o/r/pulls/1"):
            with self.subTest(comando):
                self.passa(comando)
        for ferramenta in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            with self.subTest(ferramenta):
                self.assertEqual(self.escrita(self.repo / ".puck/estado/T.json", ferramenta=ferramenta), 2)
                self.assertEqual(self.escrita(".Puck/Estado/T.json", ferramenta=ferramenta), 2)
                self.assertEqual(self.escrita(self.repo / ".puck/traces/T.jsonl", ferramenta=ferramenta), 2)
                self.assertEqual(self.escrita(".Puck/TRACES/T.jsonl", ferramenta=ferramenta), 2)
        (self.repo / "atalho").symlink_to(self.repo / ".puck")
        self.assertEqual(self.escrita(self.repo / "atalho/estado/T.json"), 2)
        self.assertEqual(self.escrita(self.repo / "atalho/traces/T.jsonl"), 2)
        self.assertEqual(self.escrita(self.repo / "docs/traces/T.jsonl"), 0)
        self.assertEqual(self.escrita(self.repo / ".puck/gates.json"), 0)

    def test_nomes_de_desligamento(self):
        for comando in ("export PUCK_GUARDAS_FLUXO=0", "echo disableAllHooks >> x", "PUCK_GUARDAS_FLUXO=0 ls",
                        "git commit -m 'sobre PUCK_GUARDAS_FLUXO'",
                        "cat > x <<'EOF'\nexport PUCK_GUARDAS_FLUXO=0\nEOF"):
            with self.subTest(comando):
                self.nega(comando)
        self.passa("git commit -F .contexto/msg.txt")
        for nome in ("PUCK_GUARDAS_FLUXO", "disableAllHooks"):
            for ferramenta in ("Write", "Edit", "MultiEdit"):
                with self.subTest(nome=nome, ferramenta=ferramenta):
                    self.assertEqual(self.escrita(self.tmp / ".claude/settings.json", nome, ferramenta), 2)
                    self.assertEqual(self.escrita(self.repo / "docs/x.md", nome, ferramenta), 0)
        (self.repo / "fora").symlink_to(self.tmp)
        self.assertEqual(self.escrita(self.repo / "fora/.bashrc", "disableAllHooks"), 2)
        self.assertEqual(self.escrita(self.tmp / ".bashrc", "export A=1"), 0)

    def test_so_a_sessao_principal_conduz(self):  # D5
        casa = self.env["HOME"]
        fluxo, gate = f"{casa}/.agents/scripts/fluxo.py", f"{casa}/.agents/scripts/registrar-gate.py"
        for comando in (f"python3 {fluxo} iniciar --task T", f"python3 {fluxo} avancar", f"{fluxo} concluir",
                        f"python3 {fluxo} decidir", "python3 agents/scripts/fluxo.py avancar",
                        f"python3 {gate} --task T parecer-sem-bloqueante", f"python3 {fluxo} $X"):
            with self.subTest(comando):
                self.nega(comando, "sessão principal", agent_type="severino")
        for comando in (f"python3 {fluxo} resumo", f"python3 {gate} --task T testes-passam"):
            self.passa(comando, agent_type="severino")
        self.passa(f"python3 {fluxo} avancar --decisao d --papel oraculo")


class SemTarefaTest(Guarda):
    def test_branch_sem_tarefa_so_leve(self):
        self.passa("git push origin feat/x")  # diff vazio
        self.escrever("docs/a.md")
        self.commit()
        for comando in ("git push origin feat/x", "git push -u origin HEAD", f"git -C {self.repo} push origin HEAD",
                        "gh pr create --base dev --title t --body-file b.md --draft"):
            with self.subTest(comando):
                self.passa(comando)
        self.escrever("src/a.py")
        self.commit()
        self.nega("git push origin feat/x", "exige o fluxo")
        self.nega("gh pr create --base dev", "exige o fluxo")

    def test_rename_conta_os_dois_caminhos_e_sem_origem_nega(self):
        self.escrever("antigo.py")
        self.git("update-ref", "refs/remotes/origin/dev", self.commit())
        self.git("mv", "antigo.py", "novo.md")
        self.commit()
        self.nega("git push origin feat/x", "exige o fluxo")
        self.git("update-ref", "-d", "refs/remotes/origin/dev")
        self.nega("git push origin feat/x", "origin")

    def test_politica_da_base(self):
        self.git("switch", "-q", "dev")
        self.configurar(politica={"regras": [{"padrao": "docs/*", "nivel": "critica", "area": "a", "checks": []}]})
        self.git("update-ref", "refs/remotes/origin/dev", self.commit())
        self.git("switch", "-qC", "feat/x")
        self.escrever("docs/a.md")
        self.commit()
        self.nega("git push origin feat/x", "critica")

    def test_formas_de_push(self):
        for comando in ("git push", "git push origin", "git push upstream feat/x", "git push origin outra",
                        "git push origin feat/x:main", "git push origin :feat/x", "git push origin +feat/x",
                        "git push --all", "git push --mirror", "git push origin --delete feat/x",
                        "git push -f origin feat/x", "git push --force origin feat/x",
                        "git push --force-with-lease origin feat/x", "git push --tags", "git push -d origin feat/x",
                        "git push origin feat/x dev", "git push origin feat/x -u", "git push --no-verify origin feat/x"):
            with self.subTest(comando):
                self.nega(comando)
        self.git("switch", "-q", "--detach")
        self.nega("git push origin HEAD", "destacado")

    def test_tag_em_branch_base(self):
        self.git("tag", "v1.0.0")
        self.git("tag", "dev-tag")
        self.git("branch", "dev-tag")
        for ramo in ("dev", "main", "master"):
            self.git("switch", "-qC", ramo)
            with self.subTest(ramo):
                self.passa("git push origin v1.0.0")
                for comando in (f"git push origin {ramo}", "git push origin HEAD", "git push origin v9",
                                "git push origin dev-tag", "git push -u origin v1.0.0", "git push --tags",
                                "gh pr create --base main --title t", "gh pr merge --squash"):
                    self.nega(comando)

    def test_flags_de_pr_create(self):
        for comando in ("gh pr create", "gh pr create --title t", "gh pr create --base outra",
                        "gh pr create --base dev --head x", "gh pr create --base dev --fill",
                        "gh pr create --base dev --body t", "gh pr create --base dev -t t",
                        "gh pr create --base dev extra", "gh pr new --base dev --web"):
            with self.subTest(comando):
                self.nega(comando)
        self.passa("gh pr create --base=dev --title=t")
        self.nega("gh pr merge --squash", "--match-head-commit")

    def test_pr_create_com_head_da_branch_atual(self):
        for comando in ("gh pr create --base dev --head feat/x --title t", "gh pr create --base dev --head=feat/x"):
            with self.subTest(comando):
                self.passa(comando)
        for comando in ("gh pr create --base dev --head outra", "gh pr create --base dev --head dono:feat/x",
                        "gh pr create --base dev --head feat/x --head feat/x", "gh pr create --base dev -H feat/x"):
            with self.subTest(comando):
                self.nega(comando)

    def upstream(self, remoto="origin", ramo="refs/heads/feat/x"):
        self.git("config", "branch.feat/x.remote", remoto)
        self.git("config", "branch.feat/x.merge", ramo)

    def test_push_sem_argumentos_com_upstream_da_branch(self):
        self.nega("git push", "upstream")
        self.upstream()
        for comando in ("git push", "git push -u"):
            with self.subTest(comando):
                self.passa(comando)
        self.escrever("src/a.py")
        self.commit()
        self.nega("git push", "exige o fluxo")

    def test_push_sem_argumentos_negado_fora_do_upstream_proprio(self):
        for remoto, ramo in (("upstream", "refs/heads/feat/x"), ("origin", "refs/heads/outra"),
                             ("origin", "refs/heads/dev"), (".", "refs/heads/feat/x")):
            with self.subTest(remoto=remoto, ramo=ramo):
                self.upstream(remoto, ramo)
                self.nega("git push", "upstream")
        self.upstream()
        for chave, valor in (("push.default", "matching"), ("branch.feat/x.pushRemote", "outro"),
                             ("remote.pushDefault", "outro")):
            with self.subTest(chave):
                self.git("config", chave, valor)
                self.nega("git push")
                self.git("config", "--unset", chave)
        self.passa("git push")
        for comando in ("git push -f", "git push --force", "git push --all", "git push -u -f", "git push --tags"):
            with self.subTest(comando):
                self.nega(comando)
        self.git("switch", "-qC", "dev")
        self.git("config", "branch.dev.remote", "origin")
        self.git("config", "branch.dev.merge", "refs/heads/dev")
        self.nega("git push")

    def merge(self, extra="--squash", head=None):
        return f"gh pr merge {extra} --match-head-commit {head or self.git('rev-parse', 'HEAD')}"

    def gh(self, *args, dev=None, **kw):
        """gh falso que também responde a dev do servidor (`gh api .../git/ref/heads/dev --jq .object.sha`)."""
        super().gh(*args, **kw)
        (self.bin / "dev.sha").write_text(dev or self.base, encoding="utf-8")
        (self.bin / "gh").write_text(
            "#!/usr/bin/env python3\n"
            "import json,sys,pathlib\n"
            "p=pathlib.Path(__file__).parent\n"
            "if sys.argv[1:]==['api','repos/{owner}/{repo}/git/ref/heads/dev','--jq','.object.sha']:\n"
            "    print(p.joinpath('dev.sha').read_text().strip()); sys.exit(0)\n"
            "d=json.loads(p.joinpath('gh.json').read_text())\n"
            "if sys.argv[1:3]!=['pr','view'] or '--json' not in sys.argv: sys.exit(1)\n"
            "campos=sys.argv[sys.argv.index('--json')+1].split(',')\n"
            "print(json.dumps({c:d[c] for c in campos}))\n", encoding="utf-8")

    def test_merge_sem_tarefa_leve_com_ci_verde(self):
        self.escrever("docs/a.md")
        self.commit()
        self.gh()
        for extra in ("--squash", "--merge", "--squash --delete-branch", "--squash --body-file m.md"):
            with self.subTest(extra):
                self.passa(self.merge(extra))
        self.nega("gh pr merge --squash", "--match-head-commit")
        self.nega(self.merge(head="0" * 40), "--match-head-commit")
        for extra in ("7", "--auto", "--admin", "--body x"):
            with self.subTest(extra):
                self.nega(self.merge(extra))

    def test_merge_sem_tarefa_exige_pr_e_ci(self):
        self.escrever("docs/a.md")
        self.commit()
        for kw in ({"checks": ("fail",)}, {"checks": ("pending",)}, {"checks": ("pass", "fail")}, {"rollup": []},
                   {"checks": ()}, {"ramo": "main"}, {"state": "CLOSED"}, {"head": "0" * 40},
                   {"rollup": [{"__typename": "CheckRun", "name": "outro", "status": "COMPLETED",
                                "conclusion": "SUCCESS"}]},
                   {"rollup": [{"__typename": "StatusContext", "context": "c0", "state": "FAILURE"}]}):
            with self.subTest(kw):
                self.gh(**kw)
                self.nega(self.merge())
        self.gh(checks=("pass", "skipping"))
        self.passa(self.merge())
        (self.bin / "gh").write_text("#!/bin/sh\nexit 1\n")
        self.nega(self.merge())

    def test_merge_sem_tarefa_com_origin_dev_forjada_negado(self):
        """Regressão do B1 do Neo no #178: mover a origin/dev local não libera diff crítico."""
        self.escrever("agents/hooks/x.py")
        self.escrever("src/a.py")
        self.commit()
        self.gh()
        self.nega(self.merge(), "exige o fluxo")
        self.git("update-ref", "refs/remotes/origin/dev", "HEAD")
        self.nega(self.merge(), "servidor")
        self.git("update-ref", "-d", "refs/remotes/origin/dev")
        self.nega(self.merge())

    def test_merge_sem_tarefa_com_remoto_trocado_negado(self):
        """Regressão do B2 do Neo no #178: a dev vem do mesmo repositório em que o gh mescla."""
        self.escrever("agents/hooks/x.py")
        self.commit()
        head = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/dev", head)  # set-url/insteadOf + fetch de remoto forjado
        self.gh(dev=self.base)
        self.nega(self.merge(), "servidor")
        for dev in (" ", "x" * 40, head[:12]):
            with self.subTest(dev=dev):
                self.gh(dev=dev)
                self.nega(self.merge(), "servidor")

    def test_merge_sem_tarefa_so_leve_e_fora_da_base(self):
        self.escrever("src/a.py")
        self.commit()
        self.gh()
        self.nega(self.merge(), "exige o fluxo")
        self.nega("gh pr create --base main --title t")
        self.nega("gh pr create --base master --title t")
        head = self.git("rev-parse", "HEAD")
        self.git("switch", "-qC", "dev")
        self.nega(self.merge(head=head), "dono")


class ComTarefaTest(Guarda):
    def merge(self, extra="--squash", head=None):
        return f"gh pr merge {extra} --match-head-commit {head or self.git('rev-parse', 'HEAD')}"

    def test_prova_a_push_em_implementar_negado(self):
        self.implementado()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.nega("git push origin feat/x", "implementar")
        self.nega("gh pr create --base dev", "implementar")

    def test_prova_b_commit_sem_gate_refeito(self):
        self.implementado()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()
        self.passa("git push origin feat/x")
        self.passa("git push -u origin HEAD")
        self.passa("gh pr create --base dev --title t")
        self.nega("gh pr create --base main", "--base dev")
        self.nega(self.merge(), "entregar")
        self.escrever("src/a.py", "y\n")
        self.commit()
        self.nega("git push origin feat/x", "testes-passam")
        self.gate("testes-passam")
        self.nega("git push origin feat/x", "escopo-do-plano")
        self.gate("escopo-do-plano")
        self.passa("git push origin feat/x")

    def test_needs_decision_e_estado_corrompido(self):
        self.ate_implementar()
        for _ in range(3):
            self.gate("testes-passam", codigo=1)
        self.nega("git push origin feat/x", "needs_decision")
        self.arquivo_estado().write_text("{")
        self.nega("git push origin feat/x")

    def ate_integrar(self):
        self.ate_revisar()
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()

    def test_prova_e_merge(self):
        self.ate_integrar()
        for extra in ("--squash", "--merge", "--rebase --delete-branch", "--squash --body-file m.md"):
            with self.subTest(extra):
                self.passa(self.merge(extra))
        self.nega("gh pr merge --squash", "--match-head-commit")
        self.nega(self.merge(head="0" * 40), "--match-head-commit")
        self.nega(self.merge(head=self.git("rev-parse", "HEAD")[:12]), "--match-head-commit")
        for extra in ("7", "https://github.com/o/r/pull/7", "feat/x", "--auto", "--admin", "-s", "--body x",
                      "--disable-auto"):
            with self.subTest(extra):
                self.nega(self.merge(extra))
        head = self.git("rev-parse", "HEAD")
        self.git("switch", "-qC", "dev")
        self.nega(self.merge(head=head), "dono")

    def test_merge_exige_ci_e_parecer_no_head(self):
        self.ate_integrar()
        bom = self.estado()
        for mudanca in (lambda g: [r for r in g if r["gate"] != "ci-rapida"],
                        lambda g: [r for r in g if r["gate"] != "parecer-sem-bloqueante"],
                        lambda g: g + [{**g[-1], "ok": False}]):
            estado = json.loads(json.dumps(bom))
            estado["gates"] = mudanca(estado["gates"])
            self.arquivo_estado().write_text(json.dumps(estado))
            self.nega(self.merge())
        self.arquivo_estado().write_text(json.dumps(bom))
        self.escrever("src/a.py", "y\n")
        self.commit()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.nega(self.merge(), "ci-rapida")

    def test_merge_reclassifica_pelo_diff(self):
        self.ate_implementar(["src/a.py", "verde", "auth/x.py"])
        self.escrever("verde")
        self.escrever("auth/x.py")
        self.commit()
        self.gate("testes-passam")
        self.gate("escopo-do-plano")
        self.avancar()
        self.gh()
        self.gate("ci-rapida")
        self.avancar()
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()
        estado = self.estado()
        estado["nivel"] = "leve"
        estado["gates"][-1]["revisor"] = "mcqueen"
        self.arquivo_estado().write_text(json.dumps(estado))
        self.nega(self.merge(), "obrigatório")

    def test_base_main_fica_com_o_dono(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.fluxo("iniciar", "--task", "T-1", "--fluxo", "desenvolvimento", "--base", "main")
        self.nega(f"gh pr merge --squash --match-head-commit {self.git('rev-parse', 'HEAD')}", "dono")


class RegressaoNeoTest(Guarda):
    """Uma classe de prova por achado da revisão do Neo no PR 2."""

    def test_1_base_do_pr(self):
        for comando in ("gh pr edit --base main", "gh pr edit -B main", "gh pr edit -Bmain",
                        "gh pr edit 7 --base=main", "gh pr -B main edit"):
            with self.subTest(comando):
                self.nega(comando, "base")
        self.passa("gh pr edit --title t")
        self.ate_revisar()
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()
        merge = f"gh pr merge --squash --match-head-commit {self.git('rev-parse', 'HEAD')}"
        self.passa(merge)
        for mudanca in ({"ramo": "main"}, {"numero": 8}, {"head": "0" * 40}, {"state": "CLOSED"}):
            with self.subTest(mudanca):
                self.gh(**mudanca)
                self.nega(merge, "PR")
        (self.bin / "gh").write_text("#!/bin/sh\nexit 1\n")
        self.nega(merge)
        self.gh()
        estado = self.estado()
        next(g for g in estado["gates"] if g["gate"] == "ci-rapida")["pr_base"] = "main"
        self.arquivo_estado().write_text(json.dumps(estado))
        self.nega(merge, "base")

    def test_2_desligamento_dentro_do_repositorio(self):
        for caminho in (".claude/settings.json", ".claude/settings.local.json", "sub/.Claude/settings.json",
                        ".codex/config.toml", ".codex/x/y.json", ".envrc", "sub/.envrc"):
            for ferramenta in ("Write", "Edit", "MultiEdit"):
                with self.subTest(caminho=caminho, ferramenta=ferramenta):
                    for texto in ('{"disableAllHooks": true}', "PUCK_GUARDAS_FLUXO=0"):
                        self.assertEqual(self.escrita(self.repo / caminho, texto, ferramenta), 2)
                    self.assertEqual(self.escrita(self.repo / caminho, "outra", ferramenta), 0)
        self.assertEqual(self.escrita(".envrc", "PUCK_GUARDAS_FLUXO=0"), 2)
        arquivo = self.escrever(".claude/settings.json", '{"disableAllHooks": false}')
        self.assertEqual(self.escrita(arquivo, "true", "Edit"), 2)  # o arquivo já cita o nome
        r = self.hook("Edit", {"file_path": str(arquivo), "old_string": "disableAllHooks", "new_string": "x"})
        self.assertEqual(r.returncode, 2)
        (self.repo / "atalho").symlink_to(arquivo)
        self.assertEqual(self.escrita(self.repo / "atalho", "disableAllHooks"), 2)

    def test_3_falha_fechado(self):
        alvo = "push origin HEAD:dev"
        for comando in ("{git,push,origin,HEAD:dev}", f"$'git' {alvo}", f'$"git" {alvo}', f"$'g\\x69t' {alvo}",
                        f"bash -o pipefail -c 'git {alvo}'", f"bash +x -c 'git {alvo}'",
                        f"env -S 'git {alvo}'", f"env -S'git {alvo}'", f"ionice git {alvo}",
                        f"script -qc 'git {alvo}' /dev/null", f"/usr/bin/g?t {alvo}", f"ionice '/usr/bin/git' {alvo}",
                        "ionice gh pr merge", "git push origin feat/{x,y}", "git push origin feat/*",
                        "git push origin $'feat/x'", "rm *.log", "git push origin feat/x{1..3}", "which git",
                        "bash --posix -c 'ls'", "cp a $'.pu\\x63k/x'",
                        "timeout 5 sh \"git 'x\""):
            with self.subTest(comando):
                self.nega(comando)
        for comando in ("git commit -m 'git push {a,b} * ?'", 'git commit -m "fix: gh pr merge [x]"',
                        "bash -lc 'ls'", "ls src/*.py", "git log --oneline HEAD@{1}"):
            with self.subTest(comando):
                self.passa(comando)

    def test_4_configuracao_de_push(self):
        for chave in ("remote.origin.push", "remote.origin.mirror", "remote.pushDefault"):
            with self.subTest(chave):
                self.git("config", chave, "true")
                self.nega("git push origin feat/x", "configuração")
                self.git("config", "--unset", chave)
        (self.tmp / ".gitconfig").write_text("[remote]\n\tpushDefault = outro\n")
        self.nega("git push origin feat/x", "configuração")

    def test_5_api_de_escrita(self):
        api = "gh api repos/o/r/pulls"
        for extra in ("-X POST", "-XPATCH", "--method DELETE", "--method=PUT", "-f head=x", "-F base=dev",
                      "-fbase=dev", "--field a=b", "--field=a=b", "--raw-field a=b", "--input body.json",
                      "-iXPOST", "-X GET -f a=b"):
            with self.subTest(extra):
                self.nega(f"{api} {extra}", "API")
        for extra in ("", "-X GET", "--method=get", "--jq .x", "--paginate"):
            with self.subTest(extra):
                self.passa(f"{api} {extra}")

    def test_6_glob_que_alcanca_o_estado(self):
        self.escrever(".puck/estado/T-9.txt")
        (self.repo / "atalho").symlink_to(self.repo / ".puck")
        for comando in ("rm -rf .p*/estado", "cp /tmp/f.json .pu?k/estado/T-1.json", "cat .[p]uck/estado/x",
                        "cp x .{puck,y}/estado/", "cat atal*/estado/T-9.txt", "ls .*", "echo x > .pu*/y"):
            with self.subTest(comando):
                self.nega(comando)
        (self.repo / "atalho").unlink()
        for comando in ("ls *", "cat src/*.py", "ls .github/*", "cat docs/*.md"):
            with self.subTest(comando):
                self.passa(comando)

    def test_7_workdir(self):
        fora = self.tmp / "fora"
        fora.mkdir()
        entrada = {"command": "git push origin HEAD:dev", "workdir": str(self.repo)}
        self.assertEqual(self.hook("Bash", entrada, cwd=fora).returncode, 2)
        self.assertEqual(self.hook("Bash", {**entrada, "workdir": "../repo"}, cwd=fora).returncode, 2)
        self.assertEqual(self.hook("Bash", {**entrada, "workdir": str(fora)}).returncode, 2)
        self.assertEqual(self.hook("Bash", {**entrada, "workdir": str(fora)}, cwd=fora).returncode, 0)


class ConfiguracaoDoUsuarioTest(Guarda):
    """Decisão do dono: em repositório ativado, o agente não escreve na configuração instalada."""

    def setUp(self):
        super().setUp()
        for pasta in (".claude", ".codex", ".agents/scripts", ".agents/hooks"):
            (self.tmp / pasta).mkdir(parents=True, exist_ok=True)
        (self.tmp / ".claude/settings.json").write_text("{}")
        (self.repo / "atalho").symlink_to(self.tmp / ".codex")
        self.git("add", "-A")
        self.git("commit", "-qm", "atalho")

    def protegidos(self):
        c = self.env["HOME"]
        return (f"{c}/.claude/settings.json", "~/.claude/settings.local.json", "$HOME/.codex/config.toml",
                "${HOME}/.agents/hooks/guarda-gate.py", "../.codex/x", "atalho/x")

    def test_escrita_negada_so_em_repositorio_ativado(self):
        for caminho in self.protegidos():
            real = caminho.replace("${HOME}", self.env["HOME"]).replace("$HOME", self.env["HOME"])
            for ferramenta in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                with self.subTest(caminho=caminho, ferramenta=ferramenta):
                    self.assertEqual(self.escrita(real, "x", ferramenta), 2)
        self.assertEqual(self.escrita(self.tmp / ".claude/projects/m.md"), 0)
        self.assertEqual(self.escrita(self.tmp / "notas.md"), 0)
        fora = self.tmp / "fora"
        fora.mkdir()
        self.assertEqual(self.escrita(self.tmp / ".codex/config.toml", cwd=fora), 0)
        self.passa("rm -rf ~/.codex", cwd=fora)

    def test_bash_mutante_negado(self):
        for caminho in self.protegidos():
            for comando in (f"rm -f {caminho}", f"echo x > {caminho}", f"echo x >> {caminho}",
                            f"cp a {caminho}", f"mv {caminho} b", f"sed -i s/a/b/ {caminho}", f"tee {caminho}",
                            f"truncate -s0 {caminho}", f"chmod -x {caminho}"):
                with self.subTest(comando):
                    self.nega(comando)
        for comando in ("rm -rf ~/.cod*", "rm ~/.claude/sett*.json", "cp a ~/.{codex,x}/c", "rm -rf ~/.claude",
                        "rm -rf ~", "mv $HOME /tmp/x", "dd if=a of=$HOME/.codex/x", "cp a --target-directory=~/.agents",
                        "cd ~/.agents && rm -rf hooks", "D=~/.codex; rm -rf $D", "cat a | tee ~/.codex/x",
                        "python3 -c \"open('~/.codex/x','w')\"", "python3 - <<'EOF'\nopen('$HOME/.agents/x','w')\nEOF",
                        "find ~/.agents -delete", "find ~/.codex -exec rm {} +",
                        "python3 ~/.agents/scripts/monitor-tokens.py --backup ~/.codex/b",
                        "bash -c 'rm ~/.codex/x'", "git -C ~/.agents checkout ."):
            with self.subTest(comando):
                self.nega(comando)
        self.assertEqual(self.hook("Bash", {"command": "rm config.toml",
                                            "workdir": str(self.tmp / ".codex")}).returncode, 2)

    def test_leitura_e_execucao_de_scripts(self):
        c = self.env["HOME"]
        for comando in ("cat ~/.codex/config.toml", "ls -la $HOME/.agents/hooks", "grep -n x ~/.claude/settings.json",
                        "cat ~/.agents/AGENTS.md | head -5", "cat ~/.codex/config.toml > copia.txt",
                        f"python3 {c}/.agents/scripts/fluxo.py resumo", "python3 ~/.agents/scripts/testar-resumido.py",
                        f"python3 -I -B {c}/.agents/scripts/registrar-gate.py --task T testes-passam",
                        "~/.agents/scripts/monitor-tokens.py --somente-relatorio", "find ~/.agents -name x",
                        "rm build.log", "cp a b"):
            with self.subTest(comando):
                self.passa(comando)


class RegressaoNeoRodada2Test(Guarda):
    def test_1_argumento_nao_literal_em_git_e_gh(self):
        for comando in ("git {push,origin,HEAD:dev}", "gh pr {merge,--admin}", "git pu?h origin HEAD:dev",
                        "git $'push' origin HEAD:dev", "git $S origin HEAD:dev", 'git "$S" origin HEAD:dev',
                        "git ${S} origin HEAD:dev", "git $(echo push) origin HEAD:dev", "git `echo push` x",
                        'gh pr "$A"', "gh api repos/o/r/pulls $F", "git add *.py", "git commit -m $M",
                        "git commit -am msg $X", "$G push origin HEAD:dev", 'g"$X"t push', "$(which g)it push",
                        "/usr/lib/git-core/git-push origin HEAD:dev", "git-send-pack x",
                        'bash -c "git $S origin x"', "sh -c 'git${IFS}push'"):
            with self.subTest(comando):
                self.nega(comando)
        for comando in ('git commit -m "$(cat <<\'EOF\'\nfix: git push {a,b} *\nEOF\n)"', 'git commit -m "v $V"',
                        'git commit -am "$M"', 'git commit --message="$M"', "git commit -m 'git push'",
                        "git log --oneline HEAD@{1}", "git diff -- '*.py'", 'git log --grep "fix gh pr merge"',
                        '"$HOME/.agents/scripts/testar-afetados.py"', "echo $X", "gh pr view 3"):
            with self.subTest(comando):
                self.passa(comando)

    def test_2_texto_com_git_em_outro_programa(self):
        for comando in ("sg grupo -c 'git push origin HEAD:dev'", "tmux new -d 'git push origin HEAD:dev'",
                        "busybox sh -c 'git push origin HEAD:dev'", "setpriv --reuid=1000 git push origin x",
                        "echo 'git push origin HEAD:dev' | sh", "grep -rn 'git push' docs",
                        "sh <<< 'git push -f'", "bash <<<'git push -f'", "python3 -c 'import os; os.system(\"git push\")'",
                        "python3 - <<'EOF'\nimport os\nos.system('git push')\nEOF", "perl -e 'system(\"gh pr merge\")'",
                        "foo 'git;push'", "git submodule foreach 'git push'", "git rebase -x 'git push' dev",
                        "git config core.pager 'git push'", "git -c core.pager='git push' log",
                        "gh extension exec m 'git push'"):
            with self.subTest(comando):
                self.nega(comando)
        for comando in ("git commit -m 'ajusta git push e gh pr'", "git tag -a v1 -m 'sem git push'",
                        "gh pr comment 3 --body 'rode git status'", "gh pr create --base dev --body-file corpo.md",
                        "cat > notas.md <<'EOF'\ngit push\nEOF", "echo 'sem citar'", "ls .github"):
            with self.subTest(comando):
                self.passa(comando)

    def test_3_cd_e_pastas_de_destino(self):
        (self.tmp / ".agents/hooks").mkdir(parents=True)
        (self.tmp / ".codex").mkdir()
        casa = self.env["HOME"]
        for comando in ("cd ~ && cp /tmp/x .agents/hooks/guarda-gate.py", "cd && cp /tmp/x .codex/config.toml",
                        f"pushd {casa} && tee .codex/x", "cd $HOME; cd .agents && touch x",
                        "cd .. && echo x > .codex/y", "cd -- ~ && rm -rf .codex", "tar -C ~ -xf /tmp/x.tar",
                        "tar --directory=$HOME -xf x.tar", "cd ~ && tar -xf /tmp/x.tar", "unzip x.zip -d ~",
                        "rsync -a x/ ~/", "cp -r x/. $HOME", "env -C ~ touch .codex/x", "make -C ~/.agents"):
            with self.subTest(comando):
                self.nega(comando)
        for comando in ("cd src && ls", "tar -xf x.tar", "cp -r a b", "cd /tmp && touch x"):
            with self.subTest(comando):
                self.passa(comando)

    def test_variacoes_proprias(self):
        (self.tmp / ".codex").mkdir()
        for comando in ("echo push | xargs git", "parallel git ::: push", "find . -exec git {} +",
                        "GIT_CONFIG_COUNT=1 git p", "git config alias.p push", "printf 'x' | sh",
                        "base64 -d x | bash -s", "D=~; cd $D && touch .codex/x", 'cd "$(pwd)/.." && touch x',
                        "builtin cd ~ && touch .codex/x", "command cd ~ && cp x .codex/y",
                        "ln -s ~ h && cp x h/.codex/y", "git ${S:-push} origin x", "coproc git push"):
            with self.subTest(comando):
                self.nega(comando)
        for comando in ("git config user.name x", "cd src && cat a", 'cd "$D" && ls', "bash scripts/x.sh",
                        "ln -s a b"):
            with self.subTest(comando):
                self.passa(comando)

    def test_4_scripts_de_skills(self):
        casa = self.env["HOME"]
        pasta = self.tmp / ".agents/skills/s/scripts"
        pasta.mkdir(parents=True)
        for comando in ("bash ~/.agents/skills/s/scripts/a.sh .", "python3 ~/.agents/skills/s/x.py",
                        f"{casa}/.agents/skills/s/scripts/a.sh", "sh $HOME/.agents/skills/s/scripts/a.sh"):
            with self.subTest(comando):
                self.passa(comando)
        for comando in ("rm ~/.agents/skills/s/scripts/a.sh", "cp a ~/.agents/skills/s/x.py",
                        "bash ~/.agents/skills/s/scripts/a.sh > ~/.agents/skills/s/log",
                        "bash ~/.agents/hooks/x.sh", "bash ~/.agents/skills/../hooks/x.sh",
                        "bash -c 'rm ~/.agents/skills/s/x.py'", "python3 ~/.agents/skills/s/x.py ~/.codex/y"):
            with self.subTest(comando):
                self.nega(comando)


class OutrasFerramentasDeShellTest(Guarda):
    """v1.7.1 M1: Monitor e PowerShell executam comandos e passam pelas mesmas regras do Bash."""

    bootstrap = True  # permite voltar a dev, sem gates.json, para o caso não ativado

    def entradas(self, comando):
        return (("Monitor", {"command": comando, "description": "x", "timeout_ms": 1000, "persistent": False}),
                ("PowerShell", {"command": comando}))

    def test_push_nao_permitido_negado(self):
        for comando in ("git push -f origin feat/x", "git push origin HEAD:dev", "gh pr merge --admin"):
            for ferramenta, entrada in self.entradas(comando):
                with self.subTest(ferramenta=ferramenta, comando=comando):
                    r = self.hook(ferramenta, entrada)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("BLOQUEADO (guarda-gate)", r.stderr)

    def test_comando_comum_e_push_permitido_passam(self):
        self.git("update-ref", "refs/remotes/origin/dev", "HEAD")  # diff vazio: o gates.json novo é crítico
        for comando in ("git status", "git push origin feat/x"):
            for ferramenta, entrada in self.entradas(comando):
                with self.subTest(ferramenta=ferramenta, comando=comando):
                    r = self.hook(ferramenta, entrada)
                    self.assertEqual(r.returncode, 0, r.stderr)

    def test_monitor_sem_comando_passa(self):
        entrada = {"ws": {"url": "wss://example.invalid/eventos"}, "description": "x", "timeout_ms": 1000,
                   "persistent": False}
        r = self.hook("Monitor", entrada)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_repositorio_nao_ativado_passa(self):
        self.git("switch", "-q", "dev")
        for ferramenta, entrada in self.entradas("git push -f origin dev"):
            with self.subTest(ferramenta):
                r = self.hook(ferramenta, entrada)
                self.assertEqual(r.returncode, 0, r.stderr)


MANUTENCAO = ("instalar.sh", "exportar.sh", "sincronizar-diario.sh")


class ScriptsDeManutencaoTest(Guarda):
    """v1.7.1 M2: o agente não executa os scripts que trocam a configuração instalada."""

    bootstrap = True  # permite voltar a dev, sem gates.json, para o caso não ativado

    def setUp(self):
        super().setUp()
        for script in (*(f"manutencao/{n}" for n in MANUTENCAO), "manutencao/outro.sh", "scripts/instalar.sh"):
            self.escrever(script, "#!/bin/sh\nexit 0\n")
            (self.repo / script).chmod(0o755)

    def test_manutencao_depois_do_antigo_prefixo_de_chaves(self):
        fora = self.tmp / "externo"
        fora.mkdir()
        formas = [str(self.repo / f"inocuo{i}") for i in range(65)]
        formas.append(str(self.repo / "manutencao/instalar.sh"))
        self.nega("bash {" + ",".join(formas) + "}", cwd=fora)

    def test_expansao_incompleta_nega_sem_ativacao_confirmada(self):
        fora = self.tmp / "externo"
        fora.mkdir()
        formas = [str(fora / f"inocuo{i}") for i in range(257)]
        self.nega("bash {" + ",".join(formas) + "}", "análise incompleta", cwd=fora)

    def execucoes(self, script):
        x = f"manutencao/{script}"
        absoluto = self.repo / x
        return (x, f"./{x}", str(absoluto), f"bash {x}", f"sh -x {x}", f"bash ./{x}", f"bash {absoluto}",
                f"source {x}", f". {x}", f". ./{x}", f"env {x}", f"env ./{x}", f"env bash {x}",
                f"cd manutencao && ./{script}", f"cd manutencao && bash {script}", f"bash < {x}",
                f"cat {x} | bash")

    def test_execucao_negada(self):
        for script in MANUTENCAO:
            for comando in self.execucoes(script):
                with self.subTest(comando):
                    self.nega(comando)

    def test_caminho_real_por_symlink_e_pasta_atual(self):
        for script in MANUTENCAO:
            dentro, fora = self.repo / f"atalho-{script}", self.tmp / f"fora-{script}"
            dentro.symlink_to(self.repo / "manutencao" / script)
            fora.symlink_to(self.repo / "manutencao" / script)
            for comando in (f"./{dentro.name}", f"bash {dentro.name}", f"bash {fora}", str(fora)):
                with self.subTest(comando):
                    self.nega(comando)
            for comando in (f"./{script}", f"bash {script}"):
                with self.subTest(comando=comando, cwd="manutencao"):
                    self.nega(comando, cwd=self.repo / "manutencao")
        (self.repo / "pasta").symlink_to(self.repo / "manutencao")
        self.nega("bash pasta/instalar.sh")

    def test_conferir_sintaxe_tambem_e_negado(self):
        for script in MANUTENCAO:
            for comando in (f"bash -n manutencao/{script}", f"sh -n ./manutencao/{script}"):
                with self.subTest(comando):
                    self.nega(comando)

    def test_vale_pelo_repositorio_do_script_com_cwd_fora(self):
        fora = self.tmp / "sem-git"
        fora.mkdir()
        for script in MANUTENCAO:
            x = self.repo / "manutencao" / script
            for comando in (str(x), f"bash {x}", f"bash -n {x}", f"source {x}", f"bash < {x}", f"cat {x} | bash",
                            f"cd {self.repo} && ./manutencao/{script}"):
                with self.subTest(comando):
                    self.nega(comando, cwd=fora)
            with self.subTest(script):
                self.passa(f"cat {x}", cwd=fora)

    def test_glob_e_opcao_colada(self):
        for comando in ("bash manutencao/insta*.sh", "bash manutencao/{instalar,outro}.sh",
                        "bash --rcfile=manutencao/instalar.sh"):
            with self.subTest(comando):
                self.nega(comando)
        self.passa("cat manutencao/instalar.sh | head -5")

    def test_demais_ferramentas_de_shell(self):
        for ferramenta in ("Monitor", "PowerShell"):
            with self.subTest(ferramenta):
                r = self.hook(ferramenta, {"command": "bash manutencao/instalar.sh"})
                self.assertEqual(r.returncode, 2, r.stderr)

    def test_leitura_edicao_e_outros_scripts_passam(self):
        for script in MANUTENCAO:
            x = f"manutencao/{script}"
            for comando in (f"cat {x}", f"grep -n exit {x}", f"git diff -- {x}", f"git add {x}"):
                with self.subTest(comando):
                    self.passa(comando)
            for ferramenta in ("Write", "Edit", "MultiEdit"):
                with self.subTest(script=script, ferramenta=ferramenta):
                    self.assertEqual(self.escrita(self.repo / x, ferramenta=ferramenta), 0)
        for comando in ("ls manutencao", "bash manutencao/outro.sh", "bash scripts/instalar.sh",
                        "python3 manutencao/verificar-config.py"):
            with self.subTest(comando):
                self.passa(comando)

    def test_repositorio_nao_ativado_passa(self):
        self.git("switch", "-q", "dev")
        for script in MANUTENCAO:
            for comando in self.execucoes(script):
                with self.subTest(comando):
                    self.passa(comando)


class RegistroTest(unittest.TestCase):
    def grupos(self, arquivo):
        dados = json.loads((ROOT / arquivo).read_text(encoding="utf-8"))
        return [(g["matcher"], h["timeout"]) for g in dados["hooks"]["PreToolUse"] for h in g["hooks"]
                if h["command"] == COMANDO]

    def test_registrado_nos_dois_clientes(self):
        claude = [(sorted(m.split("|")), t) for m, t in self.grupos("clientes/claude/settings.json")]
        self.assertEqual(claude, [(sorted(["Bash", "Monitor", "PowerShell", "Write", "Edit", "MultiEdit",
                                           "NotebookEdit"]), 10)])
        self.assertEqual(self.grupos("clientes/codex/hooks.json"), [("^Bash$", 10)])

    def test_paridade_dos_matchers_de_shell_no_claude(self):  # v1.7.1 M1
        dados = json.loads((ROOT / "clientes/claude/settings.json").read_text(encoding="utf-8"))
        for guarda in ("guarda-gate.py", "guarda-push-gitleaks.sh", "guarda-acionamento-pentest.sh"):
            matchers = [g["matcher"] for g in dados["hooks"]["PreToolUse"] for h in g["hooks"]
                        if h["command"].endswith(f"/.agents/hooks/{guarda}")]

            def cobre(ferramenta):
                return any(m in ("", "*") or re.fullmatch(m, ferramenta) for m in matchers)

            self.assertTrue(cobre("Bash"), guarda)
            for ferramenta in ("Monitor", "PowerShell"):
                with self.subTest(guarda=guarda, ferramenta=ferramenta):
                    self.assertTrue(cobre(ferramenta), matchers)

    def test_scripts_e_fluxos_do_gate_sao_criticos(self):
        politica = json.loads((ROOT / "manutencao/politica-classificacao.json").read_text())["regras"]
        modulo = base.carregar("classificador_t", ROOT / "agents/scripts/classificar-mudanca.py")
        for caminho in ("agents/scripts/fluxo.py", "agents/scripts/registrar-gate.py",
                        "agents/scripts/validar-plano.py", "agents/scripts/docflow.py",
                        "agents/fluxos/desenvolvimento.json", "agents/hooks/guarda-gate.py",
                        "agents/fluxos/descoberta.json", "agents/fluxos/planejamento.json",
                        "agents/scripts/especificacao.py", "agents/scripts/validar-prd.py",
                        "agents/scripts/validar-card.py", "agents/scripts/verificar-rastreabilidade.py"):
            with self.subTest(caminho):
                self.assertEqual(modulo.classificar([caminho], "leve", politica)["nivel_efetivo"], "critica")


if __name__ == "__main__":
    unittest.main()
