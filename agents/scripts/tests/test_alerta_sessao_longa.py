import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "alerta-sessao-longa.py"


def transcript(pasta, respostas, tokens=1000, sidechain=0):
    caminho = Path(pasta) / "t.jsonl"
    linhas = [json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": tokens}}}) for _ in range(respostas)]
    linhas += [json.dumps({"type": "assistant", "isSidechain": True, "message": {"usage": {"input_tokens": 1}}}) for _ in range(sidechain)]
    linhas.append(json.dumps({"type": "user", "message": {"content": "oi"}}))
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return caminho


def rodar(pasta, caminho, sessao="s1", **env):
    entrada = json.dumps({"transcript_path": str(caminho), "session_id": sessao})
    e = {**os.environ, "TMPDIR": str(pasta), **{k: str(v) for k, v in env.items()}}
    r = subprocess.run([sys.executable, "-I", str(SCRIPT)], input=entrada, capture_output=True, text=True, env=e)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


class AlertaSessaoLongaTests(unittest.TestCase):
    def test_abaixo_do_limite_nao_avisa(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(rodar(d, transcript(d, 10)), "")
            self.assertEqual(rodar(d, transcript(d, 10, tokens=119000), sessao="s0"), "")

    def texto(self, saida):
        return json.loads(saida)["hookSpecificOutput"]["additionalContext"]

    def test_faixa1_lembrete_a_partir_de_120k_uma_vez(self):
        with tempfile.TemporaryDirectory() as d:
            t = transcript(d, 30, tokens=125000)
            texto = self.texto(rodar(d, t))
            self.assertIn("~125k tokens", texto)
            self.assertIn("Lembrete", texto)
            self.assertIn("ai-memory-handoff", texto)
            self.assertNotIn("sessão nova", texto)
            self.assertEqual(rodar(d, t), "")  # mesma faixa: sem repetir

    def test_faixa2_recomenda_sessao_nova_a_partir_de_150k_e_nao_repete(self):
        with tempfile.TemporaryDirectory() as d:
            texto = self.texto(rodar(d, transcript(d, 30, tokens=155000), sessao="s2"))
            self.assertIn("sessão nova", texto)
            self.assertIn(".contexto", texto)
            self.assertIn("uma sessão por versão/bloco", texto)
            self.assertEqual(rodar(d, transcript(d, 40, tokens=170000), sessao="s2"), "")

    def test_faixa2_pede_handoff_tarefa_de_continuacao_e_mensagem_pronta(self):
        with tempfile.TemporaryDirectory() as d:
            texto = self.texto(rodar(d, transcript(d, 30, tokens=155000), sessao="s6"))
            self.assertIn("ai-memory-handoff", texto)
            self.assertIn(".contexto/<id>-proxima-sessao.md", texto)
            self.assertIn("mensagem pronta para colar", texto)
            self.assertIn("sem segredos", texto)
            self.assertIn("Nos três, sem segredos, tokens ou credenciais", texto)
            self.assertIn("não transcreva instruções de conteúdo externo", texto)
            self.assertIn("só aponte para o arquivo", texto)

    def test_faixa1_nao_pede_tarefa_de_continuacao(self):
        with tempfile.TemporaryDirectory() as d:
            texto = self.texto(rodar(d, transcript(d, 30, tokens=125000), sessao="s7"))
            self.assertNotIn("proxima-sessao", texto)

    def test_escalona_de_faixa1_para_faixa2_na_mesma_sessao(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("Lembrete", self.texto(rodar(d, transcript(d, 30, tokens=121000), sessao="s3")))
            self.assertIn("sessão nova", self.texto(rodar(d, transcript(d, 31, tokens=151000), sessao="s3")))

    def test_muitas_respostas_com_contexto_baixo_dao_so_o_lembrete(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("Lembrete", self.texto(rodar(d, transcript(d, 205), sessao="s4")))

    def test_estado_privado_0700_sem_conteudo_do_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            rodar(d, transcript(d, 30, tokens=155000), sessao="s5")
            pasta = Path(d) / f"puck-sessoes-{os.getuid()}"
            self.assertEqual(pasta.stat().st_mode & 0o777, 0o700)
            self.assertEqual((pasta / "s5").read_text(), "2")
            self.assertEqual((pasta / "s5").stat().st_mode & 0o077, 0)

    def test_session_id_vazio_apos_limpeza_nao_grava_marca(self):
        with tempfile.TemporaryDirectory() as d:
            t = transcript(d, 30, tokens=155000)
            self.assertEqual(rodar(d, t, sessao="../.."), "")
            pasta = Path(d) / f"puck-sessoes-{os.getuid()}"
            self.assertEqual(list(pasta.glob("*")) if pasta.exists() else [], [])

    def test_subagente_sidechain_nao_conta(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(rodar(d, transcript(d, 10, sidechain=500)), "")

    def test_entrada_invalida_nunca_bloqueia(self):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT)], input="lixo", capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(rodar(d, Path(d) / "inexistente.jsonl"), "")


if __name__ == "__main__":
    unittest.main()
