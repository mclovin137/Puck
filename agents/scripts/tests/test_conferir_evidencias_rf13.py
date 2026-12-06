import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / "agents/templates/ci/ambiente-efemero"
SCRIPT = TEMPLATE / "conferir-evidencias.py"
COMMIT = "a" * 40
IMAGEM = "sha256:" + "b" * 64
CANDIDATO = {"commit": COMMIT, "imagem": IMAGEM}
ANTERIOR = {"commit": "c" * 40, "imagem": "sha256:" + "d" * 64}


def executar(script, dados, *argumentos):
    entrada = dados if isinstance(dados, bytes) else json.dumps(dados).encode()
    return subprocess.run(
        [sys.executable, "-IB", str(TEMPLATE / script), *argumentos],
        input=entrada, capture_output=True, timeout=10,
    )


class ConferirEvidenciasTest(unittest.TestCase):
    def setUp(self):
        self.ambiente = {
            "versao_esquema": 1, **CANDIDATO,
            "etapas": dict.fromkeys(
                ("imagem", "subida", "migracao", "aplicacao", "saude", "e2e", "limpeza"), "ok"
            ),
        }

    def pacote_sem_estado(self, codigo=0):
        return {"ambiente": self.ambiente, "codigos": {"ambiente": codigo}}

    def pacote_persistente(self):
        checksum = "e" * 64
        restauracao = executar("medir-restauracao.py", {
            "versao_esquema": 1, **CANDIDATO,
            "ultima_confirmada": {"sequencia": 2, "instante_ms": 10},
            "ponto_recuperado": {"sequencia": 1, "instante_ms": 5, "sha256": checksum},
            "perda_ms": 15, "pronto_ms": 35, "sha256_restaurado": checksum,
            "metas": {"rpo_ms": 5, "rto_ms": 20},
        })
        rollback = executar("conferir-rollback.py", {
            "versao_esquema": 1, "candidato": CANDIDATO, "anterior": ANTERIOR,
            "observado": ANTERIOR, "estrategia_dados": "restaurar", "saude": True,
            "leitura": {"esperado": checksum, "observado": checksum},
            "escrita": {"chave_ausente_antes": True, "esperado": checksum, "relido": checksum},
        })
        self.assertEqual((restauracao.returncode, rollback.returncode), (0, 0))
        return {
            "ambiente": self.ambiente,
            "restauracao": json.loads(restauracao.stdout),
            "rollback": json.loads(rollback.stdout),
            "codigos": {"ambiente": 0, "restauracao": restauracao.returncode, "rollback": rollback.returncode},
        }

    def conferir(self, pacote, *args):
        return executar(SCRIPT.name, pacote, "--commit", COMMIT, "--imagem", IMAGEM, *args)

    def persistente(self, pacote, rpo="5"):
        return self.conferir(pacote, "--rpo-ms", rpo, "--rto-ms", "20")

    def test_aceita_saidas_das_clis_e_metas_no_limite(self):
        saida = self.persistente(self.pacote_persistente())
        self.assertEqual(saida.returncode, 0, saida.stderr)
        relatorio = json.loads(saida.stdout)
        self.assertEqual(relatorio["candidato"], CANDIDATO)
        self.assertEqual(relatorio["resultado"], "aprovado")
        self.assertEqual(relatorio["verificacoes"], dict.fromkeys(("ambiente", "restauracao", "rollback"), "ok"))

    def test_ausencia_de_estado_precisa_ser_explicita(self):
        pacote = self.pacote_sem_estado()
        self.assertEqual(self.conferir(pacote).returncode, 2)
        self.assertEqual(self.persistente(pacote).returncode, 2)
        saida = self.conferir(pacote, "--sem-estado")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(json.loads(saida.stdout)["verificacoes"]["rollback"], "nao_aplicavel")
        self.assertEqual(self.conferir(self.pacote_persistente(), "--sem-estado").returncode, 2)

    def test_reprova_limpeza_e_identidade_do_ambiente(self):
        self.ambiente["etapas"]["limpeza"] = "nao_executada"
        self.assertEqual(self.conferir(self.pacote_sem_estado(), "--sem-estado").returncode, 1)
        self.ambiente["etapas"]["limpeza"] = "ok"
        self.ambiente["commit"] = ANTERIOR["commit"]
        self.assertEqual(self.conferir(self.pacote_sem_estado(), "--sem-estado").returncode, 1)

    def test_reprova_codigo_nao_zero_mesmo_com_todas_as_etapas_ok(self):
        saida = self.conferir(self.pacote_sem_estado(codigo=2), "--sem-estado")
        self.assertEqual(saida.returncode, 1)
        self.assertEqual(json.loads(saida.stdout)["verificacoes"]["ambiente"], "falhou")
        self.assertEqual(self.conferir(self.pacote_sem_estado(codigo=False), "--sem-estado").returncode, 2)

    def test_reprova_metas_divergentes_e_medicoes_acima_da_meta(self):
        pacote = self.pacote_persistente()
        self.assertEqual(self.persistente(pacote, rpo="6").returncode, 1)
        pacote["restauracao"]["medicoes"]["rto_ms"] = 21
        self.assertEqual(self.persistente(pacote).returncode, 1)

    def test_reprova_restauracao_de_outra_imagem(self):
        pacote = self.pacote_persistente()
        pacote["restauracao"]["imagem"] = ANTERIOR["imagem"]
        self.assertEqual(self.persistente(pacote).returncode, 1)

    def test_reprova_rollback_incompativel_mesmo_com_resultado_aprovado(self):
        for campo, valor in (
            ("observado", CANDIDATO),
            ("candidato", ANTERIOR),
            ("verificacoes", {"versao_anterior": True, "saude": True, "leitura": True, "escrita": False}),
        ):
            with self.subTest(campo=campo):
                pacote = self.pacote_persistente()
                pacote["rollback"][campo] = valor
                self.assertEqual(self.persistente(pacote).returncode, 1)

    def test_recusa_entrada_invalida_sem_repetir_seu_conteudo(self):
        for entrada in (
            b'{"ambiente":{},"ambiente":{}}', b" " * 16385, b"\xff",
            b'{"ambiente":{"versao_esquema":true}}', b'{"valor privado":{}}',
        ):
            with self.subTest(tamanho=len(entrada)):
                saida = self.conferir(entrada, "--sem-estado")
                self.assertEqual(saida.returncode, 2)
                self.assertEqual(saida.stdout, b"")
                self.assertNotIn(b"valor privado", saida.stderr)

    def test_instalacao_opcional(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "scripts/ci/conferir-evidencias.py"
            comando = [sys.executable, str(ROOT / "agents/scripts/aplicar-template-projeto.py"),
                       pasta, "--versao", "v0.0.1"]
            subprocess.run(comando, check=True, capture_output=True, timeout=10)
            self.assertFalse(destino.exists())
            subprocess.run(comando + ["--com-estabilidade"], check=True, capture_output=True, timeout=10)
            self.assertEqual(destino.read_bytes(), SCRIPT.read_bytes())
