"""Contrato local da política de quadro; não acessa rede nem ferramentas MCP."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


AGENTS = Path(__file__).resolve().parents[2]
SCRIPT = AGENTS / "scripts" / "politica-quadro.py"
SHA = "a" * 40
SHA_OUTRO = "b" * 40
REPO = "acme/projeto"
UUID = "11111111-1111-4111-8111-111111111111"
ESTADOS = ["Planejado", "Refinando", "Pronto para iniciar", "Implementado",
           "Testado", "Entregue", "Bloqueado", "Cancelado"]


def bootstrap():
    return {
        "versao_esquema": 1,
        "acao": "configurar_projeto",
        "executor": "oraculo",
        "ator": "oraculo",
        "alvo": {"workspace_id": UUID, "projeto_id": None, "repositorio": None},
        "dados": {"nome": "Projeto exemplo", "identificador": "EXEMPLO",
                  "decisao_ref": "sintetico:decisao-1", "estados": ESTADOS.copy()},
    }


def conclusao(qa_autor="patrick-jane", qa_sha=SHA, check_estado="success"):
    """Pacote Testado→Entregue completo e inteiramente sintético."""
    return {
        "versao_esquema": 1, "acao": "transicionar", "executor": "oraculo",
        "ator": "sherlock",
        "alvo": {"workspace_id": UUID, "projeto_id": UUID, "repositorio": REPO,
                 "card_id": "T-001", "external_id": f"{REPO}:docs/cards/T-001.md",
                 "plane_id": UUID, "estado_atual": "Testado",
                 "git": {"repositorio": REPO, "pr_numero": 7, "sha": SHA,
                         "referencia": "sintetico:pr-7"}},
        "dados": {
            "destino": "Entregue", "evento": "aceite_registrado", "motivo": None,
            "evento_ref": "sintetico:aceite-1", "executores": ["severino"],
            "provas": {
                "sha": SHA,
                "criterios": [{"id": "CA-1", "resultado": "atendido",
                               "referencia": "sintetico:criterio-1"}],
                "evidencias": ["sintetico:evidencia-1"],
                "ci": {"repositorio": REPO, "sha": SHA, "referencia": "sintetico:ci-1",
                       "checks_exigidos": ["unit"],
                       "checks": [{"nome": "unit", "estado": check_estado,
                                   "referencia": "sintetico:check-1"}]},
                "qa": {"autor": qa_autor, "sha": qa_sha, "resultado": "aprovado",
                       "escopo": "execução sintética", "execucao_ref": "sintetico:run-1",
                       "referencia": "sintetico:qa-1"},
                "revisoes_exigidas": ["neo"],
                "revisoes": [{"autor": "neo", "sha": SHA, "resultado": "aprovado",
                              "referencia": "sintetico:review-1"}],
                "aceite": {"autor": "sherlock", "sha": SHA, "resultado": "aprovado",
                           "referencia": "sintetico:aceite-2"},
                "politica_ref": "sintetico:politica-1",
            },
        },
    }


def transicao_merge_dev():
    pacote = conclusao()
    pacote["alvo"]["estado_atual"] = "Pronto para iniciar"
    pacote["dados"].update(destino="Implementado", evento="merge_dev", motivo=None,
                            evento_ref="sintetico:merge-dev", executores=["severino"],
                            provas={"sha": SHA, "evidencias": ["sintetico:implementacao"],
                                    "merge": {"repositorio": REPO, "pr_numero": 7, "base": "dev",
                                              "sha_merge": SHA, "referencia": "sintetico:merge",
                                              "mesclado": True}})
    return pacote


def json_bytes(pacote):
    return json.dumps(pacote, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class ClassificacaoCriticaTest(unittest.TestCase):
    def test_script_da_politica_e_controle_critico(self):
        classificador_path = AGENTS / "scripts" / "classificar-mudanca.py"
        spec = importlib.util.spec_from_file_location("classificador_mudanca", classificador_path)
        classificador = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(classificador)
        politica = classificador.ler_politica(AGENTS.parent / "manutencao" / "politica-classificacao.json")
        resultado = classificador.classificar(["agents/scripts/politica-quadro.py"], "leve", politica)
        self.assertEqual(resultado["nivel_efetivo"], "critica", resultado)


class PoliticaQuadroTest(unittest.TestCase):
    def setUp(self):
        if not SCRIPT.is_file():
            self.skipTest("política ainda não implementada; RED verificado por ImplementacaoDisponivelTest")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def executar(self, pacote=None, *args, raw=None, timeout=5):
        entrada = self.dir / "pacote.json"
        if raw is None:
            entrada.write_bytes(json_bytes(pacote if pacote is not None else bootstrap()))
        else:
            entrada.write_bytes(raw)
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "--entrada", str(entrada), *args],
                              capture_output=True, text=True, timeout=timeout)

    def assert_decisao(self, pacote, code, decisao, codigo):
        resultado = self.executar(pacote)
        self.assertEqual(resultado.returncode, code, resultado.stdout + resultado.stderr)
        saida = json.loads(resultado.stdout)
        self.assertEqual(set(saida), {"versao_esquema", "decisao", "codigo", "motivos"})
        self.assertEqual(saida["versao_esquema"], 1)
        self.assertEqual(saida["decisao"], decisao)
        self.assertEqual(saida["codigo"], codigo)
        self.assertIsInstance(saida["motivos"], list)
        self.assertNotIn("dados", saida)
        return saida

    def test_bootstrap_sintetico_permite(self):
        self.assert_decisao(bootstrap(), 0, "permitir", "autorizado")

    def test_funcao_pura_avaliar_nao_acessa_io(self):
        if not SCRIPT.is_file():
            self.fail(f"script ausente para importar avaliar: {SCRIPT}")
        spec = importlib.util.spec_from_file_location("politica_quadro", SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        self.assertTrue(callable(modulo.avaliar), "contrato exige avaliar(pacote)")
        with mock.patch("builtins.open", side_effect=AssertionError("avaliar abriu arquivo")), \
             mock.patch("os.stat", side_effect=AssertionError("avaliar consultou caminho")), \
             mock.patch("subprocess.run", side_effect=AssertionError("avaliar chamou processo")):
            resultado = modulo.avaliar(bootstrap())
        self.assertEqual(resultado["decisao"], "permitir")

    def test_executor_conhecido_nao_oraculo_e_negado(self):
        pacote = bootstrap()
        pacote["executor"] = "severino"
        self.assert_decisao(pacote, 1, "negar", "politica_negada")

    def test_acao_desconhecida_e_erro_de_schema(self):
        pacote = bootstrap()
        pacote["acao"] = "apagar_quadro"
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")

    def test_envelope_estrito_rejeita_chave_extra_tipo_bool_como_int_e_enum(self):
        casos = []
        extra = bootstrap(); extra["ignorar_controles"] = True; casos.append(extra)
        versao_bool = bootstrap(); versao_bool["versao_esquema"] = True; casos.append(versao_bool)
        papel = bootstrap(); papel["ator"] = "github-actions"; casos.append(papel)
        alvo_extra = bootstrap(); alvo_extra["alvo"]["card_id"] = "T-001"; casos.append(alvo_extra)
        for pacote in casos:
            with self.subTest(pacote=pacote):
                self.assert_decisao(pacote, 2, "erro", "entrada_invalida")

    def test_parser_rejeita_chave_duplicada_nan_e_utf8_invalido(self):
        amostras = (
            b'{"versao_esquema":1,"versao_esquema":1}',
            b'{"x":NaN}',
            b'{"x":"\xff"}',
        )
        for raw in amostras:
            with self.subTest(raw=raw):
                resultado = self.executar(raw=raw)
                self.assertEqual(resultado.returncode, 2, resultado.stdout + resultado.stderr)
                saida = json.loads(resultado.stdout)
                self.assertEqual(saida["decisao"], "erro")
                self.assertEqual(saida["codigo"], "entrada_invalida")

    def test_saida_nao_reflete_conteudo_sensivel_da_entrada(self):
        pacote = bootstrap()
        pacote["dados"]["nome"] = "SEGREDO-CANARIO-NAO-ECOAR"
        pacote["dados"]["decisao_ref"] = "SEGREDO-REF-CANARIO"
        resultado = self.executar(pacote)
        self.assertNotIn("SEGREDO-CANARIO", resultado.stdout + resultado.stderr)

    def test_limites_bytes_e_string_sao_rejeitados_sem_eco(self):
        pacote = bootstrap()
        pacote["dados"]["nome"] = "x" * (64 * 1024 + 1)
        resultado = self.executar(pacote)
        self.assertEqual(resultado.returncode, 2)
        self.assertNotIn("x" * 100, resultado.stdout + resultado.stderr)

        pacote = bootstrap()
        pacote["dados"]["nome"] = "x" * (256 * 1024)
        resultado = self.executar(pacote)
        self.assertEqual(resultado.returncode, 2)

    def test_limite_de_profundidade_e_colecao(self):
        pacote = bootstrap()
        pacote["profundo"] = None
        cursor = pacote
        for _ in range(12):
            cursor["x"] = {}
            cursor = cursor["x"]
        resultado = self.executar(pacote)
        self.assertEqual(resultado.returncode, 2)

        pacote = bootstrap()
        pacote["dados"]["estados"] = ["Planejado"] * 257
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")

    def test_cli_aceita_stdin_explicito(self):
        resultado = subprocess.run([sys.executable, "-B", str(SCRIPT), "--entrada", "-"],
                                   input=json_bytes(bootstrap()), capture_output=True, timeout=5)
        self.assertEqual(resultado.returncode, 0, resultado.stdout.decode("utf-8", "replace") +
                         resultado.stderr.decode("utf-8", "replace"))
        self.assertEqual(json.loads(resultado.stdout)["decisao"], "permitir")

    def test_argumento_invalido_nao_ecoar_canario(self):
        canario = "ARG-CANARIO-SENSIVEL"
        resultado = subprocess.run([sys.executable, "-B", str(SCRIPT), "--" + canario],
                                   capture_output=True, text=True, timeout=5)
        self.assertEqual(resultado.returncode, 2)
        self.assertNotIn(canario, resultado.stdout + resultado.stderr)
        self.assertNotIn("Traceback", resultado.stdout + resultado.stderr)

    def test_cli_recusa_symlink_final_e_intermediario_diretorio_e_fifo_sem_bloquear(self):
        regular = self.dir / "regular.json"
        regular.write_bytes(json_bytes(bootstrap()))
        link_final = self.dir / "link.json"
        link_final.symlink_to(regular)
        link_dir = self.dir / "diretorio"
        link_dir.mkdir()
        (link_dir / "pacote.json").write_bytes(json_bytes(bootstrap()))
        link_intermediario = self.dir / "atalho"
        link_intermediario.symlink_to(link_dir, target_is_directory=True)
        for entrada in (link_final, link_intermediario / "pacote.json", link_dir):
            with self.subTest(entrada=entrada):
                resultado = subprocess.run([sys.executable, "-B", str(SCRIPT), "--entrada", str(entrada)],
                                           capture_output=True, text=True, timeout=2)
                self.assertEqual(resultado.returncode, 2, resultado.stdout + resultado.stderr)

        if hasattr(os, "mkfifo"):
            fifo = self.dir / "sem-escritor"
            os.mkfifo(fifo)
            resultado = subprocess.run([sys.executable, "-B", str(SCRIPT), "--entrada", str(fifo)],
                                       capture_output=True, text=True, timeout=2)
            self.assertEqual(resultado.returncode, 2, resultado.stdout + resultado.stderr)

    def test_conclusao_completa_permite_e_qa_do_executor_negar(self):
        self.assert_decisao(conclusao(), 0, "permitir", "autorizado")
        self.assert_decisao(conclusao(qa_autor="severino"), 1, "negar", "politica_negada")
        self.assert_decisao(conclusao(qa_autor="oraculo"), 0, "permitir", "autorizado")

    def test_conclusao_sem_qa_fica_pendente_e_sha_historico_nao_aprova(self):
        pacote = conclusao()
        del pacote["dados"]["provas"]["qa"]
        self.assert_decisao(pacote, 3, "pendente", "evidencia_pendente")
        pacote = conclusao(qa_sha=SHA_OUTRO)
        self.assert_decisao(pacote, 3, "pendente", "evidencia_pendente")

    def test_ci_ausente_pending_e_reprovada_tem_classificacoes_distintas(self):
        pacote = conclusao()
        del pacote["dados"]["provas"]["ci"]
        self.assert_decisao(pacote, 3, "pendente", "evidencia_pendente")
        self.assert_decisao(conclusao(check_estado="pending"), 3, "pendente", "evidencia_pendente")
        for estado in ("failure", "skipped", "cancelled"):
            with self.subTest(estado=estado):
                self.assert_decisao(conclusao(check_estado=estado), 1, "negar", "politica_negada")

    def test_autor_aceite_revisor_executor_e_sha_contraditorio_negam(self):
        pacote = conclusao()
        pacote["dados"]["provas"]["aceite"]["autor"] = "severino"
        self.assert_decisao(pacote, 1, "negar", "politica_negada")
        pacote = conclusao()
        pacote["dados"]["executores"] = ["severino", "neo"]
        self.assert_decisao(pacote, 1, "negar", "politica_negada")
        pacote = conclusao()
        pacote["dados"]["provas"]["ci"]["repositorio"] = "outro/projeto"
        self.assert_decisao(pacote, 1, "negar", "politica_negada")

    def test_executores_vazios_lista_duplicada_e_sha_malformado(self):
        pacote = conclusao()
        pacote["dados"]["executores"] = []
        self.assert_decisao(pacote, 3, "pendente", "evidencia_pendente")
        pacote = conclusao()
        pacote["dados"]["executores"] = ["severino", "severino"]
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")
        pacote = conclusao()
        pacote["dados"]["provas"]["sha"] = "z" * 40
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")

    def test_schema_provas_incompleto_vs_tipo_invalido(self):
        pacote = conclusao()
        del pacote["dados"]["provas"]["qa"]
        pacote["dados"]["provas"]["aceite"]["resultado"] = "reprovado"
        self.assert_decisao(pacote, 1, "negar", "politica_negada")
        pacote = conclusao()
        pacote["dados"]["provas"]["qa"]["sha"] = 4
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")

    def test_transicao_git_nao_entrega_e_replay_so_sem_alteracao_se_completo(self):
        pacote = conclusao()
        pacote["dados"]["evento"] = "merge_dev"
        pacote["dados"]["destino"] = "Entregue"
        self.assert_decisao(pacote, 1, "negar", "politica_negada")

        # Replay com estado já atualizado retorna sem_alteracao somente após validar as provas.
        replay = conclusao()
        replay["alvo"]["estado_atual"] = "Entregue"
        self.assert_decisao(replay, 0, "permitir", "sem_alteracao")
        incompleto = conclusao()
        incompleto["alvo"]["estado_atual"] = "Entregue"
        del incompleto["dados"]["provas"]["qa"]
        self.assert_decisao(incompleto, 3, "pendente", "evidencia_pendente")

    def test_evento_bloqueio_aceita_schema_e_reabertura_incompleta_fica_pendente(self):
        pacote = conclusao()
        pacote["alvo"].pop("git")
        pacote["alvo"]["estado_atual"] = "Testado"
        pacote["ator"] = "severino"
        pacote["dados"].update(destino="Bloqueado", evento="bloqueio", motivo="impedimento",
                               executores=["severino"], evento_ref="sintetico:bloqueio",
                               provas={"impedimento_ref": "sintetico:ticket-9"})
        self.assert_decisao(pacote, 0, "permitir", "autorizado")

        pacote["alvo"]["estado_atual"] = "Entregue"
        pacote["ator"] = "sherlock"
        pacote["dados"].update(destino="Refinando", evento="reabertura", motivo="correção",
                               provas={"decisao_ref": "sintetico:decisao"})
        self.assert_decisao(pacote, 3, "pendente", "evidencia_pendente")
        pacote["dados"]["provas"] = {"decisao_ref": "x", "defeito_ref": "y", "extra": "z"}
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")

    def test_merge_dev_nominal_permite_e_vinculos_inconsistentes_negam(self):
        self.assert_decisao(transicao_merge_dev(), 0, "permitir", "autorizado")
        mutacoes = (
            ("base", "main"),
            ("repositorio", "outra/repo"),
            ("pr_numero", 8),
            ("sha_merge", SHA_OUTRO),
            ("mesclado", False),
        )
        for campo, valor in mutacoes:
            with self.subTest(campo=campo):
                pacote = transicao_merge_dev()
                pacote["dados"]["provas"]["merge"][campo] = valor
                self.assert_decisao(pacote, 1, "negar", "politica_negada")

    def test_acoes_de_sincronizacao_evidencia_e_autoria(self):
        epico = bootstrap()
        epico.update(acao="sincronizar_epico", ator="sherlock")
        epico["alvo"] = {"workspace_id": UUID, "projeto_id": UUID, "repositorio": REPO,
                         "epico_plane_id": None, "external_id": f"{REPO}:epico:EP-1"}
        epico["dados"] = {"id_epico": "EP-1", "titulo": "Épico sintético",
                          "fonte_ref": "sintetico:fonte", "decisao_ref": "sintetico:decisao"}
        self.assert_decisao(epico, 0, "permitir", "autorizado")

        card = bootstrap()
        card.update(acao="sincronizar_card", ator="sherlock")
        card["alvo"] = {"workspace_id": UUID, "projeto_id": UUID, "repositorio": REPO,
                        "card_id": "T-001", "external_id": f"{REPO}:docs/cards/T-001.md",
                        "plane_id": None, "estado_atual": None}
        card["dados"] = {"caminho": "docs/cards/T-001.md", "titulo": "Card sintético",
                         "epico_id": None, "blob_sha": SHA, "validacao_ref": "sintetico:validacao",
                         "prd_ref": "sintetico:prd", "decisao_ref": "sintetico:decisao"}
        self.assert_decisao(card, 0, "permitir", "autorizado")
        card["alvo"]["plane_id"] = UUID
        card["alvo"]["estado_atual"] = "Planejado"
        self.assert_decisao(card, 0, "permitir", "autorizado")
        card["alvo"]["estado_atual"] = None
        self.assert_decisao(card, 2, "erro", "entrada_invalida")

        evidencia = bootstrap()
        evidencia.update(acao="registrar_evidencia", ator="severino")
        evidencia["alvo"] = {"workspace_id": UUID, "projeto_id": UUID, "repositorio": REPO,
                             "card_id": "T-001", "external_id": f"{REPO}:docs/cards/T-001.md",
                             "plane_id": UUID, "estado_atual": "Implementado",
                             "git": {"repositorio": REPO, "pr_numero": 7, "sha": SHA,
                                     "referencia": "sintetico:pr"}}
        evidencia["dados"] = {"tipo": "implementacao", "autor": "severino", "sha": SHA,
                              "referencia": "sintetico:implementacao"}
        self.assert_decisao(evidencia, 0, "permitir", "autorizado")
        evidencia["dados"]["autor"] = "sherlock"
        self.assert_decisao(evidencia, 1, "negar", "politica_negada")
        evidencia["dados"]["autor"] = "severino"
        evidencia["dados"]["sha"] = SHA_OUTRO
        self.assert_decisao(evidencia, 1, "negar", "politica_negada")

    def test_desbloqueios_e_reaberturas_com_schemas_nominais_permitem(self):
        casos = (
            ("desbloqueio", "Planejado", "Bloqueado", "sherlock",
             {"resolucao_ref": "sintetico:resolucao"}),
            ("desbloqueio", "Refinando", "Bloqueado", "sherlock",
             {"resolucao_ref": "sintetico:resolucao", "retomada_ref": "sintetico:retomada"}),
            ("desbloqueio", "Pronto para iniciar", "Bloqueado", "sherlock",
             {"resolucao_ref": "sintetico:resolucao", "plano_ref": "sintetico:plano",
              "prontidao_ref": "sintetico:prontidao", "responsavel": "sherlock"}),
            ("reabertura", "Refinando", "Entregue", "sherlock",
             {"decisao_ref": "sintetico:decisao", "defeito_ref": "sintetico:defeito"}),
            ("reabertura", "Planejado", "Cancelado", "sherlock",
             {"decisao_ref": "sintetico:decisao", "mudanca_ref": "sintetico:mudanca"}),
        )
        for evento, destino, origem, ator, provas in casos:
            with self.subTest(evento=evento, destino=destino):
                pacote = conclusao()
                pacote["alvo"].pop("git")
                pacote["alvo"]["estado_atual"] = origem
                pacote["ator"] = ator
                pacote["dados"].update(destino=destino, evento=evento, motivo="mudança registrada",
                                        evento_ref="sintetico:evento", provas=provas)
                self.assert_decisao(pacote, 0, "permitir", "autorizado")

    def test_caminho_card_inseguro_e_identidade_inconsistente(self):
        # Sintaxe de caminho é erro; identidade válida mas discordante é contradição.
        pacote = bootstrap()
        pacote["acao"] = "sincronizar_card"
        pacote["alvo"] = {"workspace_id": UUID, "projeto_id": UUID, "repositorio": REPO,
                          "card_id": "T-001", "external_id": f"{REPO}:docs/cards/T-001.md",
                          "plane_id": None, "estado_atual": None}
        pacote["dados"] = {"caminho": "../T-001.md", "titulo": "x", "epico_id": None,
                           "blob_sha": SHA, "validacao_ref": "v", "prd_ref": "p", "decisao_ref": "d"}
        self.assert_decisao(pacote, 2, "erro", "entrada_invalida")
        pacote["dados"]["caminho"] = "docs/cards/T-002.md"
        self.assert_decisao(pacote, 1, "negar", "politica_negada")


class ImplementacaoDisponivelTest(unittest.TestCase):
    def test_script_de_politica_foi_criado(self):
        self.assertTrue(SCRIPT.is_file(), f"RED esperado: script ainda ausente: {SCRIPT}")


if __name__ == "__main__":
    unittest.main()
