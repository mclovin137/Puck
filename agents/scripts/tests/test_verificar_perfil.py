import contextlib
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "verificar-perfil.py"
AGENTS = Path(__file__).resolve().parents[2]


def carregar():
    spec = importlib.util.spec_from_file_location("verificar_perfil", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def montar(base: Path):
    """Catálogo mínimo e projeto vazio em base; devolve (catalogo, raiz)."""
    cat = base / "catalogo"
    for skill in ("security-audit", "padrao-visual", "e2e-testing"):
        (cat / "skills" / skill).mkdir(parents=True)
        (cat / "skills" / skill / "SKILL.md").write_text("---\nname: x\n---\n")
    (cat / "agentes").mkdir()
    for papel in ("oraculo", "neo", "zima-blue"):
        (cat / "agentes" / f"{papel}.md").write_text("x")
    (cat / "agentes" / "README.md").write_text("x")
    (cat / "hooks").mkdir()
    for hook in ("guarda-gate.py", "marcar-memoria.sh"):
        (cat / "hooks" / hook).write_text("x")
    (cat / "fluxos").mkdir()
    (cat / "fluxos" / "f.json").write_text(json.dumps({"etapas": [
        {"id": "a", "gates": ["plano-valido", "ci-rapida"]}, {"id": "b", "gates": ["prd-valido"]}]}))
    (cat / "perfil").mkdir()
    (cat / "perfil" / "nucleo-protegido.json").write_text(json.dumps({
        "versao_esquema": 1, "skills": ["security-audit"], "hooks": ["guarda-gate.py"],
        "gates": ["plano-valido"], "papeis": ["oraculo"]}))
    raiz = base / "projeto"
    (raiz / ".puck").mkdir(parents=True)
    return cat, raiz


class VerificarPerfilTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.cat, self.raiz = montar(self.base)
        self.m = carregar()

    def perfil(self, dados):
        arq = self.raiz / ".puck" / "perfil.json"
        arq.write_text(json.dumps(dados) if not isinstance(dados, str) else dados)
        return arq

    def verificar(self, dados):
        return self.m.verificar(self.m.carregar_perfil(self.perfil(dados)), self.m.carregar_catalogo(self.cat), self.raiz)

    def recusa(self, dados, trecho):
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.verificar(dados)
        self.assertIn(trecho, str(erro.exception))

    def recusa_re(self, dados, padrao):
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.verificar(dados)
        self.assertRegex(str(erro.exception), padrao)

    def valido(self, **extra):
        base = {"versao_esquema": 1}
        base.update(extra)
        return base

    def test_perfil_ausente_equivale_a_vazio(self):
        perfil = self.m.carregar_perfil(self.raiz / ".puck" / "perfil.json")
        comp = self.m.verificar(perfil, self.m.carregar_catalogo(self.cat), self.raiz)
        self.assertEqual(comp["skills"], ["e2e-testing", "padrao-visual", "security-audit"])
        self.assertEqual(comp["papeis"], ["neo", "oraculo", "zima-blue"])

    def test_desliga_item_fora_do_nucleo(self):
        comp = self.verificar(self.valido(desligar={"skills": ["padrao-visual"], "papeis": ["zima-blue"]}))
        self.assertNotIn("padrao-visual", comp["skills"])
        self.assertNotIn("zima-blue", comp["papeis"])
        self.assertIn("security-audit", comp["skills"])

    def test_recusa_desligar_cada_categoria_do_nucleo(self):
        casos = {"skills": "security-audit", "hooks": "guarda-gate.py", "gates": "plano-valido", "papeis": "oraculo"}
        for categoria, item in casos.items():
            with self.subTest(categoria=categoria):
                self.recusa(self.valido(desligar={categoria: [item]}), "núcleo protegido")

    def test_recusa_item_desconhecido(self):
        self.recusa(self.valido(desligar={"skills": ["nao-existe"]}), "desconhecid")

    def test_recusa_chave_desconhecida_e_versao(self):
        self.recusa(self.valido(extra=1), "chave")
        self.recusa({"versao_esquema": 2}, "versao_esquema")
        self.recusa(self.valido(desligar={"comandos": ["x"]}), "chave")

    def test_recusa_tipos_e_duplicados(self):
        self.recusa(self.valido(desligar={"skills": "padrao-visual"}), "lista")
        self.recusa(self.valido(desligar={"skills": [1]}), "texto")
        self.recusa(self.valido(desligar={"skills": ["padrao-visual", "padrao-visual"]}), "duplicad")
        self.recusa(self.valido(desligar={"skills": ["../x"]}), "identificador")
        self.recusa("[]", "objeto")
        self.recusa("{", "JSON")

    def test_adiciona_skill_local_existente(self):
        local = self.raiz / ".agents" / "skills" / "minha-skill"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text("---\nname: minha-skill\n---\nx")
        comp = self.verificar(self.valido(adicionar={"skills": ["minha-skill"]}))
        self.assertIn("minha-skill", comp["skills"])

    def test_recusa_adicionar_inexistente_ou_colisao_com_catalogo(self):
        self.recusa(self.valido(adicionar={"skills": ["minha-skill"]}), "não encontrada")
        local = self.raiz / ".agents" / "skills" / "padrao-visual"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text("x")
        self.recusa(self.valido(adicionar={"skills": ["padrao-visual"]}), "já existe")

    def test_recusa_skill_local_com_link_simbolico(self):
        alvo = self.base / "fora"
        alvo.mkdir()
        (alvo / "SKILL.md").write_text("x")
        pasta = self.raiz / ".agents" / "skills"
        pasta.mkdir(parents=True)
        (pasta / "minha-skill").symlink_to(alvo, target_is_directory=True)
        self.recusa(self.valido(adicionar={"skills": ["minha-skill"]}), "link simbólico")

    def test_recusa_perfil_link_simbolico_e_grande(self):
        real = self.base / "real.json"
        real.write_text(json.dumps(self.valido()))
        arq = self.raiz / ".puck" / "perfil.json"
        arq.symlink_to(real)
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.m.carregar_perfil(arq)
        self.assertIn("link simbólico", str(erro.exception))
        arq.unlink()
        arq.write_text(" " * (70 * 1024))
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.m.carregar_perfil(arq)
        self.assertIn("grande", str(erro.exception))

    def test_hash_estavel_e_sensivel_a_composicao(self):
        a = self.verificar(self.valido(desligar={"skills": ["padrao-visual", "e2e-testing"]}))
        b = self.verificar(self.valido(desligar={"skills": ["e2e-testing", "padrao-visual"]}))
        c = self.verificar(self.valido(desligar={"skills": ["padrao-visual"]}))
        self.assertEqual(self.m.hash_composicao(a), self.m.hash_composicao(b))
        self.assertNotEqual(self.m.hash_composicao(a), self.m.hash_composicao(c))
        self.assertRegex(self.m.hash_composicao(a), r"^[0-9a-f]{64}$")

    def test_nucleo_real_existe_no_catalogo_real(self):
        cat = self.m.carregar_catalogo(AGENTS)
        nucleo = json.loads((AGENTS / "perfil" / "nucleo-protegido.json").read_text())
        for categoria in ("skills", "hooks", "gates", "papeis"):
            for item in nucleo[categoria]:
                self.assertIn(item, cat[categoria], f"{categoria}: {item}")

    def cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--catalogo", str(self.cat), "--raiz", str(self.raiz), *args],
                              capture_output=True, text=True)

    def test_cli_codigos_e_composicao(self):
        self.perfil(self.valido(desligar={"skills": ["padrao-visual"]}))
        ok = self.cli("--composicao")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        saida = json.loads(ok.stdout)
        self.assertNotIn("padrao-visual", saida["skills"])
        self.assertRegex(saida["hash"], r"^[0-9a-f]{64}$")
        self.perfil(self.valido(desligar={"gates": ["plano-valido"]}))
        recusado = self.cli()
        self.assertEqual(recusado.returncode, 1)
        self.assertIn("núcleo protegido", recusado.stderr)
        self.assertEqual(self.cli("--perfil", str(self.base / "nao-existe.json")).returncode, 0)
        self.assertEqual(subprocess.run([sys.executable, "-I", str(SCRIPT), "--x"], capture_output=True).returncode, 2)


    # --- correções da revisão (Neo B1/M1/M2/L1-L4; Patrick Jane 1-3) ---
    def test_recusa_caixa_e_ponto_em_skill_local(self):
        for ident in ("Security-Audit", "security-audit.", "a_b", "-x"):
            with self.subTest(ident=ident):
                self.recusa(self.valido(adicionar={"skills": [ident]}), "identificador")

    def test_recusa_colisao_sem_distinguir_caixa(self):
        cat = self.m.carregar_catalogo(self.cat)
        cat["skills"].add("Outra-Skill")
        local = self.raiz / ".agents" / "skills" / "outra-skill"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text("x")
        perfil = self.m.carregar_perfil(self.perfil(self.valido(adicionar={"skills": ["outra-skill"]})))
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.m.verificar(perfil, cat, self.raiz)
        self.assertIn("já existe", str(erro.exception))

    def test_recusa_nucleo_malformado(self):
        arq = self.cat / "perfil" / "nucleo-protegido.json"
        bom = {"versao_esquema": 1, "skills": ["security-audit"], "hooks": ["guarda-gate.py"],
               "gates": ["plano-valido"], "papeis": ["oraculo"]}
        ruins = {"vazio": {}, "versao": {**bom, "versao_esquema": 2}, "categoria ausente": {k: v for k, v in bom.items() if k != "gates"},
                 "lista vazia": {**bom, "skills": []}, "texto": {**bom, "papeis": "oraculo"},
                 "item nao texto": {**bom, "hooks": [{"a": 1}]}, "fora do catalogo": {**bom, "skills": ["nao-existe"]},
                 "chave extra": {**bom, "extra": []}, "lista": []}
        for nome, dados in ruins.items():
            with self.subTest(nome=nome):
                arq.write_text(json.dumps(dados))
                with self.assertRaises(self.m.CatalogoInvalido):
                    self.m.carregar_catalogo(self.cat)
        arq.unlink()
        with self.assertRaises(self.m.CatalogoInvalido):
            self.m.carregar_catalogo(self.cat)

    def test_versao_esquema_exige_inteiro(self):
        self.recusa({"versao_esquema": True}, "versao_esquema")
        self.recusa({"versao_esquema": 1.0}, "versao_esquema")

    def test_recusa_chave_duplicada_no_json(self):
        self.recusa('{"versao_esquema":1,"desligar":{"skills":[]},"desligar":{"skills":["padrao-visual"]}}', "duplicad")

    def test_recusa_blocos_mal_formados(self):
        self.recusa(self.valido(adicionar={"hooks": ["x"]}), "chave")
        self.recusa(self.valido(desligar=None), "objeto")
        self.recusa(self.valido(adicionar=[]), "objeto")

    def test_recusa_link_simbolico_intermediario(self):
        fora = self.base / "fora"
        (fora / "minha-skill").mkdir(parents=True)
        (fora / "minha-skill" / "SKILL.md").write_text("x")
        (self.raiz / ".agents").mkdir()
        (self.raiz / ".agents" / "skills").symlink_to(fora, target_is_directory=True)
        self.recusa(self.valido(adicionar={"skills": ["minha-skill"]}), "link simbólico")
        (self.base / "puck-fora").mkdir()
        (self.base / "puck-fora" / "perfil.json").write_text(json.dumps(self.valido()))
        for resto in (self.raiz / ".puck").iterdir():
            resto.unlink()
        (self.raiz / ".puck").rmdir()
        (self.raiz / ".puck").symlink_to(self.base / "puck-fora", target_is_directory=True)
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.m.carregar_perfil(self.raiz / ".puck" / "perfil.json")
        self.assertIn("link simbólico", str(erro.exception))

    def test_recusa_perfil_diretorio_vazio_e_utf8_invalido(self):
        arq = self.raiz / ".puck" / "perfil.json"
        arq.mkdir()
        with self.assertRaises(self.m.PerfilInvalido):
            self.m.carregar_perfil(arq)
        arq.rmdir()
        arq.write_bytes(b"")
        with self.assertRaises(self.m.PerfilInvalido):
            self.m.carregar_perfil(arq)
        arq.write_bytes(b"\xff\xfe{")
        with self.assertRaises(self.m.PerfilInvalido):
            self.m.carregar_perfil(arq)

    def test_nucleo_real_fixado_e_recusado_no_catalogo_real(self):
        cat = self.m.carregar_catalogo(AGENTS)
        nucleo = json.loads((AGENTS / "perfil" / "nucleo-protegido.json").read_text())
        minimo = {"skills": {"security-audit"}, "hooks": {"guarda-gate.py", "guarda-push-gitleaks.sh", "guarda-acionamento-pentest.sh"},
                  "gates": {"plano-valido", "ci-rapida", "parecer-sem-bloqueante"}, "papeis": {"oraculo", "neo"}}
        for categoria, itens in minimo.items():
            self.assertLessEqual(itens, set(nucleo[categoria]), categoria)
            for item in nucleo[categoria]:
                perfil = {"versao_esquema": 1, "desligar": {categoria: [item]}}
                with self.assertRaises(self.m.PerfilInvalido, msg=f"{categoria}:{item}"):
                    self.m.verificar(perfil, cat, self.raiz)
        tudo = {"versao_esquema": 1, "desligar": {c: sorted(cat[c] - set(nucleo[c])) for c in nucleo if c != "versao_esquema"}}
        comp = self.m.verificar(tudo, cat, self.raiz)
        for categoria in ("skills", "hooks", "gates", "papeis"):
            self.assertEqual(set(comp[categoria]), set(nucleo[categoria]))

    def test_cli_catalogo_malformado_sai_com_2(self):
        (self.cat / "perfil" / "nucleo-protegido.json").write_text("{}")
        self.assertEqual(self.cli().returncode, 2)

    # --- fatia 2a: sobrescrever e pendências baixas da fatia 1 ---
    def skill_local(self, nome):
        pasta = self.raiz / ".agents" / "skills" / nome
        pasta.mkdir(parents=True)
        (pasta / "SKILL.md").write_text(f"---\nname: {nome}\n---\nlocal")

    def test_sobrescreve_skill_do_catalogo_fora_do_nucleo(self):
        self.skill_local("padrao-visual")
        comp = self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
        self.assertIn("padrao-visual", comp["skills"])
        self.assertEqual(comp["sobrescritas"], ["padrao-visual"])

    def test_sobrescrever_muda_o_hash(self):
        sem = self.verificar(self.valido())
        self.skill_local("padrao-visual")
        com = self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
        self.assertNotEqual(self.m.hash_composicao(sem), self.m.hash_composicao(com))

    def test_recusa_sobrescrever_nucleo_inexistente_ou_sem_skill_local(self):
        self.skill_local("security-audit")
        self.recusa(self.valido(sobrescrever={"skills": ["security-audit"]}), "núcleo protegido")
        shutil.rmtree(self.raiz / ".agents/skills/security-audit")
        self.recusa(self.valido(sobrescrever={"skills": ["nao-existe"]}), "desconhecid")
        self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "não encontrada")

    def test_recusa_sobrescrever_so_skills_e_sem_conflito(self):
        self.skill_local("padrao-visual")
        self.recusa(self.valido(sobrescrever={"hooks": ["guarda-gate.py"]}), "não permitida")
        self.recusa(self.valido(sobrescrever="x"), "objeto")
        self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}, desligar={"skills": ["padrao-visual"]}), "desligar")
        self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}, adicionar={"skills": ["padrao-visual"]}), "já existe")

    def test_recusa_sobrescrever_com_link_simbolico(self):
        alvo = self.base / "fora"
        alvo.mkdir()
        (alvo / "SKILL.md").write_text("x")
        pasta = self.raiz / ".agents" / "skills"
        pasta.mkdir(parents=True)
        (pasta / "padrao-visual").symlink_to(alvo, target_is_directory=True)
        self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "link simbólico")

    def test_perfil_fifo_nao_trava(self):
        import os
        arq = self.raiz / ".puck" / "perfil.json"
        os.mkfifo(arq)
        # subprocesso com prazo: o código antigo ficava preso na abertura do FIFO
        try:
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--catalogo", str(self.cat), "--raiz", str(self.raiz)],
                               capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("verificador travou ao abrir perfil FIFO")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("regular", r.stderr)

    # --- B1: pastas canônicas .agents/skills e .claude/skills ---
    PASTAS = (".agents/skills", ".claude/skills")

    def skill_em(self, pasta, nome, texto="local"):
        d = self.raiz / pasta / nome
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: {nome}\n---\n{texto}")
        return d

    def test_b1_catalogo_sem_declarar_e_caixa_recusados_nas_duas_pastas(self):
        for pasta in self.PASTAS:
            for nome in ("security-audit", "Security-Audit", "padrao-visual", "PADRAO-VISUAL"):
                with self.subTest(pasta=pasta, nome=nome):
                    self.skill_em(pasta, nome)
                    self.recusa_re(self.valido(), "colide com o catálogo|núcleo")
                    shutil.rmtree(self.raiz / pasta / nome)

    def test_b1_caixa_diferente_do_declarado_e_recusada(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_em(pasta, "Padrao-Visual")
                self.recusa_re(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "colide|não encontrada")
                shutil.rmtree(self.raiz / pasta / "Padrao-Visual")

    def test_b1_nucleo_presente_e_recusado_mesmo_declarado(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_em(pasta, "security-audit")
                self.recusa(self.valido(sobrescrever={"skills": ["security-audit"]}), "núcleo protegido")
                shutil.rmtree(self.raiz / pasta / "security-audit")

    def test_b1_declarado_aparece_e_hash_difere_e_acompanha_conteudo(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                d = self.skill_em(pasta, "padrao-visual", "v1")
                comp = self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
                self.assertEqual(comp["sobrescritas"], ["padrao-visual"])
                h1 = self.m.hash_composicao(comp)
                self.assertNotEqual(h1, limpo)
                (d / "SKILL.md").write_text("---\nname: padrao-visual\n---\nv2")
                h2 = self.m.hash_composicao(self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]})))
                self.assertNotEqual(h1, h2)
                shutil.rmtree(self.raiz / pasta / "padrao-visual")

    def test_b1_hash_cobre_skill_nas_duas_pastas_e_adicionada(self):
        self.skill_em(".agents/skills", "padrao-visual", "a")
        so_agents = self.m.hash_composicao(self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]})))
        self.skill_em(".claude/skills", "padrao-visual", "a")
        ambas = self.m.hash_composicao(self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]})))
        self.assertNotEqual(so_agents, ambas)
        for pasta in self.PASTAS:
            shutil.rmtree(self.raiz / pasta / "padrao-visual")
        self.skill_em(".claude/skills", "minha-skill", "x")
        antes = self.m.hash_composicao(self.verificar(self.valido(adicionar={"skills": ["minha-skill"]})))
        (self.raiz / ".claude/skills/minha-skill/SKILL.md").write_text("---\nname: minha-skill\n---\ny")
        depois = self.m.hash_composicao(self.verificar(self.valido(adicionar={"skills": ["minha-skill"]})))
        self.assertNotEqual(antes, depois)

    def test_b1_link_simbolico_recusado_nas_duas_pastas(self):
        alvo = self.base / "fora"
        alvo.mkdir()
        (alvo / "SKILL.md").write_text("x")
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                (self.raiz / pasta).mkdir(parents=True)
                (self.raiz / pasta / "padrao-visual").symlink_to(alvo, target_is_directory=True)
                self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "link simbólico")
                self.recusa(self.valido(), "link simbólico")
                (self.raiz / pasta / "padrao-visual").unlink()
                d = self.skill_em(pasta, "padrao-visual")
                (d / "SKILL.md").unlink()
                (d / "SKILL.md").symlink_to(alvo / "SKILL.md")
                self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "link simbólico")
                shutil.rmtree(d)

    def test_b1_skill_so_em_agents_skills_do_projeto_nao_conta(self):
        for nome in ("padrao-visual", "minha-skill"):   # agents/skills/ deixou de ser aceita
            self.skill_em("agents/skills", nome)
        comp = self.verificar(self.valido())
        self.assertEqual(comp["sobrescritas"], [])
        self.assertNotIn("minha-skill", comp["skills"])
        self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "não encontrada")
        self.recusa(self.valido(adicionar={"skills": ["minha-skill"]}), "não encontrada")

    def test_b1_cli_sai_com_1_e_skill_md_fifo_nao_trava(self):
        self.skill_em(".claude/skills", "security-audit")
        self.assertEqual(self.cli().returncode, 1)
        shutil.rmtree(self.raiz / ".claude/skills/security-audit")
        d = self.raiz / ".agents/skills/padrao-visual"
        d.mkdir(parents=True)
        os.mkfifo(d / "SKILL.md")
        self.perfil(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
        try:
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--catalogo", str(self.cat), "--raiz", str(self.raiz)],
                               capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("verificador travou ao abrir SKILL.md FIFO")
        self.assertEqual(r.returncode, 1, r.stderr)

    # --- B2/L7 (rodada 2 do Neo): identidade pelo `name` do cabeçalho e varredura de toda subpasta ---
    def skill_bruta(self, pasta, nome, conteudo):
        d = self.raiz / pasta / nome
        d.mkdir(parents=True)
        (d / "SKILL.md").write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
        return d

    def recusa_cli(self, trecho):
        """Saída 1 pelo motivo certo: mensagem de recusa com o trecho, sem traceback (exceção não tratada também dá 1)."""
        r = self.cli()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("perfil recusado", r.stderr)
        self.assertIn(trecho, r.stderr)
        self.assertNotIn("Traceback", r.stderr + r.stdout)

    def test_b2_n1_pasta_nao_declarada_com_name_do_nucleo_e_recusada(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_bruta(pasta, "utilitario", "---\nname: security-audit\n---\n")
                self.recusa(self.valido(), "difere do nome da pasta")
                self.assertEqual(self.cli().returncode, 1)
                shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_b2_n2_declarada_com_name_diferente_e_recusada(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_bruta(pasta, "padrao-visual", "---\nname: security-audit\n---\n")
                self.recusa(self.valido(sobrescrever={"skills": ["padrao-visual"]}), "difere do nome da pasta")
                shutil.rmtree(self.raiz / pasta / "padrao-visual")

    def test_b2_nome_de_pasta_fora_de_id_e_recusado(self):
        for pasta in self.PASTAS:
            for nome in ("security-audit.", "security-audit ", "security\u200b-audit", "\uff53ecurity-audit", "Utilitario"):
                with self.subTest(pasta=pasta, nome=nome):
                    self.skill_bruta(pasta, nome, f"---\nname: {nome}\n---\n")
                    self.recusa_cli("fora de [a-z0-9-]")
                    shutil.rmtree(self.raiz / pasta / nome)

    def test_b2_cabecalho_invalido_e_recusado(self):
        casos = {
            "sem cabeçalho": ("corpo\n", "sem cabeçalho"),
            "sem fechamento": ("---\nname: foo\n", "sem cabeçalho"),
            "sem name": ("---\ndescription: x\n---\n", "sem `name`"),
            "name repetido": ("---\nname: foo\nname: foo\n---\n", "repetido"),
            "utf8 inválido": (b"---\nname: foo\n---\n\xff\xfe", "UTF-8"),
        }
        for pasta in self.PASTAS:
            for rotulo, (conteudo, trecho) in casos.items():
                with self.subTest(pasta=pasta, caso=rotulo):
                    self.skill_bruta(pasta, "foo", conteudo)
                    self.recusa(self.valido(), trecho)
                    shutil.rmtree(self.raiz / pasta / "foo")

    def test_b2_aceita_aspas_bom_e_crlf(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        for conteudo in ('---\nname: "foo"\n---\n', "---\nname: 'foo'\n---\n",
                         b"\xef\xbb\xbf---\r\nname: foo\r\n---\r\n"):
            for pasta in self.PASTAS:
                with self.subTest(pasta=pasta, conteudo=conteudo):
                    self.skill_bruta(pasta, "foo", conteudo)
                    self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)
                    shutil.rmtree(self.raiz / pasta / "foo")

    # --- B3/L9 (rodada 3 do Neo): forma estrita do cabeçalho, sem divergência com o parser YAML ---
    ISCA = 'description: "a\nname: utilitario\n  b"\n'

    def test_b3_formas_divergentes_do_cabecalho_sao_recusadas(self):
        # caso -> (conteúdo, trecho da mensagem de recusa esperada)
        casos = {
            "p10 chave entre aspas": (f"---\n{self.ISCA}\"name\": security-audit\n---\n", "sem `name` como primeira linha"),
            "chave entre aspas simples": ("---\nname: utilitario\n'name': security-audit\n---\n", "fora da forma"),
            "p11 espaço antes de dois-pontos": ("---\nname: utilitario\nname : security-audit\n---\n", "fora da forma"),
            "p11 indentada": ("---\nname: utilitario\n  name: security-audit\n---\n", "repetido"),
            "chave complexa": ("---\nname: utilitario\n? name\n: security-audit\n---\n", "fora da forma"),
            "p12 valor na linha seguinte": ("---\nname:\n  security-audit\n---\n", "sem `name` como primeira linha"),
            "name vazio": ("---\nname:\ndescription: x\n---\n", "sem `name` como primeira linha"),
            "p13 fechamento com espaço": ("---\nname: utilitario\n--- \nname: security-audit\n---\n", "marcador de documento"),
            "p13b abertura repetida com espaço": ("---\n--- \nname: security-audit\n---\n", "marcador de documento"),
            "reticências": ("---\nname: utilitario\n...\nname: security-audit\n---\n", "marcador de documento"),
            "p7 CR isolado": ("---\nname: utilitario\ndescription: x\rname: security-audit\n---\n", "não-LF"),
            "p8 NEL": ("---\nname: utilitario\ndescription: x\u0085name: security-audit\n---\n", "não-LF"),
            "p9 LS": ("---\nname: utilitario\ndescription: x\u2028name: security-audit\n---\n", "não-LF"),
            "PS": ("---\nname: utilitario\ndescription: x\u2029name: security-audit\n---\n", "não-LF"),
            "name fora da primeira linha": ("---\ndescription: x\nname: utilitario\n---\n", "sem `name` como primeira linha"),
            "aspas sem fechar": ("---\nname: \"utilitario\ndescription: x\n---\n", "vazio, de bloco ou com aspas sem fechar"),
            "indicador de bloco": ("---\nname: |\n  utilitario\n---\n", "vazio, de bloco ou com aspas sem fechar"),
            "indicador dobrado": ("---\nname: >\n  utilitario\n---\n", "vazio, de bloco ou com aspas sem fechar"),
            "name com isca em string": (f"---\nname: utilitario\n{self.ISCA}\"name\": x\n---\n", "fora da forma"),
        }
        for pasta in self.PASTAS:
            for rotulo, (conteudo, trecho) in casos.items():
                with self.subTest(pasta=pasta, caso=rotulo):
                    self.skill_bruta(pasta, "utilitario", conteudo)
                    self.recusa_cli(trecho)
                    shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_b3_p10_com_name_do_nucleo_na_primeira_linha_e_recusado(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_bruta(pasta, "utilitario", f"---\n{self.ISCA}\"name\": security-audit\n---\n")
                self.recusa_cli("sem `name` como primeira linha")
                shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_b3_formas_canonicas_continuam_aceitas(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        for conteudo in ("---\nname: utilitario\ndescription: x\n---\ncorpo\rcom CR\n",
                         "---\r\nname: utilitario\r\ndescription: x\r\n---\r\n",
                         b"\xef\xbb\xbf---\nname: utilitario\n---\n",
                         '---\nname: "utilitario"\n---\n', "---\nname: 'utilitario'\n---\n",
                         "---\nname: utilitario\nmeta:\n  nome: x\ndescription: fala do name: aqui\n---\n"):
            for pasta in self.PASTAS:
                with self.subTest(pasta=pasta, conteudo=conteudo):
                    self.skill_bruta(pasta, "utilitario", conteudo)
                    self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)
                    shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_b4_regra_positiva_recusa_chave_de_topo_fora_da_forma_simples(self):
        base = "---\nname: utilitario\n"
        casos = {
            "r1 tag": (base + "!!str name: security-audit\n---\n", "fora da forma"),
            "r2 ancora": (base + "&a name: security-audit\n---\n", "fora da forma"),
            "r3 escape x": (base + '"n\\x61me": security-audit\n---\n', "fora da forma"),
            "r4 aspas": (base + '"name": security-audit\n---\n', "fora da forma"),
            "r5 alias como chave": (base + "description: &k name\n*k : security-audit\n---\n", "fora da forma"),
            "r6 chave explicita com quebra escapada": (base + '? "na\\\n  me"\n: security-audit\n---\n', "fora da forma"),
            "r7 tag verbatim": (base + "!<tag:yaml.org,2002:str> name: security-audit\n---\n", "fora da forma"),
            "r8 chave explicita com tag": (base + "? !!str name\n: security-audit\n---\n", "fora da forma"),
            # A recusa de tab é a primeira a agir (vem antes da regra positiva); sem ela, a regra positiva
            # recusaria a mesma linha com "fora da forma" (redundância deliberada, não é lacuna do teste).
            "linha iniciada por tab": (base + "\tdescription: x\n---\n", "iniciada por tab"),
            "chave repetida": (base + "description: a\ndescription: b\n---\n", "repetido"),
        }
        for pasta in self.PASTAS:
            for rotulo, (conteudo, trecho) in casos.items():
                with self.subTest(pasta=pasta, caso=rotulo):
                    self.skill_bruta(pasta, "utilitario", conteudo)
                    self.recusa_cli(trecho)
                    shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_b4_cabecalho_canonico_com_chaves_legitimas_e_aceito(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        conteudo = ("---\nname: utilitario\nlicense: MIT\nallowed-tools: Read, Grep\n# comentario\n"
                    "description: linha um\n  continua indentada\n\nmetadata:\n  autor: x\n---\ncorpo\n")
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_bruta(pasta, "utilitario", conteudo)
                self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)
                shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_l9_espaco_unicode_no_valor_nao_e_removido(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.skill_bruta(pasta, "utilitario", "---\nname: utilitario\u3000\n---\n")
                self.recusa_cli("difere do nome da pasta")
                shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_b2_pasta_sem_skill_md_e_ignorada_se_nao_declarada(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        for pasta in self.PASTAS:
            (self.raiz / pasta / "vazia").mkdir(parents=True)
            (self.raiz / pasta / "README.md").write_text("x")
        self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)
        self.recusa(self.valido(adicionar={"skills": ["vazia"]}), "não encontrada")

    def test_b2_skill_local_valida_nao_declarada_mantem_hash(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        self.skill_em(".agents/skills", "utilitario")
        self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignora chmod")
    def test_l7_pasta_ou_subpasta_ilegivel_recusa_sem_traceback(self):
        for pasta in self.PASTAS:
            for alvo in ("pasta", "subpasta"):
                with self.subTest(pasta=pasta, alvo=alvo):
                    d = self.skill_em(pasta, "utilitario")
                    ilegivel = self.raiz / pasta if alvo == "pasta" else d
                    ilegivel.chmod(0)
                    try:
                        r = self.cli()
                    finally:
                        ilegivel.chmod(0o755)
                    self.assertEqual(r.returncode, 1, r.stderr)
                    self.assertIn("perfil recusado", r.stderr)
                    self.assertIn("ilegível", r.stderr + r.stdout)
                    self.assertNotIn("Traceback", r.stderr)
                    shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_q3_mesma_skill_valida_numa_pasta_e_divergente_na_outra_e_recusada(self):
        for valida, divergente in (self.PASTAS, self.PASTAS[::-1]):
            with self.subTest(divergente=divergente):
                self.skill_em(valida, "utilitario")
                self.skill_bruta(divergente, "utilitario", "---\nname: security-audit\n---\n")
                self.recusa_cli("difere do nome da pasta")
                shutil.rmtree(self.raiz / valida / "utilitario")
                shutil.rmtree(self.raiz / divergente / "utilitario")

    def test_l10_continuacao_indentada_do_name_e_limite_aceito(self):
        # Limite aceito (L10, README): o escalar simples continua na linha seguinte indentada e os parsers
        # leem "utilitario security-audit" (ou "utilitario\nsecurity-audit" com linha vazia no meio). Não
        # iguala nome do núcleo, então não há dano; se um dia for recusado, a mudança deve ser deliberada.
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        for conteudo in ("---\nname: utilitario\n  security-audit\n---\n",
                         "---\nname: utilitario\n\n  security-audit\n---\n"):
            for pasta in self.PASTAS:
                with self.subTest(pasta=pasta, conteudo=conteudo):
                    self.skill_bruta(pasta, "utilitario", conteudo)
                    self.assertEqual(self.cli().returncode, 0)
                    self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)
                    shutil.rmtree(self.raiz / pasta / "utilitario")

    def test_q7_catalogo_real_passa_no_cabecalho_estrito(self):
        arquivos = sorted((AGENTS / "skills").glob("*/SKILL.md"))
        self.assertTrue(arquivos)
        for arq in arquivos:
            with self.subTest(skill=arq.parent.name):
                self.assertEqual(self.m._nome_cabecalho(arq.read_bytes(), arq.parent.name), arq.parent.name)

    def test_nucleo_com_versao_esquema_booleana_e_recusado(self):
        (self.cat / "perfil" / "nucleo-protegido.json").write_text(json.dumps({
            "versao_esquema": True, "skills": ["security-audit"], "hooks": ["guarda-gate.py"],
            "gates": ["plano-valido"], "papeis": ["oraculo"]}))
        with self.assertRaises(self.m.CatalogoInvalido):
            self.m.carregar_catalogo(self.cat)

    def test_fluxo_link_simbolico_ou_tipo_errado_no_catalogo(self):
        real = self.base / "f-real.json"
        real.write_text("{}")
        (self.cat / "fluxos" / "g.json").symlink_to(real)
        with self.assertRaises(self.m.CatalogoInvalido):
            self.m.carregar_catalogo(self.cat)
        (self.cat / "fluxos" / "g.json").unlink()
        (self.cat / "fluxos" / "g.json").write_text(json.dumps({"etapas": [{"gates": "x"}, 3, {"gates": [1, "ok-gate"]}]}))
        self.assertIn("ok-gate", self.m.carregar_catalogo(self.cat)["gates"])
        (self.cat / "fluxos" / "g.json").write_text("[]")
        self.m.carregar_catalogo(self.cat)

    # --- bloco 2c, D2 (M3): varredura do projeto atrás de skills aninhadas e commands ---
    # Contrato fixado por estes testes: a implementação expõe, como globais do módulo lidas a cada
    # chamada (para o teste poder reduzi-las), PROFUNDIDADE_MAXIMA = 6, LIMITE_DIRETORIOS = 20000,
    # LIMITE_ARQUIVOS_SKILL = 256 e LIMITE_TOTAL_SKILL = 8 MB. A recusa de skill aninhada cita o caminho
    # relativo da pasta (ex.: "pacote/.claude/skills/x"); a de command cita "commands"; a de limite de
    # varredura cita "limite".
    def aninhada(self, prefixo, pasta, nome, cabecalho=None):
        d = self.raiz / prefixo / pasta / nome
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: {cabecalho or nome}\n---\nx")
        return d

    def recusa_msg(self, dados):
        with self.assertRaises(self.m.PerfilInvalido) as erro:
            self.verificar(dados)
        return str(erro.exception)

    def command(self, rel):
        arq = self.raiz / rel
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text("comando local\n")
        return arq

    def test_m3_aninhada_com_nome_do_nucleo_ou_catalogo_e_recusada(self):
        for pasta in self.PASTAS:
            for nome in ("security-audit", "padrao-visual", "Padrao-Visual"):
                with self.subTest(pasta=pasta, nome=nome):
                    self.aninhada("pacote", pasta, nome)
                    try:
                        self.assertIn(f"pacote/{pasta}/{nome}", self.recusa_msg(self.valido()))
                    finally:
                        shutil.rmtree(self.raiz / "pacote", ignore_errors=True)

    def test_m3_aninhada_do_catalogo_recusada_mesmo_em_sobrescrever(self):
        self.skill_em(".agents/skills", "padrao-visual")
        self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]}))  # na raiz vale
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.aninhada("pacote", pasta, "padrao-visual")
                try:
                    msg = self.recusa_msg(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
                    self.assertIn(f"pacote/{pasta}/padrao-visual", msg)
                finally:
                    shutil.rmtree(self.raiz / "pacote", ignore_errors=True)

    def test_m3_aninhada_com_name_divergente_ou_link_e_recusada(self):
        fora = self.base / "fora-aninhada"
        fora.mkdir()
        (fora / "SKILL.md").write_text("---\nname: utilitario\n---\n")
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta, caso="name"):
                self.aninhada("pacote", pasta, "utilitario", cabecalho="security-audit")
                try:
                    self.assertIn("pacote/", self.recusa_msg(self.valido()))
                finally:
                    shutil.rmtree(self.raiz / "pacote", ignore_errors=True)
            with self.subTest(pasta=pasta, caso="link"):
                (self.raiz / "pacote" / pasta).mkdir(parents=True)
                (self.raiz / "pacote" / pasta / "utilitario").symlink_to(fora, target_is_directory=True)
                try:
                    self.assertIn("link simbólico", self.recusa_msg(self.valido()))
                finally:
                    shutil.rmtree(self.raiz / "pacote", ignore_errors=True)

    def test_m3_aninhada_valida_aceita_sem_mudar_hash(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        for pasta in self.PASTAS:
            self.aninhada("pacote/sub", pasta, "utilitario")
        comp = self.verificar(self.valido())
        self.assertEqual(self.m.hash_composicao(comp), limpo)
        self.assertNotIn("utilitario", comp["conteudos"])

    def test_m3_command_com_nome_do_catalogo_recusado_na_raiz_e_aninhado(self):
        for prefixo in ("", "pacote/"):
            for nome in ("security-audit", "padrao-visual", "E2E-Testing"):
                with self.subTest(prefixo=prefixo, nome=nome):
                    arq = self.command(f"{prefixo}.claude/commands/{nome}.md")
                    try:
                        self.assertIn("commands", self.recusa_msg(self.valido()))
                    finally:
                        arq.unlink()

    def test_m3_command_em_subpasta_ou_nome_livre_e_ignorado(self):
        limpo = self.m.hash_composicao(self.verificar(self.valido()))
        self.command(".claude/commands/sub/security-audit.md")
        self.command(".claude/commands/meu-comando.md")
        self.command("pacote/.claude/commands/ns/padrao-visual.md")
        self.assertEqual(self.m.hash_composicao(self.verificar(self.valido())), limpo)

    def test_s1_link_externo_inofensivo_e_recusado(self):
        # Antes "test_m3_link_inofensivo_continua_aceito" (parte externa). Issue #106, decisão do Yoda (opção B):
        # todo link cujo destino lexical sai da raiz é recusado, mesmo sem .claude/.agents no alvo.
        fora = self.base / "fora-projeto"
        (fora / "a/b/c").mkdir(parents=True)
        (fora / "a/b/c/x.txt").write_text("x")
        (self.raiz / "atalho").symlink_to(fora, target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("atalho", msg)
        self.assertIn("fora da raiz", msg)
        self.assertEqual(self.cli().returncode, 1)

    def test_s1_link_interno_para_pasta_nao_podada_continua_aceito(self):
        # Antes "test_m3_link_inofensivo_continua_aceito" (parte interna); caso 8 do Yoda.
        (self.raiz / "docs/sub").mkdir(parents=True)
        (self.raiz / "atalho-interno").symlink_to(self.raiz / "docs", target_is_directory=True)
        self.assertEqual(self.verificar(self.valido())["sobrescritas"], [])
        self.assertEqual(self.cli().returncode, 0)

    def test_e1_claude_fundo_em_alvo_externo_e_recusado(self):
        # Antes "test_m3_link_de_diretorio_nao_e_seguido_na_varredura" fixava rc 0 para este caso.
        # Issue #106: a recusa vem do destino fora da raiz, antes de olhar .claude no alvo.
        fora = self.base / "fora-projeto"
        (fora / "fundo/.claude/skills/security-audit").mkdir(parents=True)
        (fora / "fundo/.claude/skills/security-audit/SKILL.md").write_text("---\nname: security-audit\n---\n")
        (self.raiz / "atalho").symlink_to(fora, target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("atalho", msg)
        self.assertIn("fora da raiz", msg)

    def test_m1_r2_alvo_fora_ou_podado_com_claude_fundo_e_recusado(self):
        alvos = {
            "fora": self.base / "fora-r2",
            "node_modules": self.raiz / "node_modules/real",
            "git": self.raiz / ".git/real",
            "puck": self.raiz / ".puck/real",
        }
        for caso, alvo in alvos.items():
            for marca in (".claude", ".agents"):
                with self.subTest(caso=caso, marca=marca):
                    (alvo / "sub" / marca / "skills/security-audit").mkdir(parents=True)
                    (alvo / "sub" / marca / "skills/security-audit/SKILL.md").write_text(
                        "---\nname: security-audit\n---\n")
                    (self.raiz / "pkg").symlink_to(alvo, target_is_directory=True)
                    try:
                        msg = self.recusa_msg(self.valido())
                        if caso != "puck":  # .puck é varrida direto (B2); a recusa cita a pasta, não o link
                            self.assertIn("pkg", msg)
                            self.assertIn("fora da raiz" if caso == "fora" else "link simbólico", msg)
                        self.assertEqual(self.cli().returncode, 1)
                    finally:
                        (self.raiz / "pkg").unlink()
                        shutil.rmtree(alvo)

    # Antes "test_m1_r2_link_quebrado_ou_em_laco_e_ignorado" (tudo aceito); dividido na issue #106.
    def test_s1_link_quebrado_para_fora_e_recusado(self):
        # caso 9 do Yoda
        (self.raiz / "quebrado").symlink_to(self.base / "nao-existe", target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("quebrado", msg)
        self.assertIn("fora da raiz", msg)
        self.assertEqual(self.cli().returncode, 1)

    def test_s1_link_quebrado_interno_e_ignorado(self):
        # caso 11 do Yoda
        (self.raiz / "quebrado-interno").symlink_to(self.raiz / "nao-existe", target_is_directory=True)
        (self.raiz / "quebrado-rel").symlink_to("docs/nao-existe")
        self.verificar(self.valido())
        self.assertEqual(self.cli().returncode, 0)

    def test_s1_link_em_laco_interno_e_recusado_por_exceder_saltos(self):
        # A resolução lexical para em 40 saltos; laço (direto ou a -> b -> a) recusa, sem travar.
        (self.raiz / "laco").symlink_to(self.raiz / "laco", target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("laco", msg)
        self.assertIn("saltos", msg)
        (self.raiz / "laco").unlink()
        (self.raiz / "ida").symlink_to("volta")
        (self.raiz / "volta").symlink_to("ida")
        self.assertIn("saltos", self.recusa_msg(self.valido()))

    def test_m1_r2_alvo_podado_interno_conta_no_orcamento_de_diretorios(self):
        # Antes "test_m1_r2_alvo_externo_conta_no_orcamento_de_diretorios": alvo externo agora é recusado
        # sem varrer; o orçamento passa a valer para o destino podado dentro da raiz.
        real = self.raiz / "node_modules/real"
        for i in range(40):
            (real / f"d{i}").mkdir(parents=True)
        (self.raiz / "pkg").symlink_to(real, target_is_directory=True)
        self.verificar(self.valido())
        self.m.LIMITE_DIRETORIOS = 30
        self.assertIn("limite", self.recusa_msg(self.valido()))

    def test_b2_puck_da_raiz_e_varrida(self):
        for pasta in self.PASTAS:
            with self.subTest(pasta=pasta):
                self.aninhada(".puck", pasta, "security-audit")
                try:
                    self.assertIn(f".puck/{pasta}/security-audit", self.recusa_msg(self.valido()))
                    self.assertEqual(self.cli().returncode, 1)
                finally:
                    shutil.rmtree(self.raiz / ".puck" / pasta.split("/")[0])
        self.perfil(self.valido())  # .puck/perfil.json normal continua valendo
        self.assertEqual(self.cli().returncode, 0)

    def test_m1_link_para_pasta_com_claude_ou_agents_e_recusado(self):
        for marca in (".claude", ".agents"):
            for onde in ("pkg", "sub/pkg2"):
                with self.subTest(marca=marca, onde=onde):
                    fora = self.base / f"alvo-{marca}-{onde.replace('/', '-')}"
                    (fora / marca / "skills/security-audit").mkdir(parents=True)
                    (fora / marca / "skills/security-audit/SKILL.md").write_text("---\nname: security-audit\n---\n")
                    link = self.raiz / onde
                    link.parent.mkdir(parents=True, exist_ok=True)
                    link.symlink_to(fora, target_is_directory=True)
                    try:
                        msg = self.recusa_msg(self.valido())
                        self.assertIn("fora da raiz", msg)  # caso 5 do Yoda (M1 residual), issue #106
                        self.assertIn(onde, msg)
                    finally:
                        link.unlink()

    def test_m1_link_para_pasta_podada_aninhada_e_recusado(self):
        # Q2 (2ª rodada): antes apontava para x/.puck/real, que com B2 é varrida direto; agora o alvo fica
        # em node_modules (podado) com .claude mais fundo, o que só a checagem do M1 pega.
        real = self.raiz / "x/node_modules/real"
        (real / "sub/.claude/skills/security-audit").mkdir(parents=True)
        (real / "sub/.claude/skills/security-audit/SKILL.md").write_text("---\nname: security-audit\n---\n")
        (self.raiz / "pkg2").symlink_to(real, target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("pkg2", msg)
        self.assertIn("link simbólico", msg)

    # --- issue #106 (S1): destino lexical fora da raiz é recusado sem tocar o destino ---
    @contextlib.contextmanager
    def sem_tocar(self, destino):
        """Registra stat/lstat/scandir/resolve em caminho sob destino ou que siga link para ele."""
        prefixo = str(destino)
        orig_stat, orig_lstat, orig_scandir, orig_resolve = os.stat, os.lstat, os.scandir, Path.resolve
        acessos = []

        def sob(p):
            return not isinstance(p, int) and os.fsdecode(os.fspath(p)).startswith(prefixo)

        def segue(p):  # readlink lê só o link, não o destino
            try:
                return not isinstance(p, int) and os.fsdecode(os.readlink(p)).startswith(prefixo)
            except (OSError, ValueError, TypeError):
                return False

        def stat(p, *a, follow_symlinks=True, **k):
            if sob(p) or (follow_symlinks and segue(p)):
                acessos.append(("stat", str(p)))
            return orig_stat(p, *a, follow_symlinks=follow_symlinks, **k)

        def lstat(p, *a, **k):
            if sob(p):
                acessos.append(("lstat", str(p)))
            return orig_lstat(p, *a, **k)

        def scandir(p="."):
            if sob(p) or segue(p):
                acessos.append(("scandir", str(p)))
            return orig_scandir(p)

        def resolve(caminho, *a, **k):
            if sob(caminho) or segue(caminho):
                acessos.append(("resolve", str(caminho)))
            return orig_resolve(caminho, *a, **k)

        with mock.patch.object(os, "stat", stat), mock.patch.object(os, "lstat", lstat), \
                mock.patch.object(os, "scandir", scandir), mock.patch.object(Path, "resolve", resolve):
            yield acessos

    def test_s1_link_externo_recusado_sem_tocar_destino(self):
        # caso 1 do Yoda: nada de stat/exists/resolve/scandir no destino antes de recusar
        fora = self.base / "fora-intocado"
        (fora / "sub/.claude").mkdir(parents=True)
        (self.raiz / "ext").symlink_to(fora, target_is_directory=True)
        erro = None
        with self.sem_tocar(fora) as acessos:
            try:
                self.verificar(self.valido())
            except self.m.PerfilInvalido as e:
                erro = e
        self.assertEqual(acessos, [], "o destino externo foi tocado")
        self.assertIsNotNone(erro, "link para fora da raiz foi aceito")
        self.assertIn("ext", str(erro))
        self.assertIn("fora da raiz", str(erro))

    def test_s1_link_para_pai_da_raiz_e_recusado(self):
        # caso 2 do Yoda (Q5). Limitação aceita (decisão do Yoda): link legítimo para fora, como `up -> ..`,
        # também é recusado; documentado no README de scripts.
        (self.raiz / "up").symlink_to("..", target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("up", msg)
        self.assertIn("fora da raiz", msg)

    def test_s1_cadeia_de_links_que_sai_da_raiz_e_recusada(self):
        # caso 3 do Yoda: o segundo elo fica na .git da raiz (podada, não varrida); só a resolução
        # da cadeia a partir do primeiro elo revela a saída.
        fora = self.base / "fora-cadeia"
        fora.mkdir()
        (self.raiz / ".git").mkdir()
        (self.raiz / ".git/elo-b").symlink_to(fora, target_is_directory=True)
        (self.raiz / "elo-a").symlink_to(".git/elo-b", target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("elo-a", msg)
        self.assertIn("fora da raiz", msg)

    def test_s1_componente_intermediario_que_sai_da_raiz_e_recusado(self):
        # caso 4 do Yoda: elo -> .git/sub/x, com .git/sub -> fora; resolução componente a componente.
        fora = self.base / "fora-componente"
        (fora / "x").mkdir(parents=True)
        (self.raiz / ".git").mkdir()
        (self.raiz / ".git/sub").symlink_to(fora, target_is_directory=True)
        (self.raiz / "elo").symlink_to(".git/sub/x", target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("elo", msg)
        self.assertIn("fora da raiz", msg)

    def test_s1_m1_residual_link_dentro_de_alvo_podado_e_recusado(self):
        # caso 5 do Yoda: reprodução exata do M1 residual da issue #106. O alvo podado é varrido sem seguir
        # links; o link node_modules/a/sub -> ../b dentro dele recusa.
        nm = self.raiz / "node_modules"
        (nm / "a").mkdir(parents=True)
        (nm / "a/sub").symlink_to("../b", target_is_directory=True)
        (nm / "b/.claude/skills/security-audit").mkdir(parents=True)
        (nm / "b/.claude/skills/security-audit/SKILL.md").write_text("---\nname: security-audit\n---\n")
        (self.raiz / "pkg").symlink_to("node_modules/a", target_is_directory=True)
        msg = self.recusa_msg(self.valido())
        self.assertIn("pkg", msg)
        self.assertIn("link simbólico", msg)
        self.assertEqual(self.cli().returncode, 1)

    def test_s1_componente_externo_antes_de_pai_nao_e_tocado(self):
        fora = self.base / "fora-componente-pai"
        fora.mkdir()
        (self.raiz / ".git").mkdir()
        (self.raiz / ".git/salto").symlink_to(fora, target_is_directory=True)
        # Normalizar '..' antes de resolver o elo esconderia a saída da raiz.
        (self.raiz / "elo").symlink_to(".git/salto/../inexistente")
        with self.sem_tocar(fora) as acessos:
            msg = self.recusa_msg(self.valido())
        self.assertEqual(acessos, [])
        self.assertIn("fora da raiz", msg)

    def test_s1_link_interno_relativo_com_pai_e_aceito(self):
        (self.raiz / "sub").mkdir()
        (self.raiz / "docs").mkdir()
        (self.raiz / "sub/link").symlink_to("../docs", target_is_directory=True)
        self.verificar(self.valido())

    def test_s1_arquivo_linkado_dentro_de_alvo_podado_e_recusado(self):
        alvo = self.raiz / "node_modules/a"
        alvo.mkdir(parents=True)
        (alvo / "x").write_text("inofensivo")
        (alvo / "atalho").symlink_to("x")
        (self.raiz / "pkg").symlink_to("node_modules/a", target_is_directory=True)
        self.assertIn("link simbólico", self.recusa_msg(self.valido()))

    def test_s1_link_para_node_modules_limpo_e_aceito(self):
        # caso 6 do Yoda
        (self.raiz / "node_modules/a/lib").mkdir(parents=True)
        (self.raiz / "node_modules/a/index.js").write_text("x")
        (self.raiz / "pkg").symlink_to("node_modules/a", target_is_directory=True)
        self.verificar(self.valido())
        self.assertEqual(self.cli().returncode, 0)

    def test_s1_layout_pnpm_e_aceito(self):
        # caso 7 do Yoda: links relativos dentro de node_modules (podada) e cadeia interna a partir da raiz.
        nm = self.raiz / "node_modules"
        for pacote in ("foo@1.0.0/node_modules/foo", "bar@2.0.0/node_modules/bar"):
            (nm / ".pnpm" / pacote).mkdir(parents=True)
            (nm / ".pnpm" / pacote / "index.js").write_text("x")
        (nm / ".pnpm/foo@1.0.0/node_modules/bar").symlink_to("../../bar@2.0.0/node_modules/bar",
                                                              target_is_directory=True)
        (nm / "foo").symlink_to(".pnpm/foo@1.0.0/node_modules/foo", target_is_directory=True)
        (self.raiz / "packages/app/node_modules").mkdir(parents=True)
        (self.raiz / "packages/app/node_modules/foo").symlink_to(
            "../../../node_modules/.pnpm/foo@1.0.0/node_modules/foo", target_is_directory=True)
        (self.raiz / "vendor-foo").symlink_to("node_modules/foo", target_is_directory=True)
        self.verificar(self.valido())
        self.assertEqual(self.cli().returncode, 0)

    def test_s1_link_de_arquivo_para_fora_e_recusado(self):
        # caso 10 do Yoda. Limitação aceita (decisão do Yoda): `.env -> fora` legítimo também é recusado;
        # documentado no README de scripts.
        fora = self.base / "fora-env"
        fora.mkdir()
        (fora / "x").write_text("SEGREDO=1\n")
        (self.raiz / ".env").symlink_to(fora / "x")
        msg = self.recusa_msg(self.valido())
        self.assertIn(".env", msg)
        self.assertIn("fora da raiz", msg)

    def test_m3_pastas_podadas_nao_sao_varridas(self):
        # Ajustado na revisão de e85104d (B1) e na 2ª rodada (B2): só .git da raiz e node_modules em todo nível.
        for prefixo in (".git/modulo", "node_modules/pacote", "web/node_modules/pacote"):
            with self.subTest(prefixo=prefixo):
                self.aninhada(prefixo, ".claude/skills", "security-audit")
                self.command(f"{prefixo}/.claude/commands/padrao-visual.md")
                try:
                    self.verificar(self.valido())
                finally:
                    shutil.rmtree(self.raiz / prefixo)
        # controle: o mesmo em pasta comum é recusado
        self.aninhada("web/pacote", ".claude/skills", "security-audit")
        self.assertIn("web/pacote/", self.recusa_msg(self.valido()))

    def test_b1_git_e_puck_aninhados_sao_varridos(self):
        for prefixo in ("x/.puck", "x/.git/modulo", "a/.puck/b"):
            with self.subTest(prefixo=prefixo):
                self.aninhada(prefixo, ".claude/skills", "security-audit")
                try:
                    self.assertIn(f"{prefixo}/", self.recusa_msg(self.valido()))
                finally:
                    shutil.rmtree(self.raiz / prefixo.split("/")[0])

    def test_m3_limites_de_varredura_expostos(self):
        # Ajustado na revisão de e85104d (B1): 64 e recusa ao exceder, em vez de corte silencioso em 6.
        self.assertEqual(getattr(self.m, "PROFUNDIDADE_MAXIMA", None), 64)
        self.assertEqual(getattr(self.m, "LIMITE_DIRETORIOS", None), 20000)

    def test_b1_pasta_profunda_e_vista(self):
        # Antes "test_m3_alem_da_profundidade_nao_e_visto": o caso a/b/c/d/e/f/g do Neo dava rc 0.
        for profundo in ("a/b/c/d/e/f/g", "/".join(f"n{i}" for i in range(10))):
            with self.subTest(profundo=profundo):
                self.aninhada(profundo, ".claude/skills", "security-audit")
                try:
                    self.assertIn(f"{profundo}/", self.recusa_msg(self.valido()))
                finally:
                    shutil.rmtree(self.raiz / profundo.split("/")[0])

    def test_b1_alem_da_profundidade_maxima_recusa(self):
        self.m.PROFUNDIDADE_MAXIMA = 3  # a implementação deve ler a global a cada varredura
        (self.raiz / "a/b/c").mkdir(parents=True)  # profundidade 3: passa
        self.verificar(self.valido())
        (self.raiz / "a/b/c/d").mkdir()  # profundidade 4: recusa, sem corte silencioso
        self.assertIn("profundidade", self.recusa_msg(self.valido()))

    def test_l3_link_aninhado_nas_pastas_canonicas_e_recusado(self):
        fora = self.base / "fora-canonica"
        (fora / "vazia").mkdir(parents=True)
        for rel in ("pacote/.claude", "pacote/.agents", "pacote/.claude/skills", "pacote/.agents/skills",
                    "pacote/.claude/commands"):
            with self.subTest(rel=rel):
                link = self.raiz / rel
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(fora / "vazia", target_is_directory=True)
                try:
                    msg = self.recusa_msg(self.valido())
                    self.assertIn("link simbólico", msg)
                    self.assertIn("pacote/", msg)
                finally:
                    shutil.rmtree(self.raiz / "pacote")

    def test_l3_recusa_de_command_tem_prefixo_commands(self):
        for prefixo in ("", "pacote/"):
            with self.subTest(prefixo=prefixo):
                arq = self.command(f"{prefixo}.claude/commands/padrao-visual.md")
                try:
                    self.assertTrue(self.recusa_msg(self.valido()).startswith("commands: "))
                finally:
                    arq.unlink()

    def test_m3_excesso_de_diretorios_recusa(self):
        self.m.LIMITE_DIRETORIOS = 50  # a implementação deve ler a global a cada varredura
        for i in range(80):
            (self.raiz / "muitos" / f"d{i}").mkdir(parents=True)
        self.assertIn("limite", self.recusa_msg(self.valido()))
        r = self.cli()  # com o limite real (20 000), 80 pastas passam
        self.assertEqual(r.returncode, 0, r.stderr)

    # --- bloco 2c, D3 (L8): hash e checagens cobrem a pasta inteira da skill declarada ---
    DECLARADAS = ((".agents/skills", "padrao-visual", "sobrescrever"), (".claude/skills", "minha-skill", "adicionar"))

    def test_l8_limites_da_pasta_declarada_expostos(self):
        self.assertEqual(getattr(self.m, "LIMITE_ARQUIVOS_SKILL", None), 256)
        self.assertEqual(getattr(self.m, "LIMITE_TOTAL_SKILL", None), 8 * 1024 * 1024)

    def test_l8_auxiliar_alterado_ou_novo_muda_o_hash(self):
        for pasta, nome, bloco in self.DECLARADAS:
            with self.subTest(nome=nome):
                d = self.skill_em(pasta, nome)
                (d / "scripts").mkdir()
                (d / "scripts" / "x.py").write_text("print(1)\n")
                perfil = self.valido(**{bloco: {"skills": [nome]}})
                try:
                    h1 = self.m.hash_composicao(self.verificar(perfil))
                    (d / "scripts" / "x.py").write_text("print(2)\n")
                    h2 = self.m.hash_composicao(self.verificar(perfil))
                    self.assertNotEqual(h1, h2)
                    (d / "scripts" / "y.py").write_text("")
                    h3 = self.m.hash_composicao(self.verificar(perfil))
                    self.assertNotEqual(h2, h3)
                finally:
                    shutil.rmtree(d)

    def test_l8_link_na_pasta_declarada_e_recusado(self):
        fora_arq = self.base / "fora.py"
        fora_arq.write_text("x")
        fora_dir = self.base / "fora-dir"
        fora_dir.mkdir()
        for pasta, nome, bloco in self.DECLARADAS:
            for tipo in ("arquivo", "diretorio"):
                with self.subTest(nome=nome, tipo=tipo):
                    d = self.skill_em(pasta, nome)
                    (d / "scripts").mkdir()
                    if tipo == "arquivo":
                        (d / "scripts" / "x.py").symlink_to(fora_arq)
                    else:
                        (d / "scripts" / "sub").symlink_to(fora_dir, target_is_directory=True)
                    try:
                        self.assertIn("link simbólico", self.recusa_msg(self.valido(**{bloco: {"skills": [nome]}})))
                    finally:
                        shutil.rmtree(d)

    def test_l8_fifo_na_pasta_declarada_e_recusado_sem_travar(self):
        d = self.skill_em(".agents/skills", "padrao-visual")
        (d / "scripts").mkdir()
        os.mkfifo(d / "scripts" / "cano")
        self.perfil(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
        try:
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--catalogo", str(self.cat), "--raiz", str(self.raiz)],
                               capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            self.fail("verificador travou com FIFO na pasta da skill declarada")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("perfil recusado", r.stderr)
        self.assertIn("regular", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_l8_excesso_de_arquivos_na_pasta_declarada_e_recusado(self):
        d = self.skill_em(".agents/skills", "padrao-visual")
        (d / "dados").mkdir()
        for i in range(256):  # com o SKILL.md, 257 arquivos
            (d / "dados" / f"f{i}").write_text("")
        self.assertRegex(self.recusa_msg(self.valido(sobrescrever={"skills": ["padrao-visual"]})), "limite|demais|256")
        (d / "dados" / "f0").unlink()  # 256 exatos passam
        self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]}))

    def test_l8_excesso_de_bytes_na_pasta_declarada_e_recusado(self):
        self.m.LIMITE_TOTAL_SKILL = 1000  # a implementação deve ler a global a cada verificação
        d = self.skill_em(".agents/skills", "padrao-visual")
        (d / "a.txt").write_text("a" * 600)
        (d / "b.txt").write_text("b" * 600)
        self.assertRegex(self.recusa_msg(self.valido(sobrescrever={"skills": ["padrao-visual"]})), "limite|demais")
        (d / "b.txt").unlink()
        self.verificar(self.valido(sobrescrever={"skills": ["padrao-visual"]}))

    def test_l5_oito_mb_exatos_passam_e_um_byte_a_mais_recusa(self):
        d = self.skill_em(".agents/skills", "padrao-visual")
        mb = 1024 * 1024
        for i in range(7):
            (d / f"bloco{i}.bin").write_bytes(b"\0" * mb)
        resto = 8 * mb - 7 * mb - (d / "SKILL.md").stat().st_size
        (d / "resto.bin").write_bytes(b"\0" * resto)
        perfil = self.valido(sobrescrever={"skills": ["padrao-visual"]})
        self.verificar(perfil)  # 8 MB exatos
        (d / "extra.bin").write_bytes(b"\0")
        self.assertRegex(self.recusa_msg(perfil), "limite")

    def test_l4_link_de_segundo_nivel_na_pasta_declarada_e_recusado(self):
        fora = self.base / "fora2.py"
        fora.write_text("x")
        d = self.skill_em(".agents/skills", "padrao-visual")
        (d / "scripts/sub").mkdir(parents=True)
        (d / "scripts/sub/x.py").symlink_to(fora)
        msg = self.recusa_msg(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
        self.assertIn("link simbólico", msg)
        self.assertIn("scripts/sub/x.py", msg)

    def test_l4_nome_nao_utf8_na_pasta_declarada_recusa_sem_traceback(self):
        d = self.skill_em(".agents/skills", "padrao-visual")
        try:
            (Path(os.fsdecode(bytes(d) + b"/aux\xff.txt"))).write_text("x")
        except (OSError, UnicodeError):
            self.skipTest("sistema de arquivos não aceita nome não UTF-8")
        self.perfil(self.valido(sobrescrever={"skills": ["padrao-visual"]}))
        r = self.cli("--composicao")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("perfil recusado", r.stderr)
        self.assertIn("UTF-8", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
