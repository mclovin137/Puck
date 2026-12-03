"""Contrato do criar-projeto.py (v1.9.0 bloco 2d): validar, plano e verificar, sem rede nem subprocess."""
import ast
import copy
import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "agents/scripts/criar-projeto.py"
EXEMPLO = ROOT / "agents/skills/criar-projeto/references/manifesto-exemplo.json"
R = "exemplo/meu-projeto"
SHA = "0123456789abcdef0123456789abcdef01234567"
CABECALHO = "| id | afirmação | comando | esperado | real | ok |"

BASE = {"versao_esquema": 1, "dono": "exemplo", "nome": "meu-projeto", "visibilidade": "private",
        "descricao": "texto", "labels": [{"nome": "tipo:bug", "cor": "d73a4a", "descricao": "Defeito"}],
        "codeowners": ["@exemplo"], "protecao": "detectiva"}

RULESET = {"name": "puck-main-dev", "target": "branch", "enforcement": "active",
           "conditions": {"ref_name": {"include": ["refs/heads/main", "refs/heads/dev"], "exclude": []}},
           "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
                     {"type": "pull_request", "parameters": {"required_approving_review_count": 0,
                                                             "dismiss_stale_reviews_on_push": True,
                                                             "require_code_owner_review": False,
                                                             "require_last_push_approval": False,
                                                             "required_review_thread_resolution": False}}]}


def manifesto(**mudancas):
    m = copy.deepcopy(BASE)
    m.update(mudancas)
    return m


def esperado(codigo, contem=None, regex=None):
    return {"codigo": codigo, "contem": contem, "regex": regex}


