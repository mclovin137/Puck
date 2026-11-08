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

    def test_acima_de_200_respostas_avisa_uma_vez_por_faixa(self):
        with tempfile.TemporaryDirectory() as d:
            t = transcript(d, 205)
            saida = json.loads(rodar(d, t))
            texto = saida["hookSpecificOutput"]["additionalContext"]
            self.assertIn("Sessão longa: 205 respostas", texto)
            self.assertIn("ai-memory-handoff", texto)
            self.assertIn("compactação automática", texto)
            self.assertNotIn("não prossiga", texto)
            self.assertEqual(rodar(d, t), "")  # mesma faixa: sem repetir
            t = transcript(d, 230)
            self.assertIn("230 respostas", rodar(d, t))  # nova faixa de 25

    def test_contexto_acima_da_meta_avisa_mesmo_com_poucas_respostas(self):
        with tempfile.TemporaryDirectory() as d:
            saida = rodar(d, transcript(d, 30, tokens=180000), sessao="s2")
            self.assertIn("~180k tokens", saida)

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
