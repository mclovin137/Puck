"""v1.15.0 fatia 4 (rascunho): fluxo `estabilizacao`, gate `estabilizacao-aceita` e supressões do ZAP (INC-06)."""

import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_gates_documentais as doc  # noqa: E402

RAIZ = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("validar_estabilizacao", RAIZ / "agents/scripts/validar-estabilizacao.py")
validador = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validador)

HOJE = dt.date(2026, 12, 12)
ALVO = "docs/estabilizacao/v1.15.0.json"


def relatorio(**troca):
    dados = {"versao_esquema": 1, "versao": "v1.15.0", "commit": "a" * 40,
             "preparar": {"status": "aprovado", "evidencia": "ambiente efêmero no ar e migrado"},
             "e2e": {"status": "aprovado", "evidencia": "run 123 do e2e.yml verde no commit"},
             "pentest": {"status": "dispensado", "motivo": "versão sem superfície web nova"}}
    dados.update(troca)
    return {k: v for k, v in dados.items() if v is not None}


def supressao(dias, **troca):
    item = {"ruleId": 10038, "url_regex": "^http://alvo.example/estatico/", "justificativa": "cabeçalho no CDN",
            "dono": "neo", "validade": (HOJE + dt.timedelta(days=dias)).isoformat()}
    item.update(troca)
    return item


class Validador(unittest.TestCase):
    def conferir(self, dados, arquivo=ALVO):
        return validador.validar_relatorio(arquivo, dados, HOJE)

    def test_relatorio_valido(self):
        self.assertEqual(self.conferir(relatorio()), ([], []))

    def test_etapa_reprovada_ou_sem_evidencia_reprova(self):
        for item in ({"status": "reprovado", "evidencia": "falhou no login"}, {"status": "aprovado"},
                     {"status": "aprovado", "evidencia": "ok"}, {"status": "dispensado", "evidencia": "x" * 20}):
            with self.subTest(item=item):
                self.assertTrue(self.conferir(relatorio(e2e=item))[0])

    def test_versao_do_arquivo_e_do_conteudo_batem(self):
        self.assertTrue(self.conferir(relatorio(), "docs/estabilizacao/v1.14.0.json")[0])
        self.assertTrue(self.conferir(relatorio(versao="1.15"))[0])
        self.assertTrue(self.conferir(relatorio(commit="abc"))[0])

    def test_campo_extra_ou_ausente_reprova(self):
        self.assertTrue(self.conferir(relatorio(pentest=None))[0])
        self.assertTrue(self.conferir({**relatorio(), "aceito_por": "dono"})[0])

    def test_supressao_zap_ate_90_dias_e_aviso_perto_de_vencer(self):
        erros, avisos = self.conferir(relatorio(supressoes_zap=[supressao(90), supressao(10)]))
        self.assertEqual(erros, [])
        self.assertEqual(len(avisos), 1)
        self.assertIn("expira em 10", avisos[0])

    def test_supressao_vencida_longa_ou_incompleta_reprova(self):
        for item in (supressao(-1), supressao(91), supressao(30, dono=""), supressao(30, ruleId="10038"),
                     {k: v for k, v in supressao(30).items() if k != "justificativa"}):
            with self.subTest(item=item):
                self.assertTrue(self.conferir(relatorio(supressoes_zap=[item]))[0])


class EtapasSeparadas(unittest.TestCase):
    def test_cada_etapa_exige_as_secoes_ate_ela(self):
        so_preparo = relatorio(e2e=None, pentest=None)
        self.assertEqual(validador.validar_relatorio(ALVO, so_preparo, HOJE, "preparar"), ([], []))
        self.assertTrue(validador.validar_relatorio(ALVO, so_preparo, HOJE, "e2e")[0])
        com_e2e = relatorio(pentest=None)
        self.assertEqual(validador.validar_relatorio(ALVO, com_e2e, HOJE, "e2e"), ([], []))
        self.assertTrue(validador.validar_relatorio(ALVO, com_e2e, HOJE, "aceitar")[0])
        self.assertTrue(validador.validar_relatorio(ALVO, relatorio(preparar=None), HOJE, "pentest")[0])

    def test_fluxo_tem_as_quatro_etapas_com_gate_proprio(self):
        fluxo = json.loads((RAIZ / "agents/fluxos/estabilizacao.json").read_text(encoding="utf-8"))
        etapas = {e["id"]: e["gates"] for e in fluxo["etapas"]}
        self.assertEqual([etapas[i] for i in ("preparar", "e2e", "pentest", "aceitar")],
                         [["estabilizacao-preparada"], ["estabilizacao-e2e"], ["estabilizacao-pentest"],
                          ["estabilizacao-aceita"]])


class FluxoEstabilizacao(doc.Documental):
    def preparar(self):
        self.na_base({})
        self.iniciar("estabilizacao")

    def test_relatorio_valido_aprova_pelo_validador_instalado(self):
        self.preparar()
        self.mudar({ALVO: json.dumps(relatorio())})
        registro = self.aprova("estabilizacao-preparada")
        self.assertIn("validar-estabilizacao.py", " ".join(registro["argv"]))

    def test_relatorio_invalido_reprova(self):
        self.preparar()
        self.mudar({ALVO: json.dumps(relatorio(e2e={"status": "reprovado", "evidencia": "login quebrou"}))})
        self.reprova("estabilizacao-preparada", "preparar")

    def test_codigo_junto_fica_fora_do_escopo(self):
        self.preparar()
        self.mudar({ALVO: json.dumps(relatorio()), "app.py": "print(1)\n"})
        self.reprova("estabilizacao-preparada", "preparar", "fora do escopo documental")

    def test_sem_relatorio_reprova(self):
        self.preparar()
        self.reprova("estabilizacao-preparada", "preparar", "nenhum relatório")


class FecharVersaoExigeEstabilizacao(unittest.TestCase):
    def test_skill_fechar_versao_exige_relatorio_ou_dispensa(self):
        texto = (RAIZ / "agents/skills/fechar-versao/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("docs/estabilizacao/", texto)
        self.assertIn("estabilizacao", texto)


if __name__ == "__main__":
    unittest.main()