class Base(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), f"script ausente: {SCRIPT}")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def gravar(self, nome, dados):
        caminho = self.dir / nome
        caminho.write_text(dados if isinstance(dados, str) else json.dumps(dados), encoding="utf-8")
        return caminho

    def rodar(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", timeout=30)

    def validar(self, m):
        return self.rodar("validar", "--manifesto", self.gravar("m.json", m))

    def plano(self, m=None):
        r = self.rodar("plano", "--manifesto", self.gravar("m.json", BASE if m is None else m))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def provas_ok(self, passos):
        provas = []
        nomes_labels = [p["comando"][-1] for p in passos if p["comando"][1:3] == ["label", "create"]]
        for p in passos:
            esp = p["esperado"]
            if p["captura"] == "sha_main":
                saida = SHA + "\n"
            elif esp["contem"] is not None:
                saida = "GraphQL: " + esp["contem"] + " with the name 'x'.\n"
            elif p["comando"][1:3] == ["label", "list"]:
                saida = "".join(f"{n}\n" for n in ["bug", *nomes_labels, "wontfix"])
            elif p["comando"][-1] == ".defaultBranchRef.name":
                saida = "dev\n"
            elif p["comando"][-1].endswith("/branches/main/protection"):
                saida = "gh: Branch not protected (HTTP 404)\n"
            elif esp["regex"] is not None:
                saida = "1\n"
            else:
                saida = ""
            comando = [a.replace("{sha_main}", SHA) for a in p["comando"]]
            provas.append({"id": p["id"], "comando": comando,
                           "codigo": 0 if esp["codigo"] == "zero" else 1, "saida": saida})
        return {"versao_esquema": 1, "provas": provas}

    def verificar(self, provas, m=None, sha256=None):
        caminho = self.gravar("m.json", BASE if m is None else m)
        sha = hashlib.sha256(caminho.read_bytes()).hexdigest() if sha256 is None else sha256
        return self.rodar("verificar", "--manifesto", caminho, "--manifesto-sha256", sha,
                          "--provas", self.gravar("p.json", provas))

    def linhas(self, stdout):
        """id -> (texto da última coluna) das linhas de passo da tabela."""
        return {l.split("|")[1].strip(): l.rstrip(" |").rsplit("|", 1)[-1].strip()
                for l in stdout.splitlines() if l.startswith("| P")}


class ValidarTests(Base):
    def test_manifestos_validos(self):
        casos = {
            "base": manifesto(),
            "public_regras": manifesto(visibilidade="public", protecao="regras"),
            "private_regras": manifesto(protecao="regras"),
            "sem_labels": manifesto(labels=[]),
            "descricao_vazia": manifesto(descricao=""),
            "descricao_350": manifesto(descricao="a" * 350),
            "dono_39": manifesto(dono="a" + "b-" * 19),
            "nome_100": manifesto(nome="_" + "a" * 99),
            "nome_com_ponto": manifesto(nome="meu.projeto_x-1"),
            "codeowner_time": manifesto(codeowners=["@exemplo", "@org/time.a_b-c"]),
            "codeowners_10": manifesto(codeowners=[f"@u{i}" for i in range(10)]),
            "labels_30": manifesto(labels=[{"nome": f"l{i}", "cor": "ffffff", "descricao": ""} for i in range(30)]),
            "label_chars": manifesto(labels=[{"nome": "a_b c.d:e/f-g", "cor": "0a0b0c", "descricao": "x" * 100}]),
        }
        for nome, m in casos.items():
            with self.subTest(caso=nome):
                r = self.validar(m)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_manifestos_invalidos_retornam_2(self):
        def sem(chave):
            m = manifesto()
            del m[chave]
            return m

        def label(**mud):
            lab = dict(BASE["labels"][0], **mud)
            return manifesto(labels=[lab])

        casos = {
            "raiz_lista": [BASE],
            "chave_faltando": sem("protecao"),
            "chave_extra": manifesto(extra=1),
            "versao_2": manifesto(versao_esquema=2),
            "versao_bool": manifesto(versao_esquema=True),
            "versao_str": manifesto(versao_esquema="1"),
            "dono_hifen_inicial": manifesto(dono="-exemplo"),
            "dono_40": manifesto(dono="a" * 40),
            "dono_underscore": manifesto(dono="a_b"),
            "dono_nao_ascii": manifesto(dono="exempló"),
            "dono_quebra_final": manifesto(dono="exemplo\n"),
            "dono_nao_str": manifesto(dono=1),
            "nome_git": manifesto(nome="repo.git"),
            "nome_ponto": manifesto(nome="."),
            "nome_ponto_ponto": manifesto(nome=".."),
            "nome_101": manifesto(nome="a" * 101),
            "nome_barra": manifesto(nome="a/b"),
            "nome_hifen_inicial": manifesto(nome="-a"),
            "nome_quebra_final": manifesto(nome="abc\n"),
            "nome_vazio": manifesto(nome=""),
            "visibilidade": manifesto(visibilidade="internal"),
            "descricao_351": manifesto(descricao="a" * 351),
            "descricao_quebra": manifesto(descricao="a\nb"),
            "descricao_del": manifesto(descricao="a\x7fb"),
            "descricao_c1": manifesto(descricao="a\x85b"),
            "descricao_none": manifesto(descricao=None),
            "labels_nao_lista": manifesto(labels={}),
            "labels_31": manifesto(labels=[{"nome": f"l{i}", "cor": "ffffff", "descricao": ""} for i in range(31)]),
            "labels_duplicadas_caixa": manifesto(labels=[{"nome": "Bug", "cor": "ffffff", "descricao": ""},
                                                         {"nome": "bug", "cor": "000000", "descricao": ""}]),
            "label_espaco_inicial": label(nome=" x"),
            "label_espaco_final": label(nome="x "),
            "label_vazia": label(nome=""),
            "label_51": label(nome="a" * 51),
            "label_cerquilha": label(nome="a#b"),
            "label_nao_ascii": label(nome="é"),
            "label_cor_maiuscula": label(cor="D73A4A"),
            "label_cor_curta": label(cor="d73a4"),
            "label_descricao_101": label(descricao="a" * 101),
            "label_descricao_controle": label(descricao="a\tb"),
            "label_chave_extra": manifesto(labels=[dict(BASE["labels"][0], x=1)]),
            "label_chave_faltando": manifesto(labels=[{"nome": "a", "cor": "ffffff"}]),
            "codeowners_vazio": manifesto(codeowners=[]),
            "codeowners_11": manifesto(codeowners=[f"@u{i}" for i in range(11)]),
            "codeowner_sem_arroba": manifesto(codeowners=["exemplo"]),
            "codeowner_duplicado": manifesto(codeowners=["@a", "@a"]),
            "codeowner_espaco": manifesto(codeowners=["@a/b c"]),
            "codeowner_nao_str": manifesto(codeowners=[1]),
            "protecao": manifesto(protecao="nenhuma"),
            # Neo 1/4: metacaracteres de shell e chaves do marcador em texto livre.
            "descricao_subshell": manifesto(descricao="$(touch x)"),
            "descricao_aspas_simples": manifesto(descricao="'; id #"),
            "descricao_aspas_duplas": manifesto(descricao='a"b'),
            "descricao_crase": manifesto(descricao="a`id`b"),
            "descricao_barra_invertida": manifesto(descricao="a\\b"),
            "descricao_marcador": manifesto(descricao="{sha_main}"),
            "label_descricao_subshell": label(descricao="$(touch x)"),
            "label_descricao_marcador": label(descricao="x{y}"),
            # Neo 2 / PJ 4: nome de label não pode virar opção do gh.
            "label_opcao_curta": label(nome="-c"),
            "label_opcao_repo": label(nome="--repo"),
            "label_opcao_help": label(nome="--help"),
            # PJ 6: labels padrão do GitHub em repositório novo.
            "label_padrao_bug": label(nome="bug"),
            "label_padrao_caixa": label(nome="Good First Issue"),
            "label_padrao_wontfix": label(nome="wontfix"),
        }
        for nome, m in casos.items():
            with self.subTest(caso=nome):
                r = self.validar(m)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("ERRO:", r.stderr)

    def test_json_invalido_e_arquivo_ausente_retornam_2(self):
        self.assertEqual(self.validar("{nao json").returncode, 2)
        self.assertEqual(self.rodar("validar", "--manifesto", self.dir / "nao-existe.json").returncode, 2)

    def test_exemplo_da_skill_e_valido(self):
        self.assertTrue(EXEMPLO.is_file(), EXEMPLO)
        dados = json.loads(EXEMPLO.read_text(encoding="utf-8"))
        self.assertEqual(dados["dono"], "exemplo")
        self.assertEqual(self.rodar("validar", "--manifesto", EXEMPLO).returncode, 0)


class PlanoTests(Base):
    def test_plano_base_detectiva_exato(self):
        saida = self.plano()
        self.assertEqual(set(saida), {"manifesto_sha256", "passos", "arquivos"})
        self.assertEqual(saida["manifesto_sha256"], hashlib.sha256((self.dir / "m.json").read_bytes()).hexdigest())
        passos = saida["passos"]
        cmd = [p["comando"] for p in passos]
        self.assertEqual(cmd, [
            ["gh", "repo", "view", R, "--json", "name"],
            ["gh", "repo", "create", R, "--private", "--description", "texto", "--add-readme"],
            ["gh", "repo", "view", R, "--json", "visibility", "--jq", ".visibility"],
            ["gh", "api", f"repos/{R}/git/ref/heads/main", "--jq", ".object.sha"],
            ["gh", "api", "-X", "POST", f"repos/{R}/git/refs", "-f", "ref=refs/heads/dev", "-f", "sha={sha_main}"],
            ["gh", "repo", "edit", R, "--default-branch", "dev"],
            ["gh", "repo", "view", R, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"],
            ["gh", "label", "create", "--repo", R, "--color", "d73a4a", "--description", "Defeito", "--", "tipo:bug"],
            ["gh", "label", "list", "--repo", R, "--limit", "100", "--json", "name", "--jq", ".[].name"],
            ["gh", "api", f"repos/{R}/branches/main/protection"],
        ])
        self.assertEqual([p["id"] for p in passos], [f"P{i}" for i in range(1, 11)])
        self.assertEqual([p["esperado"] for p in passos], [
            esperado("nao_zero", contem="Could not resolve to a Repository"), esperado("zero"),
            esperado("zero", contem="PRIVATE"),
            esperado("zero", regex=r"^[0-9a-f]{40}\s*$"), esperado("zero"), esperado("zero"),
            esperado("zero", regex=r"^dev\s*$"), esperado("zero"), esperado("zero", regex=r"(?m)^tipo:bug$"),
            esperado("nao_zero", regex="Branch not protected|Upgrade to GitHub Pro"),
        ])
        self.assertEqual([p["negativa"] for p in passos], [True] + [False] * 8 + [True])
        self.assertEqual([p["captura"] for p in passos], [None, None, None, "sha_main"] + [None] * 6)
        for p in passos:
            self.assertEqual(set(p), {"id", "afirmacao", "comando", "esperado", "negativa", "captura", "shell"})
            self.assertTrue(isinstance(p["afirmacao"], str) and p["afirmacao"].strip())
            self.assertEqual(p["shell"], shlex.join(p["comando"]))
            self.assertEqual(shlex.split(p["shell"]), p["comando"])
        self.assertIn("'sha={sha_main}'", passos[4]["shell"])

    def test_arquivos_detectiva(self):
        arquivos = self.plano(manifesto(codeowners=["@exemplo", "@org/time"]))["arquivos"]
        self.assertEqual(set(arquivos), {".github/CODEOWNERS", ".github/merges-base.json"})
        self.assertEqual(arquivos[".github/CODEOWNERS"], "* @exemplo @org/time\n")
        self.assertEqual(json.loads(arquivos[".github/merges-base.json"]),
                         {"desde": {"main": "{sha_main}", "dev": "{sha_main}"}})

    def test_regras_public_com_ruleset_exato(self):
        saida = self.plano(manifesto(visibilidade="public", protecao="regras"))
        passos = saida["passos"]
        self.assertIn("--public", passos[1]["comando"])
        self.assertNotIn("--private", passos[1]["comando"])
        self.assertEqual(passos[2]["esperado"]["contem"], "PUBLIC")
        self.assertEqual([p["id"] for p in passos], [f"P{i}" for i in range(1, 12)])
        self.assertEqual(passos[9]["comando"],
                         ["gh", "api", "-X", "POST", f"repos/{R}/rulesets", "--input", ".contexto/meu-projeto-ruleset.json"])
        self.assertEqual(passos[9]["esperado"], esperado("zero"))
        self.assertEqual(passos[10]["comando"], ["gh", "api", f"repos/{R}/rulesets", "--jq", "length"])
        self.assertEqual(passos[10]["esperado"], esperado("zero", regex=r"^[1-9][0-9]*\s*$"))
        self.assertFalse(passos[9]["negativa"] or passos[10]["negativa"])
        arquivos = saida["arquivos"]
        self.assertEqual(set(arquivos), {".github/CODEOWNERS", "ruleset"})
        self.assertEqual(arquivos["ruleset"], RULESET)

    def test_private_regras_aceito(self):
        passos = self.plano(manifesto(protecao="regras"))["passos"]
        self.assertIn("--private", passos[1]["comando"])
        self.assertEqual(passos[-1]["comando"][-2:], ["--jq", "length"])

    def test_labels_ids_sequenciais_e_ordem(self):
        labels = [{"nome": "a b", "cor": "111111", "descricao": "x"}, {"nome": "c", "cor": "222222", "descricao": "y"}]
        passos = self.plano(manifesto(labels=labels))["passos"]
        self.assertEqual([p["id"] for p in passos], [f"P{i}" for i in range(1, 13)])
        self.assertEqual([p["comando"][:3] + p["comando"][-2:] for p in passos[7:9]],
                         [["gh", "label", "create", "--", "a b"], ["gh", "label", "create", "--", "c"]])
        self.assertEqual([p["esperado"]["contem"] for p in passos[9:11]], [None, None])
        self.assertEqual([p["esperado"]["regex"] for p in passos[9:11]], [r"(?m)^a\ b$", r"(?m)^c$"])
        self.assertEqual(passos[11]["comando"], ["gh", "api", f"repos/{R}/branches/main/protection"])

    def test_sem_labels_nao_gera_passos_de_label(self):
        passos = self.plano(manifesto(labels=[]))["passos"]
        self.assertEqual([p["id"] for p in passos], [f"P{i}" for i in range(1, 9)])
        self.assertFalse(any(p["comando"][1] == "label" for p in passos))

    def test_descricao_vazia_omite_description(self):
        passos = self.plano(manifesto(descricao=""))["passos"]
        self.assertEqual(passos[1]["comando"], ["gh", "repo", "create", R, "--private", "--add-readme"])

    def test_argv_sem_shell_e_placeholder_unico(self):
        import re
        hostil = "a; rm -rf / && id > /tmp/y | cat & -x --repo o/r #c (z) *"
        saida = self.plano(manifesto(descricao=hostil, labels=[{"nome": "x", "cor": "ffffff", "descricao": hostil}]))
        for p in saida["passos"]:
            with self.subTest(passo=p["id"]):
                self.assertIsInstance(p["comando"], list)
                self.assertTrue(all(isinstance(a, str) for a in p["comando"]))
                self.assertEqual(p["comando"][0], "gh")
                self.assertEqual(shlex.split(p["shell"]), p["comando"])
        self.assertIn(hostil, saida["passos"][1]["comando"])
        placeholders = {m for p in saida["passos"] for a in p["comando"] if a != hostil
                        for m in re.findall(r"\{[^}]*\}", a)}
        self.assertEqual(placeholders, {"{sha_main}"})
        com_placeholder = [p["id"] for p in saida["passos"] if any("{sha_main}" in a for a in p["comando"])]
        self.assertEqual(com_placeholder, ["P5"])

    def test_manifesto_invalido_retorna_2_sem_plano(self):
        r = self.rodar("plano", "--manifesto", self.gravar("m.json", manifesto(protecao="x")))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout.strip(), "")
        self.assertIn("ERRO:", r.stderr)


class VerificarTests(Base):
    def setUp(self):
        super().setUp()
        self.passos = self.plano()["passos"]

    def provas(self):
        return self.provas_ok(self.passos)

    def prova(self, provas, pid):
        return next(p for p in provas["provas"] if p["id"] == pid)

    def test_tudo_conforme_retorna_0_com_tabela(self):
        r = self.verificar(self.provas())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(CABECALHO, r.stdout)
        self.assertEqual(sum(1 for l in r.stdout.splitlines() if l.startswith("| P")), len(self.passos))

    def test_regras_conforme_retorna_0(self):
        m = manifesto(protecao="regras")
        r = self.verificar(self.provas_ok(self.plano(m)["passos"]), m)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_captura_aceita_espaco_final_e_limite_de_20000(self):
        provas = self.provas()
        self.prova(provas, "P4")["saida"] = SHA + "\n\n"
        self.prova(provas, "P6")["saida"] = "x" * 20000
        self.assertEqual(self.verificar(provas).returncode, 0)

    def test_divergencias_retornam_1_com_linha_e_motivo(self):
        sem_prova, cmd, cod, texto, padrao, cap = ("sem prova", "comando diverge do plano", "código de saída divergente",
                                                   "saída sem o texto esperado", "saída fora do padrão",
                                                   "captura sha_main ausente ou inválida")

        def p5_com(p, sha):
            self.prova(p, "P5")["comando"] = [a.replace(SHA, sha) for a in self.prova(p, "P5")["comando"]]

        casos = {
            "falta": (lambda p: p.update(provas=[x for x in p["provas"] if x["id"] != "P6"]), {"P6": sem_prova}),
            "comando": (lambda p: self.prova(p, "P2")["comando"].__setitem__(4, "--public"), {"P2": cmd}),
            "codigo": (lambda p: self.prova(p, "P1").update(codigo=0), {"P1": cod}),
            # Neo 6: negativa exige o texto da resposta, não só código != 0.
            "negativa_sem_texto": (lambda p: self.prova(p, "P1").update(saida="HTTP 401: Bad credentials"),
                                   {"P1": texto}),
            "codigo_negativa_protecao": (lambda p: self.prova(p, "P10").update(codigo=0), {"P10": cod}),
            "protecao_sem_texto": (lambda p: self.prova(p, "P10").update(saida="HTTP 403: Forbidden"),
                                   {"P10": padrao}),
            "contem": (lambda p: self.prova(p, "P3").update(saida="PUBLIC"), {"P3": texto}),
            "padrao_caixa": (lambda p: self.prova(p, "P7").update(saida="DEV"), {"P7": padrao}),
            # Neo 7 / PJ 3: conferência exata, não substring.
            "padrao_develop": (lambda p: self.prova(p, "P7").update(saida="develop\n"), {"P7": padrao}),
            "label_ausente": (lambda p: self.prova(p, "P9").update(saida="outra\n"), {"P9": padrao}),
            "label_so_prefixada": (lambda p: self.prova(p, "P9").update(saida="bug\nmeu-tipo:bug\ntipo:bugs\n"),
                                   {"P9": padrao}),
            # PJ 2: P5 coerente com a captura inválida reprova pelo motivo de captura.
            "captura_invalida": (lambda p: (self.prova(p, "P4").update(saida="nao-e-sha"), p5_com(p, "nao-e-sha")),
                                 {"P4": padrao, "P5": cap}),
            "captura_maiuscula": (lambda p: (self.prova(p, "P4").update(saida=SHA.upper()), p5_com(p, SHA.upper())),
                                  {"P4": padrao, "P5": cap}),
            "sha_diferente": (lambda p: p5_com(p, "f" * 40), {"P5": cmd}),
            "placeholder_literal": (lambda p: p5_com(p, "{sha_main}"), {"P5": cmd}),
        }
        for nome, (fn, esperados) in casos.items():
            with self.subTest(caso=nome):
                provas = self.provas()
                fn(provas)
                r = self.verificar(provas)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(CABECALHO, r.stdout)
                reprovadas = {pid: ok for pid, ok in self.linhas(r.stdout).items() if ok != "sim"}
                self.assertEqual(reprovadas, {pid: f"NÃO ({m})" for pid, m in esperados.items()})

    def test_label_exata_fix_contra_tipo_fix(self):
        m = manifesto(labels=[{"nome": "fix", "cor": "ffffff", "descricao": ""}])
        provas = self.provas_ok(self.plano(m)["passos"])
        self.prova(provas, "P9")["saida"] = "tipo:fix\nfixes\n"
        r = self.verificar(provas, m)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.linhas(r.stdout)["P9"], "NÃO (saída fora do padrão)")

    def test_regras_p11_sem_ruleset_reprova(self):
        m = manifesto(protecao="regras")
        for saida in ("0", "0\n", ""):
            with self.subTest(saida=saida):
                provas = self.provas_ok(self.plano(m)["passos"])
                self.prova(provas, "P11")["saida"] = saida
                r = self.verificar(provas, m)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                reprovadas = {pid: ok for pid, ok in self.linhas(r.stdout).items() if ok != "sim"}
                self.assertEqual(reprovadas, {"P11": "NÃO (saída fora do padrão)"})

    def test_manifesto_diferente_do_autorizado_retorna_2(self):
        for nome, sha in {"divergente": "0" * 64, "maiusculo": "A" * 64, "curto": "abc"}.items():
            with self.subTest(caso=nome):
                r = self.verificar(self.provas(), sha256=sha)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertNotIn(CABECALHO, r.stdout)
                self.assertIn("ERRO:", r.stderr)

    def test_entrada_invalida_retorna_2_sem_tabela(self):
        def duplicado(p):
            p["provas"].append(dict(p["provas"][0]))

        def desconhecido(p):
            p["provas"].append({"id": "P99", "comando": ["gh"], "codigo": 0, "saida": ""})

        def saida_grande(p):
            self.prova(p, "P6")["saida"] = "x" * 20001

        def versao(p):
            p["versao_esquema"] = 2

        def versao_float(p):
            p["versao_esquema"] = 1.0

        def codigo_bool(p):
            self.prova(p, "P2")["codigo"] = True

        def comando_str(p):
            self.prova(p, "P2")["comando"] = "gh repo create"

        def provas_nao_lista(p):
            p["provas"] = {}

        def prova_chave_extra(p):
            self.prova(p, "P2")["extra"] = 1

        def prova_chave_faltando(p):
            del self.prova(p, "P2")["saida"]

        def raiz_chave_extra(p):
            p["extra"] = 1

        def id_nao_str(p):
            self.prova(p, "P2")["id"] = 2

        for fn in (duplicado, desconhecido, saida_grande, versao, versao_float, codigo_bool, comando_str,
                   provas_nao_lista, prova_chave_extra, prova_chave_faltando, raiz_chave_extra, id_nao_str):
            with self.subTest(caso=fn.__name__):
                provas = self.provas()
                fn(provas)
                r = self.verificar(provas)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertNotIn(CABECALHO, r.stdout)
                self.assertIn("ERRO:", r.stderr)
        caminho = self.gravar("m.json", BASE)
        sha = hashlib.sha256(caminho.read_bytes()).hexdigest()
        for nome, args in {
            "json_invalido": ("--provas", self.gravar("ruim.json", "{x")),
            "provas_ausentes": ("--provas", self.dir / "nao-existe.json"),
        }.items():
            with self.subTest(caso=nome):
                r = self.rodar("verificar", "--manifesto", caminho, "--manifesto-sha256", sha, *args)
                self.assertEqual(r.returncode, 2)
                self.assertNotIn(CABECALHO, r.stdout)
                self.assertIn("ERRO:", r.stderr)
        with self.subTest(caso="manifesto_invalido"):
            r = self.verificar(self.provas(), manifesto(protecao="x"))
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(CABECALHO, r.stdout)

    def test_tabela_escapa_controle_e_barra_e_trunca(self):
        provas = self.provas()
        self.prova(provas, "P3")["saida"] = "PRIVATE\nlinha|x\x1b[31m\x85"
        self.prova(provas, "P6")["saida"] = "y" * 500
        r = self.verificar(provas)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("\x1b", r.stdout)
        self.assertNotIn("\x85", r.stdout)
        linhas = [l for l in r.stdout.splitlines() if l.startswith("| P")]
        self.assertEqual(len(linhas), len(self.passos))
        p3 = next(l for l in linhas if l.startswith("| P3 "))
        self.assertIn("PRIVATE\\nlinha\\|x\\x1b", p3)
        p6 = next(l for l in linhas if l.startswith("| P6 "))
        self.assertIn("y" * 200, p6)
        self.assertNotIn("y" * 201, p6)

    def test_tabela_escapa_barra_invertida_formato_e_crase(self):
        # Neo 5 / PJ 8: `\` antes de `|` não reabre a célula; bidi (Cf) visível; saída entre crases.
        provas = self.provas()
        self.prova(provas, "P6")["saida"] = "a\\|b‮c`d<img>![x](y)"
        r = self.verificar(provas)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("‮", r.stdout)
        p6 = next(l for l in r.stdout.splitlines() if l.startswith("| P6 "))
        self.assertIn("saída `a\\\\\\|b\\u202ec\\x60d<img>![x](y)`", p6)
        # Removidas as barras invertidas escapadas, toda `|` sem `\` antes é separador: 6 células, 7 barras.
        import re
        self.assertEqual(len(re.findall(r"(?<!\\)\|", p6.replace("\\\\", ""))), 7)
        self.assertIn("auto-registradas", r.stdout)


class FontePuraTests(unittest.TestCase):
    def test_sem_rede_nem_processo(self):
        self.assertTrue(SCRIPT.is_file(), SCRIPT)
        fonte = SCRIPT.read_text(encoding="utf-8")
        for proibido in ("subprocess", "socket", "os.system", "os.popen", "urllib", "http.client", "shell=True"):
            self.assertNotIn(proibido, fonte, proibido)
        importados = set()
        for no in ast.walk(ast.parse(fonte)):
            if isinstance(no, ast.Import):
                importados |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                importados.add(no.module.split(".")[0])
        self.assertEqual(importados & {"subprocess", "socket", "urllib", "http", "requests", "pty", "asyncio", "ctypes"}, set())

    def test_regex_com_ascii(self):
        self.assertTrue(SCRIPT.is_file(), SCRIPT)
        fonte = SCRIPT.read_text(encoding="utf-8")
        for no in ast.walk(ast.parse(fonte)):
            if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr == "compile"
                    and isinstance(no.func.value, ast.Name) and no.func.value.id == "re"):
                with self.subTest(linha=no.lineno):
                    self.assertIn("ASCII", ast.unparse(no))


if __name__ == "__main__":
    unittest.main()
