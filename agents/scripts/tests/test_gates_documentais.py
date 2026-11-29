"""Fluxos `descoberta` e `planejamento` e os gates prd-valido, cards-validos e rastreabilidade."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fluxo as base  # noqa: E402  (o módulo, para não repetir os testes da base)
import test_verificar_rastreabilidade as rastro  # noqa: E402

PRD_A = "docs/prd/cadastro.md"
PRD_B = "docs/prd/outro.md"
T1, T2, T3 = ("docs/cards/T-001.md", "docs/cards/T-002.md", "docs/cards/T-003.md")
PRD = rastro.PRD
PRD_RUIM = PRD.replace("Prioridade: alta", "Prioridade: urgente")
PRD_GRANDE = PRD + "x" * (256 * 1024)  # o validador sai com 2
PRD_TRES = PRD.replace("## Requisitos não funcionais",
                       "### RF-003 Exportar\nPrioridade: baixa\n\n## Requisitos não funcionais")
CARD1 = rastro.CARD1
CARD2 = rastro.CARD2
CARD_RUIM = CARD1.replace("Implementa: Severino", "Implementa: Neo")


class Documental(base.Repo):
    def na_base(self, arquivos):
        """Põe arquivos na base congelada; chamar antes de iniciar."""
        self.git("switch", "-q", "dev")
        for caminho, conteudo in arquivos.items():
            if isinstance(conteudo, bytes):
                (self.repo / caminho).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / caminho).write_bytes(conteudo)
            elif isinstance(conteudo, Path):  # symlink para o alvo
                (self.repo / caminho).symlink_to(conteudo)
            else:
                self.escrever(caminho, conteudo)
        self.base = self.commit("Base com documentos")
        self.git("update-ref", "refs/remotes/origin/dev", self.base)
        self.git("switch", "-qC", "feat/x")

    def mudar(self, arquivos=None, remover=()):
        for caminho, conteudo in (arquivos or {}).items():
            self.escrever(caminho, conteudo)
        for caminho in remover:
            (self.repo / caminho).unlink()
        return self.commit()

    def ate_etapa(self, fluxo):
        self.iniciar(fluxo)
        if fluxo == "descoberta":
            self.fluxo("avancar", "--decisao", "segue", "--papel", "sherlock")

    def limpar(self):
        """Volta à base e zera as tentativas, para o próximo subteste."""
        self.git("reset", "-q", "--hard", self.base)
        self.git("clean", "-qfd")
        estado = self.estado()
        estado.update(tentativas={}, status="em_andamento")
        self.arquivo_estado().write_text(json.dumps(estado))

    def logs(self, gate):
        return sorted((self.repo / ".puck/estado/logs").glob(f"T-1-{gate}-*.log"))

    def aprova(self, gate):
        saida = self.gate(gate)
        registro = self.estado()["gates"][-1]
        self.assertEqual((registro["gate"], registro["ok"], registro["pendente"], registro["espera"],
                          registro["codigo_saida"]), (gate, True, False, "interno", 0), saida.stdout)
        self.assertEqual(self.estado()["tentativas"], {})
        return registro

    def reprova(self, gate, etapa, *trechos):
        antes = self.estado()["tentativas"].get(etapa, 0)
        saida = self.gate(gate, codigo=1)
        registro = self.estado()["gates"][-1]
        self.assertEqual((registro["gate"], registro["ok"], registro["espera"]), (gate, False, "interno"))
        self.assertEqual(self.estado()["tentativas"], {etapa: antes + 1})
        for texto in trechos:
            self.assertIn(texto, saida.stdout)
        return registro, saida

    def sem_registro(self, gate):
        antes = self.estado()
        self.gate(gate, codigo=2)
        self.assertEqual(self.estado(), antes)


class Comum:
    """Provas que valem para os três gates. Mixin: não roda sozinha."""

    nome_fluxo = gate_nome = etapa = script = None

    def validos(self):
        raise NotImplementedError

    def grande(self):
        raise NotImplementedError

    def invalidos(self):
        raise NotImplementedError

    def preparar(self):
        self.ate_etapa(self.nome_fluxo)

    def test_positivo_roda_o_validador_instalado(self):
        self.preparar()
        self.mudar(self.validos())
        registro = self.aprova(self.gate_nome)
        argv = registro["argv"]
        self.assertEqual(argv[:4], [sys.executable, "-I", "-B", str(base.SCRIPTS / self.script)])
        self.assertEqual(argv[argv.index("--raiz") + 1], str(self.repo))
        self.assertEqual((registro["etapa"], registro["head"]), (self.etapa, self.git("rev-parse", "HEAD")))
        self.assertEqual(registro["arvore"], self.git("rev-parse", "HEAD^{tree}"))

    def test_hash_cobre_todas_as_execucoes(self):
        self.preparar()
        self.mudar(self.validos())
        registro = self.aprova(self.gate_nome)
        logs = self.logs(self.gate_nome)
        hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in logs]
        self.assertEqual(registro["saida_sha256"], hashlib.sha256("\n".join(hashes).encode()).hexdigest())
        self.assertEqual(registro["log"], str(logs[-1]))

    def test_diff_vazio_reprova_sem_executar(self):
        self.preparar()
        registro, _ = self.reprova(self.gate_nome, self.etapa)
        self.assertEqual((registro["argv"], registro["codigo_saida"]), (None, None))

    def test_fora_do_escopo_reprova_e_lista(self):
        self.preparar()
        for caminho in ("src/a.py", "docs/rules.md", "docs/prd/CLAUDE.md", "docs/prd/sub/Agents.MD",
                        "docs/prd/notas.txt", "docs/prd/.claude/x.md", "docs/cards/sub/T-003.md",
                        "docs/cards/T-003.txt", ".github/workflows/x.yml", ".puck/gates.json",
                        "roadmap.md", *self.proibidos):
            with self.subTest(caminho=caminho):
                self.limpar()
                conteudo = json.dumps(self.gates, indent=1) if caminho == ".puck/gates.json" else PRD
                self.mudar({**self.validos(), caminho: conteudo})
                registro, _ = self.reprova(self.gate_nome, self.etapa, caminho)
                self.assertEqual((registro["argv"], registro["codigo_saida"]), (None, None))

    proibidos = ()

    def test_instrucao_de_agente_e_caminho_oculto_reprovam(self):
        self.preparar()
        for caminho in ("docs/prd/GEMINI.md", "docs/prd/Gemini.md", "docs/prd/AGENTS.override.md",
                        "docs/prd/x.Override.md", "docs/prd/CLAUDE.local.md", "docs/prd/x.Local.md",
                        "docs/prd/.agents/skills/x/SKILL.md", "docs/prd/sub/Skill.md",
                        "docs/prd/.cursor/rules/x.md", "docs/prd/.github/copilot-instructions.md",
                        "docs/prd/.oculto.md", "docs/cards/.T-003.md", "docs/cards/GEMINI.md"):
            with self.subTest(caminho=caminho):
                self.limpar()
                self.mudar({**self.validos(), caminho: PRD})
                registro, _ = self.reprova(self.gate_nome, self.etapa, "fora do escopo", caminho)
                self.assertEqual((registro["argv"], registro["codigo_saida"]), (None, None))

    def test_remocao_fora_do_escopo_reprova(self):
        self.na_base({"src/velho.py": "x\n"})
        self.preparar()
        self.mudar(self.validos(), remover=("src/velho.py",))
        self.reprova(self.gate_nome, self.etapa, "src/velho.py")

    def test_caminho_com_controle_sai_limpo(self):
        self.preparar()
        self.mudar({**self.validos(), "src/a\x1b[2J.py": "x\n"})
        _, saida = self.reprova(self.gate_nome, self.etapa, "src/a")
        self.assertNotIn("\x1b", saida.stdout)

    def test_symlink_reprova(self):
        self.preparar()
        self.mudar(self.validos())
        (self.repo / "docs/prd/atalho.md").symlink_to("../../politica.json")
        self.commit()
        self.reprova(self.gate_nome, self.etapa, "docs/prd/atalho.md")

    def test_submodulo_reprova(self):
        self.preparar()
        self.mudar(self.validos())
        caminho = "docs/prd/modulo.md"
        (self.repo / caminho).mkdir()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},{caminho}")
        self.git("commit", "-qm", "gitlink")
        self.reprova(self.gate_nome, self.etapa, caminho)

    def test_limite_de_50_arquivos(self):
        # Cards sem linha PRD removidos: contam no diff e não são alvo de nenhum gate de planejamento.
        quantos = 50 - len(self.validos())
        velhos = [f"docs/cards/velho-{n:02}.md" for n in range(quantos)]
        self.na_base({c: "x\n" for c in velhos})
        self.preparar()
        self.mudar(self.validos(), remover=velhos)
        self.aprova(self.gate_nome)
        self.mudar({"docs/roadmap.md": "# r\n"})
        self.reprova(self.gate_nome, self.etapa, "51 arquivos")

    def test_modo_executavel_e_aceito(self):
        self.preparar()
        validos = self.validos()
        self.mudar(validos)
        (self.repo / next(iter(validos))).chmod(0o755)
        self.commit()
        self.aprova(self.gate_nome)

    def test_reprovacao_do_validador_soma_tentativa(self):
        self.preparar()
        self.mudar(self.invalidos())
        for _ in range(3):
            registro, _saida = self.reprova(self.gate_nome, self.etapa)
            self.assertEqual(registro["codigo_saida"], 1)
            self.assertIn(str(base.SCRIPTS / self.script), registro["argv"])
        self.assertEqual(self.estado()["status"], "needs_decision")

    def test_validador_com_erro_nao_registra(self):
        self.preparar()
        self.mudar(self.grande())
        self.sem_registro(self.gate_nome)

    def test_arvore_suja_nao_registra(self):
        self.preparar()
        self.mudar(self.validos())
        self.escrever("docs/prd/solto.md", PRD)
        self.sem_registro(self.gate_nome)

    def test_commit_novo_exige_refazer_o_gate(self):
        self.preparar()
        self.mudar(self.validos())
        self.gates_do_resto()
        self.aprova(self.gate_nome)
        self.mudar({"docs/prd/README.md": "índice\n"})
        r = self.avancar(codigo=1)
        self.assertIn(f"{self.gate_nome}: registrado em outra árvore", r.stderr)
        self.gates_do_resto()
        self.aprova(self.gate_nome)
        self.avancar()

    def gates_do_resto(self):
        """Os outros gates da mesma etapa, para o avanço depender só do gate em prova."""


class PrdValidoTest(Comum, Documental):
    nome_fluxo, gate_nome, etapa, script = "descoberta", "prd-valido", "redigir", "validar-prd.py"
    proibidos = (T1, "docs/cards/README.md", "docs/roadmap.md")

    def validos(self):
        return {PRD_A: PRD}

    def invalidos(self):
        return {PRD_A: PRD_RUIM}

    def grande(self):
        return {PRD_A: PRD_GRANDE}

    def test_limite_de_50_arquivos(self):
        self.preparar()
        self.mudar({f"docs/prd/r{n:02}.md": PRD for n in range(50)})
        self.aprova(self.gate_nome)
        self.mudar({"docs/prd/mais.md": PRD})
        self.reprova(self.gate_nome, self.etapa, "51 arquivos")

    def test_readme_em_subpasta_e_validado(self):
        self.preparar()
        for caminho in ("docs/prd/sub/README.md", "docs/prd/readme.md"):
            with self.subTest(caminho=caminho):
                self.limpar()
                self.mudar({PRD_A: PRD, caminho: "índice\n"})
                registro, _ = self.reprova(self.gate_nome, self.etapa, caminho)
                self.assertEqual(registro["codigo_saida"], 1)

    def test_sem_alvo_reprova(self):
        self.preparar()
        self.mudar({"docs/prd/README.md": "índice\n"})
        registro, _ = self.reprova(self.gate_nome, self.etapa)
        self.assertIsNone(registro["argv"])

    def test_readme_nao_e_alvo(self):
        self.preparar()
        self.mudar({PRD_A: PRD, "docs/prd/README.md": "índice\n"})
        self.aprova(self.gate_nome)
        self.assertEqual(len(self.logs(self.gate_nome)), 1)

    def test_prd_removido_reprova(self):
        self.na_base({PRD_B: PRD})
        self.preparar()
        self.mudar({PRD_A: PRD}, remover=(PRD_B,))
        self.reprova(self.gate_nome, self.etapa, PRD_B)

    def test_roda_todos_os_alvos_e_registra_o_reprovado(self):
        self.preparar()
        self.mudar({PRD_A: PRD_RUIM, PRD_B: PRD})
        registro, _ = self.reprova(self.gate_nome, self.etapa, PRD_A)
        logs = self.logs(self.gate_nome)
        self.assertEqual(len(logs), 2)
        self.assertEqual((registro["codigo_saida"], registro["log"]), (1, str(logs[0])))
        self.assertTrue(any(PRD_A in a for a in registro["argv"]))
        hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in logs]
        self.assertEqual(registro["saida_sha256"], hashlib.sha256("\n".join(hashes).encode()).hexdigest())

    def test_nome_com_hifen_nao_vira_opcao(self):
        self.preparar()
        self.mudar({"docs/prd/--help.md": PRD_RUIM})
        registro, _ = self.reprova(self.gate_nome, self.etapa)
        self.assertEqual(registro["codigo_saida"], 1)


class CardsValidosTest(Comum, Documental):
    nome_fluxo, gate_nome, etapa, script = "planejamento", "cards-validos", "planejar", "validar-card.py"

    def validos(self):
        return {T1: CARD1, PRD_A: PRD, T2: CARD2}

    def invalidos(self):
        return {PRD_A: PRD, T1: CARD_RUIM}

    def grande(self):
        return {PRD_A: PRD, T1: CARD1 + "x" * (256 * 1024)}

    def gates_do_resto(self):
        self.aprova("rastreabilidade")

    def test_sem_card_reprova(self):
        self.preparar()
        self.mudar({PRD_A: PRD, "docs/roadmap.md": "# r\n", "docs/cards/README.md": "índice\n"})
        registro, _ = self.reprova(self.gate_nome, self.etapa)
        self.assertIsNone(registro["argv"])

    def test_roadmap_e_readme_aceitos(self):
        self.preparar()
        self.mudar({**self.validos(), "docs/roadmap.md": "# r\n", "docs/cards/README.md": "índice\n"})
        self.aprova(self.gate_nome)
        self.assertEqual(len(self.logs(self.gate_nome)), 2)

    def test_remocao_de_card_com_outro_valido(self):
        self.na_base({PRD_A: PRD, T2: CARD2})
        self.preparar()
        self.mudar({T1: CARD1}, remover=(T2,))
        self.aprova(self.gate_nome)

    def test_so_remocao_nao_tem_alvo(self):
        self.na_base({PRD_A: PRD, T1: CARD1})
        self.preparar()
        self.mudar(remover=(T1,))
        self.reprova(self.gate_nome, self.etapa)

    def test_nome_de_card_fora_do_padrao(self):
        self.preparar()
        self.mudar({**self.validos(), "docs/cards/T-1.md": CARD1})
        self.reprova(self.gate_nome, self.etapa, "docs/cards/T-1.md")

    def test_um_card_invalido_entre_validos(self):
        self.preparar()
        self.mudar({PRD_A: PRD, T1: CARD_RUIM, T2: CARD2})
        registro, _ = self.reprova(self.gate_nome, self.etapa, T1)
        self.assertEqual(len(self.logs(self.gate_nome)), 2)
        self.assertTrue(any(T1 in a for a in registro["argv"]))


class RastreabilidadeTest(Comum, Documental):
    nome_fluxo, gate_nome, etapa = "planejamento", "rastreabilidade", "planejar"
    script = "verificar-rastreabilidade.py"

    def validos(self):
        return {PRD_A: PRD, T1: CARD1, T2: CARD2}

    def invalidos(self):
        return {PRD_A: PRD, T1: CARD1}

    def grande(self):
        return {PRD_A: PRD_GRANDE, T1: CARD1, T2: CARD2}

    def gates_do_resto(self):
        self.aprova("cards-validos")

    def dois_prds(self):
        """A coberto por T-001 e T-002; B coberto por T-003."""
        card_b = rastro.card(3, [(10, "RF-001"), (11, "RF-002"), (12, "RNF-001")], prd=PRD_B)
        self.na_base({**self.validos(), PRD_B: PRD, T3: card_b})

    def recusa_antes_de_executar(self, *trechos):
        registro, saida = self.reprova(self.gate_nome, self.etapa, *trechos)
        self.assertEqual((registro["argv"], registro["codigo_saida"]), (None, None), saida.stdout)

    def test_confere_o_prd_apontado_por_card_alterado(self):
        self.na_base(self.validos())
        self.preparar()
        self.mudar({T2: CARD2.replace("| RNF-001 |", "| RF-001 |").replace("- RNF-001", "- RF-001")})
        registro, _ = self.reprova(self.gate_nome, self.etapa, "RNF-001")
        self.assertEqual(registro["argv"][registro["argv"].index("--prd") + 1], PRD_A)
        self.assertEqual(registro["argv"][registro["argv"].index("--cards") + 1], "docs/cards")

    def test_card_ignorado_nao_cobre_requisito(self):
        self.preparar()
        with open(self.repo / ".git/info/exclude", "a", encoding="utf-8") as exclude:
            exclude.write(f"{T3}\n")
        self.mudar({PRD_A: PRD_TRES, T1: CARD1, T2: CARD2})
        self.escrever(T3, rastro.card(3, [(10, "RF-003")]))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.recusa_antes_de_executar("T-003.md")

    def test_card_removido_deixa_requisito_sem_cobertura(self):
        self.na_base(self.validos())
        self.preparar()
        self.mudar(remover=(T2,))
        self.reprova(self.gate_nome, self.etapa, "RNF-001")

    def test_prd_trocado_no_card_confere_o_anterior(self):
        self.dois_prds()
        self.preparar()
        self.mudar({T2: CARD2.replace(f"PRD: {PRD_A}", f"PRD: {PRD_B}")})
        self.reprova(self.gate_nome, self.etapa, PRD_A, "RNF-001")
        self.assertEqual(len(self.logs(self.gate_nome)), 2)

    def test_prd_removido_com_card_apontando(self):
        self.dois_prds()
        self.preparar()
        self.mudar({PRD_B: PRD + "\n"}, remover=(PRD_A,))
        self.recusa_antes_de_executar(PRD_A)

    def test_prd_removido_com_os_cards_e_ignorado(self):
        self.dois_prds()
        self.preparar()
        self.mudar({PRD_B: PRD + "\n"}, remover=(PRD_A, T1, T2))
        self.aprova(self.gate_nome)
        self.assertEqual(len(self.logs(self.gate_nome)), 1)

    def test_so_remocao_total_nao_tem_o_que_conferir(self):
        self.na_base(self.validos())
        self.preparar()
        self.mudar(remover=(PRD_A, T1, T2))
        self.recusa_antes_de_executar()

    def test_so_roadmap_nao_tem_o_que_conferir(self):
        self.na_base(self.validos())
        self.preparar()
        self.mudar({"docs/roadmap.md": "# r\n"})
        self.recusa_antes_de_executar()

    def test_sem_pasta_de_cards_reprova_sem_erro(self):
        self.preparar()
        self.mudar({PRD_A: PRD})
        self.reprova(self.gate_nome, self.etapa)

    def test_linha_prd_recusada_em_card_alterado(self):
        self.na_base({**self.validos(), "docs/outro/prd.md": PRD, "docs/prd/dados.txt": PRD})
        self.preparar()
        linha = f"PRD: {PRD_A}"
        for nova in ("PRD: docs/outro/prd.md", "PRD: docs/prd/dados.txt", "PRD: docs/prd/../outro/prd.md",
                     f"PRD: /{PRD_A}", "PRD: docs\\prd\\cadastro.md", f"{linha}\n{linha}", "sem a linha",
                     f"PRD: {T1}"):
            with self.subTest(linha=nova):
                self.limpar()
                self.mudar({T2: CARD2.replace(linha, nova)})
                self.recusa_antes_de_executar("T-002.md")

    def test_prd_fora_do_git_reprova(self):
        self.preparar()
        fantasma = "docs/prd/fantasma.md"
        with open(self.repo / ".git/info/exclude", "a", encoding="utf-8") as exclude:
            exclude.write(f"{fantasma}\n")
        self.mudar({**self.validos(), T3: rastro.card(3, [(10, "RF-001")], prd=fantasma)})
        self.escrever(fantasma, PRD)
        self.recusa_antes_de_executar(fantasma)

    def test_versao_antiga_fora_de_docs_prd_e_ignorada(self):
        antigo = CARD2.replace(f"PRD: {PRD_A}", "PRD: docs/outro.md")
        self.na_base({PRD_A: PRD, T1: CARD1, T2: antigo, "docs/outro.md": PRD})
        self.preparar()
        self.mudar({T2: CARD2})
        self.aprova(self.gate_nome)
        self.assertEqual(len(self.logs(self.gate_nome)), 1)

    def test_readme_em_subpasta_de_prd_e_conferido(self):
        self.preparar()
        self.mudar({**self.validos(), "docs/prd/sub/README.md": "índice\n"})
        self.reprova(self.gate_nome, self.etapa, "docs/prd/sub/README.md")

    def test_versao_antiga_nao_utf8_e_ignorada(self):
        self.na_base({**self.validos(), T2: CARD2.encode() + b"\xff\n"})
        self.preparar()
        self.mudar({T2: CARD2})
        self.aprova(self.gate_nome)

    def test_prd_symlink_ja_na_base_reprova(self):
        atalho = "docs/prd/atalho.md"
        self.na_base({**self.validos(), atalho: Path("cadastro.md")})
        self.preparar()
        self.mudar({T3: rastro.card(3, [(10, "RF-001")], prd=atalho)})
        self.recusa_antes_de_executar(atalho, "não é arquivo regular")

    def test_bom_na_versao_antiga_nao_esconde_o_prd(self):
        self.dois_prds()
        self.na_base({T3: f"\ufeffPRD: {PRD_B}\n"})
        self.preparar()
        self.mudar(remover=(T3,))
        registro, _ = self.reprova(self.gate_nome, self.etapa, PRD_B)
        self.assertEqual(registro["argv"][registro["argv"].index("--prd") + 1], PRD_B)

    def test_readme_de_cards_e_ignorado(self):
        self.preparar()
        self.mudar({**self.validos(), "docs/cards/README.md": "sem linha PRD\n",
                    "docs/prd/README.md": "índice\n"})
        self.aprova(self.gate_nome)
        self.assertEqual(len(self.logs(self.gate_nome)), 1)


class FluxosDocumentaisTest(Documental):
    def definicao(self, nome):
        return json.loads((base.SCRIPTS.parent / "fluxos" / f"{nome}.json").read_text(encoding="utf-8"))

    def test_catalogo_vincula_a_arvore(self):
        modulo = base.carregar("fluxo_docs", base.FLUXO)
        for gate in ("prd-valido", "cards-validos", "rastreabilidade"):
            with self.subTest(gate):
                self.assertEqual(modulo.CATALOGO.get(gate), "arvore")

    def test_etapas_definidas(self):
        desenvolvimento = self.definicao("desenvolvimento")["etapas"]
        comuns = {e["id"]: e for e in desenvolvimento if e["id"] in ("entregar", "revisar", "integrar")}
        revisar = {**comuns["revisar"], "papeis": ["neo", "patrick-jane", "yoda"]}
        final = [comuns["entregar"], revisar, comuns["integrar"]]
        self.assertEqual(self.definicao("descoberta")["etapas"], [
            {"id": "perguntar", "papel": "sherlock", "skill": "gerar-prd", "gates": []},
            {"id": "redigir", "papel": "sherlock", "skill": "gerar-prd", "gates": ["prd-valido"],
             "tentativas": 3, "autor": True},
            *final])
        self.assertEqual(self.definicao("planejamento")["etapas"], [
            {"id": "planejar", "papel": "sherlock", "skill": "escrever-card",
             "gates": ["cards-validos", "rastreabilidade"], "autor": True},
            *final])

    def entregar_revisar_integrar(self):
        self.gh()
        self.gate("ci-rapida")
        self.avancar()
        for agente in ("sherlock", "mcqueen"):  # autor e papel fora da revisão
            self.parecer(agente)
            self.gate("parecer-sem-bloqueante", "--relatorio", f".contexto/relatorios/{agente}.md", codigo=2)
        self.parecer()
        self.gate("parecer-sem-bloqueante", "--relatorio", ".contexto/relatorios/neo.md")
        self.avancar()
        self.assertEqual(self.estado()["etapa_atual"], "integrar")
        self.gh(state="MERGED")
        self.fluxo("concluir")
        self.assertEqual(self.estado()["status"], "concluida")

    def test_percurso_da_descoberta(self):
        self.iniciar("descoberta")
        self.assertEqual(self.estado()["etapa_atual"], "perguntar")
        self.gate("prd-valido", codigo=2)  # gate de etapa futura
        self.fluxo("avancar", "--decisao", "respondido", "--papel", "dono")
        self.avancar(codigo=1)  # sem prd-valido
        self.mudar({PRD_A: PRD})
        self.gate("cards-validos", codigo=2)  # fora deste fluxo
        self.aprova("prd-valido")
        self.avancar()
        self.entregar_revisar_integrar()

    def test_percurso_do_planejamento(self):
        self.iniciar("planejamento")
        self.assertEqual(self.estado()["etapa_atual"], "planejar")
        self.mudar({PRD_A: PRD, T1: CARD1, T2: CARD2, "docs/roadmap.md": "# r\n"})
        self.gate("prd-valido", codigo=2)  # fora deste fluxo
        self.avancar(codigo=1)
        self.aprova("cards-validos")
        self.avancar(codigo=1)  # falta rastreabilidade
        self.aprova("rastreabilidade")
        self.avancar()
        self.entregar_revisar_integrar()


if __name__ == "__main__":
    unittest.main()
