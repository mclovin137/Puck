#!/usr/bin/env python3
"""Valida localmente a consistência de uma operação declarada para o quadro."""

import argparse
import json
import os
import re
import stat
import sys
import uuid


MAX_BYTES = 256 * 1024
MAX_TEXT_BYTES = 64 * 1024
MAX_DEPTH = 12
MAX_ITEMS = 256
ROLES = frozenset({"oraculo", "sherlock", "yoda", "zima-blue", "neo", "patrick-jane",
                   "mcqueen", "severino", "jarvis", "mr-robot", "tyrion", "spock"})
STATES = ("Planejado", "Refinando", "Pronto para iniciar", "Implementado", "Testado",
          "Entregue", "Bloqueado", "Cancelado")
ACTIVE = frozenset(STATES[:5])
EXECUTORS = frozenset({"severino", "jarvis", "mr-robot", "tyrion", "spock"})
REVIEWERS = frozenset({"neo", "patrick-jane", "mcqueen", "yoda", "zima-blue"})
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
REPO_PART_RE = re.compile(r"[A-Za-z0-9_.-]+\Z")
EPIC_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
IDENT_RE = re.compile(r"[A-Z][A-Z0-9]*\Z")
CARD_RE = re.compile(r"T-[0-9]{3}\Z")


class _ProblemaJSON(ValueError):
    pass


def _objeto_sem_duplicatas(pares):
    objeto = {}
    for chave, valor in pares:
        if chave in objeto:
            raise _ProblemaJSON("chave duplicada")
        objeto[chave] = valor
    return objeto


def _constante_invalida(_valor):
    raise _ProblemaJSON("constante JSON inválida")


def _medir_json(valor, profundidade=1):
    if isinstance(valor, (list, dict)) and profundidade > MAX_DEPTH:
        raise _ProblemaJSON("profundidade máxima excedida")
    if isinstance(valor, str):
        if "\x00" in valor or len(valor.encode("utf-8")) > MAX_TEXT_BYTES:
            raise _ProblemaJSON("texto fora dos limites")
    elif isinstance(valor, list):
        if len(valor) > MAX_ITEMS:
            raise _ProblemaJSON("coleção acima do limite")
        for item in valor:
            _medir_json(item, profundidade + 1)
    elif isinstance(valor, dict):
        if len(valor) > MAX_ITEMS:
            raise _ProblemaJSON("objeto acima do limite")
        for chave, item in valor.items():
            _medir_json(chave, 1)
            _medir_json(item, profundidade + 1)


class _Avaliador:
    def __init__(self):
        self.erros = []
        self.negacoes = []
        self.pendencias = []

    def erro(self, motivo="entrada_invalida"):
        self.erros.append(motivo)

    def negar(self, motivo="politica_negada"):
        self.negacoes.append(motivo)

    def pendente(self, motivo="evidencia_pendente"):
        self.pendencias.append(motivo)

    def objeto(self, valor, chaves, nome, probabilistico=False, opcionais=()):
        if valor is None and probabilistico:
            self.pendente()
            return {}
        if not isinstance(valor, dict):
            self.erro()
            return {}
        extras = set(valor) - set(chaves)
        if extras:
            self.erro()
        ausentes = set(chaves) - set(valor) - set(opcionais)
        for _ in ausentes:
            (self.pendente if probabilistico else self.erro)()
        return valor

    def texto(self, valor, ref=False):
        return (isinstance(valor, str) and bool(valor.strip()) and "\x00" not in valor
                and len(valor.encode("utf-8")) <= MAX_TEXT_BYTES)

    def campo_texto(self, obj, chave, *, ref=False, prob=False, nao_vazio=True, anulavel=False):
        if chave not in obj:
            if prob:
                self.pendente()
            else:
                self.erro()
            return None
        valor = obj[chave]
        if valor is None and anulavel:
            return None
        if valor is None and prob:
            self.pendente()
            return None
        if ref and isinstance(valor, str) and not valor.strip():
            self.pendente()
            return None
        valido = isinstance(valor, str) and "\x00" not in valor and len(valor.encode("utf-8")) <= MAX_TEXT_BYTES
        if nao_vazio:
            valido = valido and bool(valor.strip())
        if not valido:
            self.erro()
            return None
        return valor

    def campo_enum(self, obj, chave, valores, *, prob=False):
        valor = self.campo_texto(obj, chave, prob=prob)
        if valor is not None and valor not in valores:
            self.erro()
            return None
        return valor

    def sha(self, valor, prob=False):
        if valor is None and prob:
            self.pendente()
        elif not isinstance(valor, str) or not SHA_RE.fullmatch(valor):
            self.erro()

    def uuid(self, valor):
        try:
            return isinstance(valor, str) and str(uuid.UUID(valor)) == valor
        except (ValueError, AttributeError, TypeError):
            return False

    def repo(self, valor, prob=False):
        if valor is None and prob:
            self.pendente()
            return None
        if not isinstance(valor, str) or valor.count("/") != 1:
            self.erro()
            return None
        partes = valor.split("/")
        if any(not p or p in {".", ".."} or not REPO_PART_RE.fullmatch(p) for p in partes):
            self.erro()
            return None
        return valor

    def external_id(self, valor, tipo):
        texto = self.campo_texto({"x": valor}, "x")
        if texto is None:
            return None
        padrao = (r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+:docs/cards/T-[0-9]{3}\.md\Z"
                  if tipo == "card" else
                  r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+:epico:[A-Za-z0-9][A-Za-z0-9._-]*\Z")
        if not re.fullmatch(padrao, texto):
            self.erro()
            return None
        if any(segmento in {".", ".."} for segmento in texto.split(":", 1)[0].split("/")):
            self.erro()
            return None
        return texto

    def papel(self, valor, *, prob=False):
        texto = self.campo_texto({"x": valor}, "x", prob=prob)
        if texto is not None and texto not in ROLES:
            self.erro()
            return None
        return texto

    def lista(self, valor, tipo, *, prob=False, nao_vazia=False, duplicatas=False):
        if valor is None and prob:
            self.pendente()
            return []
        if not isinstance(valor, list) or len(valor) > MAX_ITEMS:
            self.erro()
            return []
        if nao_vazia and not valor:
            self.pendente()
        validos = []
        for item in valor:
            antes = len(self.erros)
            if tipo == "ref":
                if isinstance(item, str) and not item.strip() and prob:
                    self.pendente()
                elif not self.texto(item):
                    self.erro()
            elif tipo == "texto":
                if not self.texto(item):
                    self.erro()
            elif tipo == "papel":
                self.papel(item)
            elif tipo == "uuid":
                if not self.uuid(item):
                    self.erro()
            if len(self.erros) == antes:
                validos.append(item)
        if duplicatas and len(set(validos)) != len(validos):
            self.erro()
        return validos

    def resultado(self):
        if self.erros:
            return {"versao_esquema": 1, "decisao": "erro", "codigo": "entrada_invalida",
                    "motivos": sorted(set(self.erros))}
        if self.negacoes:
            return {"versao_esquema": 1, "decisao": "negar", "codigo": "politica_negada",
                    "motivos": sorted(set(self.negacoes))}
        if self.pendencias:
            return {"versao_esquema": 1, "decisao": "pendente", "codigo": "evidencia_pendente",
                    "motivos": sorted(set(self.pendencias))}
        codigo = "sem_alteracao" if getattr(self, "sem_alteracao", False) else "autorizado"
        return {"versao_esquema": 1, "decisao": "permitir", "codigo": codigo,
                "motivos": []}

    def _alvo(self, pacote, acao, dados):
        alvo = pacote.get("alvo")
        if acao == "configurar_projeto":
            a = self.objeto(alvo, {"workspace_id", "projeto_id", "repositorio"}, "alvo")
            if not self.uuid(a.get("workspace_id")):
                self.erro()
            pid, repo = a.get("projeto_id"), a.get("repositorio")
            if pid is not None and not self.uuid(pid):
                self.erro()
            if repo is not None:
                self.repo(repo)
            return a

        if acao == "sincronizar_epico":
            a = self.objeto(alvo, {"workspace_id", "projeto_id", "repositorio", "epico_plane_id", "external_id"}, "alvo")
            if not self.uuid(a.get("workspace_id")) or not self.uuid(a.get("projeto_id")):
                self.erro()
            repo = self.repo(a.get("repositorio"))
            plane_id = a.get("epico_plane_id")
            if plane_id is not None and not self.uuid(plane_id):
                self.erro()
            external = self.external_id(a.get("external_id"), "epic")
            epic_id = dados.get("id_epico") if isinstance(dados, dict) else None
            if external and repo and isinstance(epic_id, str) and external != f"{repo}:epico:{epic_id}":
                self.negar("alvo_inconsistente")
            return a

        card_keys = {"workspace_id", "projeto_id", "repositorio", "card_id", "external_id",
                     "plane_id", "estado_atual"}
        destino = dados.get("destino") if isinstance(dados, dict) else None
        exige_git = acao == "registrar_evidencia" or (
            acao == "transicionar" and isinstance(dados, dict)
            and isinstance(destino, str) and destino in {"Implementado", "Testado", "Entregue"})
        a = self.objeto(alvo, card_keys | ({"git"} if exige_git else set()), "alvo",
                        probabilistico=False, opcionais={"git"} if exige_git else ())
        if not self.uuid(a.get("workspace_id")) or not self.uuid(a.get("projeto_id")):
            self.erro()
        repo = self.repo(a.get("repositorio"))
        card_id = self.campo_texto(a, "card_id")
        if card_id and not CARD_RE.fullmatch(card_id):
            self.erro()
        external = self.external_id(a.get("external_id"), "card")
        if card_id and repo and external and external != f"{repo}:docs/cards/{card_id}.md":
            self.negar("alvo_inconsistente")
        plane_id, state = a.get("plane_id"), a.get("estado_atual")
        if acao == "sincronizar_card" and plane_id is None and state is None:
            pass
        else:
            if not self.uuid(plane_id) or state not in STATES:
                self.erro()
        if acao in {"registrar_evidencia", "transicionar"} and (plane_id is None or state is None):
            self.erro()
        if "git" in a:
            self._git(a, repo)
        elif exige_git:
            self.pendente("vinculo_git_ausente")
        return a

    def _git(self, alvo, repo):
        git = alvo.get("git")
        g = self.objeto(git, {"repositorio", "pr_numero", "sha", "referencia"}, "git", probabilistico=True)
        grepo = self.repo(g.get("repositorio"), prob=True) if "repositorio" in g else None
        pr = g.get("pr_numero")
        if "pr_numero" in g and (not isinstance(pr, int) or isinstance(pr, bool) or pr <= 0):
            self.pendente() if pr is None else self.erro()
        if "sha" in g:
            self.sha(g.get("sha"), prob=True)
        self.campo_texto(g, "referencia", prob=True, ref=True)
        if grepo and repo and grepo != repo:
            self.negar("vinculo_git_inconsistente")

    def avaliar(self, pacote):
        if not isinstance(pacote, dict):
            self.erro()
            return self.resultado()
        envelope = self.objeto(pacote, {"versao_esquema", "acao", "executor", "ator", "alvo", "dados"}, "envelope")
        version = envelope.get("versao_esquema")
        if not isinstance(version, int) or isinstance(version, bool) or version != 1:
            self.erro()
        action = self.campo_enum(envelope, "acao", {"configurar_projeto", "sincronizar_epico",
                                                      "sincronizar_card", "registrar_evidencia", "transicionar"})
        executor = self.papel(envelope.get("executor"))
        actor = self.papel(envelope.get("ator"))
        if executor is not None and executor != "oraculo":
            self.negar("executor_operacional_deve_ser_oraculo")
        data = envelope.get("dados")
        if not isinstance(data, dict):
            self.erro()
            data = {}
        if action:
            alvo = self._alvo(envelope, action, data)
            if self.erros:
                return self.resultado()
            if action == "configurar_projeto":
                self._configurar(data, actor)
            elif action == "sincronizar_epico":
                self._epico(data, actor)
            elif action == "sincronizar_card":
                self._card(data, actor, alvo)
            elif action == "registrar_evidencia":
                self._evidencia(data, actor, alvo)
            elif action == "transicionar":
                self._transicao(data, actor, alvo)
        return self.resultado()

    def _configurar(self, data, actor):
        keys = {"nome", "identificador", "estados", "decisao_ref"}
        d = self.objeto(data, keys, "dados", opcionais={"decisao_ref"})
        self.campo_texto(d, "nome")
        ident = self.campo_texto(d, "identificador")
        if ident and not IDENT_RE.fullmatch(ident):
            self.erro()
        states = d.get("estados")
        if not isinstance(states, list) or states != list(STATES):
            self.erro()
        self.campo_texto(d, "decisao_ref", prob=True, ref=True)
        if actor != "oraculo":
            self.negar("ator_nao_autorizado")

    def _epico(self, data, actor):
        d = self.objeto(data, {"id_epico", "titulo", "fonte_ref", "decisao_ref"}, "dados",
                        opcionais={"fonte_ref", "decisao_ref"})
        epic = self.campo_texto(d, "id_epico")
        if epic and not EPIC_RE.fullmatch(epic):
            self.erro()
        self.campo_texto(d, "titulo")
        self.campo_texto(d, "fonte_ref", prob=True, ref=True)
        self.campo_texto(d, "decisao_ref", prob=True, ref=True)
        if actor not in {"sherlock", "oraculo"}:
            self.negar("ator_nao_autorizado")

    def _card(self, data, actor, alvo):
        d = self.objeto(data, {"caminho", "blob_sha", "validacao_ref", "prd_ref", "decisao_ref", "titulo", "epico_id"}, "dados",
                        opcionais={"blob_sha", "validacao_ref", "prd_ref", "decisao_ref"})
        path = self.campo_texto(d, "caminho")
        card_id = alvo.get("card_id") if isinstance(alvo, dict) else None
        if path:
            if not re.fullmatch(r"docs/cards/T-[0-9]{3}\.md", path) or "\\" in path or "?" in path or "#" in path:
                self.erro()
            elif card_id and path != f"docs/cards/{card_id}.md":
                self.negar("alvo_inconsistente")
        for key in ("blob_sha",):
            if key in d:
                self.sha(d[key], prob=True)
            else:
                self.pendente()
        for key in ("validacao_ref", "prd_ref", "decisao_ref"):
            self.campo_texto(d, key, prob=True, ref=True)
        self.campo_texto(d, "titulo")
        if "epico_id" not in d:
            self.erro()
        elif d["epico_id"] is not None and not self.uuid(d["epico_id"]):
            self.erro()
        if actor not in {"sherlock", "oraculo"}:
            self.negar("ator_nao_autorizado")

    def _evidencia(self, data, actor, alvo):
        d = self.objeto(data, {"tipo", "autor", "sha", "referencia"}, "dados",
                        opcionais={"sha", "referencia"})
        kind = self.campo_enum(d, "tipo", {"implementacao", "qa", "revisao", "ci", "git"})
        author = self.papel(d.get("autor"))
        self.sha(d.get("sha"), prob=True) if "sha" in d else self.pendente()
        self.campo_texto(d, "referencia", prob=True, ref=True)
        if author and author != actor:
            self.negar("autor_diferente_do_ator")
        # Anexar um relato não é aprová-lo; a transição verifica independência.
        git = alvo.get("git", {}) if isinstance(alvo, dict) else {}
        if isinstance(git, dict) and "sha" in git and "sha" in d and d["sha"] != git["sha"]:
            self.pendente("sha_historico_diferente")
        if actor not in ROLES:
            self.negar("ator_nao_autorizado")

    TRANSITIONS = {
        ("Planejado", "Refinando", "refino_iniciado"): {"sherlock", "oraculo"},
        ("Refinando", "Pronto para iniciar", "plano_aceito"): {"sherlock", "oraculo"},
        ("Pronto para iniciar", "Implementado", "implementacao_registrada"): EXECUTORS | {"oraculo"},
        ("Pronto para iniciar", "Implementado", "merge_dev"): EXECUTORS | {"oraculo"},
        ("Implementado", "Testado", "qa_aprovado"): {"patrick-jane", "oraculo"},
        ("Testado", "Entregue", "aceite_registrado"): {"sherlock", "oraculo"},
        **{(s, "Bloqueado", "bloqueio"): EXECUTORS | REVIEWERS | {"sherlock", "oraculo"} for s in ACTIVE},
        **{(s, "Cancelado", "cancelamento"): {"sherlock", "oraculo"} for s in (*ACTIVE, "Bloqueado")},
        ("Bloqueado", "Planejado", "desbloqueio"): {"sherlock", "oraculo"},
        ("Bloqueado", "Refinando", "desbloqueio"): {"sherlock", "oraculo"},
        ("Bloqueado", "Pronto para iniciar", "desbloqueio"): {"sherlock", "oraculo"},
        ("Entregue", "Refinando", "reabertura"): {"sherlock", "oraculo"},
        ("Cancelado", "Planejado", "reabertura"): {"sherlock", "oraculo"},
    }

    def _transicao(self, data, actor, alvo):
        d = self.objeto(data, {"destino", "evento", "motivo", "evento_ref", "executores", "provas"}, "dados",
                        opcionais={"evento_ref", "provas"})
        dest = self.campo_enum(d, "destino", set(STATES))
        event = self.campo_enum(d, "evento", {key[2] for key in self.TRANSITIONS})
        motivo = self.campo_texto(d, "motivo", nao_vazio=False, anulavel=True)
        self.campo_texto(d, "evento_ref", prob=True, ref=True)
        executors = self.lista(d.get("executores"), "papel") if "executores" in d else []
        if "executores" not in d:
            self.erro()
        proof = d.get("provas")
        source = alvo.get("estado_atual") if isinstance(alvo, dict) else None
        pair = (source, dest, event)
        allowed_actors = self.TRANSITIONS.get(pair)
        replay_actors = None
        if source == dest and event:
            replay_actors = set().union(*(actors for (_source, target, ev), actors in self.TRANSITIONS.items()
                                          if target == dest and ev == event)) if any(
                                              target == dest and ev == event
                                              for (_source, target, ev) in self.TRANSITIONS) else set()
        if source == dest and event:
            if not replay_actors:
                self.negar("transicao_repetida_nao_permitida")
            elif actor not in replay_actors:
                self.negar("ator_nao_autorizado")
            else:
                self.sem_alteracao = True
        elif allowed_actors is None:
            self.negar("transicao_nao_permitida")
        elif actor not in allowed_actors:
            self.negar("ator_nao_autorizado")
        if dest in {"Implementado", "Testado", "Entregue"} and not executors:
            self.pendente("executores_ausentes")
        if len(executors) != len(set(executors)):
            self.erro()
        if "provas" not in d or proof is None:
            self.pendente("provas_ausentes")
            proof = {}
        elif not isinstance(proof, dict):
            self.erro()
            proof = {}
        if event == "refino_iniciado":
            self._refs_provas(proof, {"refino_ref"})
        elif event == "plano_aceito":
            self._refs_provas(proof, {"plano_ref", "prontidao_ref", "responsavel"}, role_fields={"responsavel"})
        elif event == "implementacao_registrada":
            self._implementacao(proof, alvo)
        elif event == "merge_dev":
            self._merge(proof, alvo)
        elif event == "qa_aprovado":
            p = self.objeto(proof, {"qa"}, "provas", probabilistico=True)
            qa = self._qa(p.get("qa")) if "qa" in p else {}
            if qa.get("autor") is not None and qa.get("autor") not in {"patrick-jane", "oraculo"}:
                self.negar("autor_qa_nao_autorizado")
            if qa.get("autor") in executors:
                self.negar("executor_nao_aprova_propria_contribuicao")
            self._sha_alvo(qa.get("sha"), alvo)
        elif event == "aceite_registrado":
            self._conclusao(proof, alvo, executors)
            if actor in executors:
                self.negar("executor_nao_solicita_proprio_aceite")
        elif event == "bloqueio":
            self._refs_provas(proof, {"impedimento_ref"})
        elif event == "cancelamento":
            self._refs_provas(proof, {"decisao_ref"})
        elif event == "desbloqueio":
            fields = {"resolucao_ref"}
            if dest == "Refinando":
                fields.add("retomada_ref")
            elif dest == "Pronto para iniciar":
                fields.update({"plano_ref", "prontidao_ref", "responsavel"})
            self._refs_provas(proof, fields, role_fields={"responsavel"})
        elif event == "reabertura":
            fields = {"decisao_ref", "defeito_ref"} if dest == "Refinando" else {"decisao_ref", "mudanca_ref"}
            self._refs_provas(proof, fields)
        if motivo is not None and not motivo.strip() and event in {"bloqueio", "cancelamento", "desbloqueio", "reabertura"}:
            self.pendente("motivo_ausente")
        if event not in {"bloqueio", "cancelamento", "desbloqueio", "reabertura"} and motivo is not None:
            self.erro()
        if event in {"bloqueio", "cancelamento", "desbloqueio", "reabertura"} and not motivo:
            self.pendente("motivo_ausente")

    def _refs_provas(self, proof, fields, role_fields=frozenset()):
        p = self.objeto(proof, fields, "provas", probabilistico=True)
        for key in fields:
            if key in role_fields:
                if key in p:
                    self.papel(p[key], prob=True)
            else:
                self.campo_texto(p, key, prob=True, ref=True)

    def _sha_alvo(self, sha, alvo):
        if sha is None:
            return
        git = alvo.get("git", {}) if isinstance(alvo, dict) else {}
        target_sha = git.get("sha") if isinstance(git, dict) else None
        if target_sha and sha != target_sha:
            self.pendente("sha_historico_diferente")

    def _implementacao(self, proof, alvo):
        p = self.objeto(proof, {"sha", "evidencias"}, "provas", probabilistico=True)
        if "sha" in p:
            self.sha(p["sha"], prob=True)
            self._sha_alvo(p["sha"], alvo)
        refs = self.lista(p.get("evidencias"), "ref", prob=True, nao_vazia=True) if "evidencias" in p else []
        if refs and any(not r.strip() for r in refs):
            self.pendente()

    def _merge(self, proof, alvo):
        p = self.objeto(proof, {"sha", "evidencias", "merge"}, "provas", probabilistico=True)
        if "sha" in p:
            self.sha(p["sha"], prob=True)
            self._sha_alvo(p["sha"], alvo)
        if "evidencias" in p:
            self.lista(p["evidencias"], "ref", prob=True, nao_vazia=True)
        if "merge" not in p:
            self.pendente()
            return
        m = self.objeto(p["merge"], {"repositorio", "pr_numero", "base", "sha_merge", "referencia", "mesclado"}, "merge", probabilistico=True)
        repo = self.repo(m.get("repositorio"), prob=True) if "repositorio" in m else None
        pr = m.get("pr_numero")
        if "pr_numero" in m:
            if pr is None:
                self.pendente()
            elif not isinstance(pr, int) or isinstance(pr, bool) or pr <= 0:
                self.erro()
        base = self.campo_texto(m, "base", prob=True)
        sha_merge = m.get("sha_merge")
        if "sha_merge" in m:
            self.sha(sha_merge, prob=True)
        self.campo_texto(m, "referencia", prob=True, ref=True)
        merged = m.get("mesclado")
        if "mesclado" in m:
            if merged is None:
                self.pendente()
            elif not isinstance(merged, bool):
                self.erro()
        git = alvo.get("git", {}) if isinstance(alvo, dict) else {}
        if base and base != "dev" or merged is False:
            self.negar("merge_nao_aprovado")
        if repo and repo != alvo.get("repositorio"):
            self.negar("repositorio_merge_inconsistente")
        if isinstance(sha_merge, str) and p.get("sha") is not None and sha_merge != p["sha"]:
            self.negar("sha_merge_inconsistente")
        if isinstance(git, dict):
            if repo and git.get("repositorio") is not None and repo != git["repositorio"]:
                self.negar("repositorio_merge_inconsistente")
            if (isinstance(pr, int) and not isinstance(pr, bool)
                    and git.get("pr_numero") is not None and pr != git["pr_numero"]):
                self.negar("pr_merge_inconsistente")
            if isinstance(sha_merge, str) and git.get("sha") is not None and sha_merge != git["sha"]:
                self.negar("sha_merge_inconsistente")

    def _qa(self, value):
        qa = self.objeto(value, {"autor", "sha", "resultado", "escopo", "execucao_ref", "referencia"}, "qa", probabilistico=True)
        author = self.papel(qa.get("autor"), prob=True) if "autor" in qa else None
        sha = qa.get("sha")
        if "sha" in qa:
            self.sha(sha, prob=True)
        result = self.campo_enum(qa, "resultado", {"aprovado", "reprovado", "pendente", "nao_executado"}, prob=True)
        self.campo_texto(qa, "escopo", prob=True)
        self.campo_texto(qa, "execucao_ref", prob=True, ref=True)
        self.campo_texto(qa, "referencia", prob=True, ref=True)
        self._parecer_resultado(result)
        return {"autor": author, "sha": sha, "resultado": result}

    def _revisao(self, value):
        review = self.objeto(value, {"autor", "sha", "resultado", "referencia"}, "revisao", probabilistico=True)
        author = self.papel(review.get("autor"), prob=True) if "autor" in review else None
        sha = review.get("sha")
        if "sha" in review:
            self.sha(sha, prob=True)
        result = self.campo_enum(review, "resultado", {"aprovado", "reprovado", "pendente", "nao_executado"}, prob=True)
        self.campo_texto(review, "referencia", prob=True, ref=True)
        self._parecer_resultado(result)
        return {"autor": author, "sha": sha, "resultado": result}

    def _conclusao(self, proof, alvo, executors):
        keys = {"sha", "criterios", "evidencias", "ci", "qa", "revisoes_exigidas", "revisoes", "aceite", "politica_ref"}
        p = self.objeto(proof, keys, "provas", probabilistico=True)
        target_sha = alvo.get("git", {}).get("sha") if isinstance(alvo, dict) and isinstance(alvo.get("git"), dict) else None
        if "sha" in p:
            self.sha(p["sha"], prob=True)
            self._sha_alvo(p["sha"], alvo)
        if "criterios" in p:
            self._criterios(p["criterios"])
        if "evidencias" in p:
            self.lista(p["evidencias"], "ref", prob=True, nao_vazia=True)
        ci = self._ci(p["ci"], alvo) if "ci" in p else None
        qa = self._qa(p["qa"]) if "qa" in p else None
        required = self.lista(p["revisoes_exigidas"], "papel", prob=True, duplicatas=True) if "revisoes_exigidas" in p else []
        reviews = []
        if "revisoes" in p:
            raw_reviews = p["revisoes"]
            if raw_reviews is None:
                self.pendente("revisoes_ausentes")
                raw_reviews = []
            elif not isinstance(raw_reviews, list) or len(raw_reviews) > MAX_ITEMS:
                self.erro()
                raw_reviews = []
            elif not raw_reviews and required:
                self.pendente("revisoes_ausentes")
            for item in raw_reviews:
                reviews.append(self._revisao(item))
            authors = [r.get("autor") for r in reviews if r.get("autor")]
            if len(set(authors)) != len(authors):
                self.erro()
            for r in reviews:
                if r.get("autor") in executors:
                    self.negar("executor_nao_aprova_propria_contribuicao")
                self._sha_alvo(r.get("sha"), alvo)
            if any(role not in authors for role in required):
                self.pendente("revisao_exigida_ausente")
        acceptance = self._aceite(p["aceite"], executors) if "aceite" in p else None
        for item in (qa, acceptance):
            if item:
                self._sha_alvo(item.get("sha"), alvo)
        if qa:
            if qa.get("autor") is not None and qa["autor"] not in {"patrick-jane", "oraculo"}:
                self.negar("autor_qa_nao_autorizado")
            if qa.get("autor") in executors:
                self.negar("executor_nao_aprova_propria_contribuicao")
        self.campo_texto(p, "politica_ref", prob=True, ref=True)

    def _criterios(self, value):
        if value is None:
            self.pendente("criterios_ausentes")
            return
        if not isinstance(value, list) or len(value) > MAX_ITEMS:
            self.erro()
            return
        if not value:
            self.pendente("criterios_ausentes")
        ids = []
        for item in value:
            c = self.objeto(item, {"id", "resultado", "referencia"}, "criterio", probabilistico=True)
            ident = self.campo_texto(c, "id", prob=True)
            if ident:
                ids.append(ident)
            result = self.campo_enum(c, "resultado", {"atendido", "pendente", "nao_atendido"}, prob=True)
            self.campo_texto(c, "referencia", prob=True, ref=True)
            if result == "nao_atendido":
                self.negar("criterio_nao_atendido")
            elif result == "pendente":
                self.pendente("criterio_pendente")
        if len(ids) != len(set(ids)):
            self.erro()

    def _ci(self, value, alvo):
        ci = self.objeto(value, {"repositorio", "sha", "referencia", "checks_exigidos", "checks"}, "ci", probabilistico=True)
        repo = self.repo(ci.get("repositorio"), prob=True) if "repositorio" in ci else None
        sha = ci.get("sha")
        if "sha" in ci:
            self.sha(sha, prob=True)
        self.campo_texto(ci, "referencia", prob=True, ref=True)
        required = self.lista(ci.get("checks_exigidos"), "texto", prob=True, nao_vazia=True, duplicatas=True) if "checks_exigidos" in ci else []
        checks = []
        raw_checks = ci.get("checks")
        if raw_checks is None:
            self.pendente()
        elif not isinstance(raw_checks, list) or len(raw_checks) > MAX_ITEMS:
            self.erro()
        else:
            if not raw_checks:
                self.pendente("checks_ausentes")
            names = []
            for item in raw_checks:
                c = self.objeto(item, {"nome", "estado", "referencia"}, "check", probabilistico=True)
                name = self.campo_texto(c, "nome", prob=True)
                state = self.campo_enum(c, "estado", {"success", "pending", "failure", "skipped", "cancelled"}, prob=True)
                self.campo_texto(c, "referencia", prob=True, ref=True)
                if name:
                    names.append(name)
                checks.append((name, state))
                if state in {"failure", "skipped", "cancelled"}:
                    self.negar("check_reprovado")
                elif state == "pending":
                    self.pendente("check_pendente")
            if len(set(names)) != len(names):
                self.erro()
            if any(name not in names for name in required):
                self.pendente("check_exigido_ausente")
        target_repo = alvo.get("repositorio") if isinstance(alvo, dict) else None
        if repo and target_repo and repo != target_repo:
            self.negar("repositorio_ci_inconsistente")
        target_sha = alvo.get("git", {}).get("sha") if isinstance(alvo, dict) and isinstance(alvo.get("git"), dict) else None
        if sha and target_sha and sha != target_sha:
            self.pendente("sha_ci_historico")
        return {"repositorio": repo, "sha": sha}

    def _aceite(self, value, executors):
        acceptance = self.objeto(value, {"autor", "sha", "resultado", "referencia"}, "aceite", probabilistico=True)
        author = self.papel(acceptance.get("autor"), prob=True) if "autor" in acceptance else None
        sha = acceptance.get("sha")
        if "sha" in acceptance:
            self.sha(sha, prob=True)
        result = self.campo_enum(acceptance, "resultado", {"aprovado", "reprovado", "pendente", "nao_executado"}, prob=True)
        self.campo_texto(acceptance, "referencia", prob=True, ref=True)
        if author is not None and author not in {"sherlock", "oraculo"}:
            self.negar("autor_aceite_nao_autorizado")
        if author in executors:
            self.negar("executor_nao_aprova_propria_contribuicao")
        self._parecer_resultado(result)
        return {"autor": author, "sha": sha, "resultado": result}

    def _parecer_resultado(self, result):
        if result == "reprovado":
            self.negar("parecer_reprovado")
        elif result in {"pendente", "nao_executado"}:
            self.pendente("parecer_pendente")


def avaliar(pacote):
    """Retorna decisão sem acessar filesystem, subprocessos, ambiente ou rede."""
    try:
        _medir_json(pacote)
    except (UnicodeError, _ProblemaJSON, TypeError, ValueError, RecursionError):
        avaliador = _Avaliador()
        avaliador.erro()
        return avaliador.resultado()
    try:
        return _Avaliador().avaliar(pacote)
    except Exception:
        return {"versao_esquema": 1, "decisao": "erro", "codigo": "erro_interno",
                "motivos": ["erro_interno"]}


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        raise ValueError("argumentos inválidos")


def _abrir_regular_sem_symlink(caminho):
    if (not all(hasattr(os, atributo) for atributo in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK"))
            or os.open not in getattr(os, "supports_dir_fd", set())):
        raise OSError("plataforma sem abertura segura de caminhos")
    # Não normalizar '..' antes de abrir: isso ocultaria componentes symlink.
    inicio = os.sep if os.path.isabs(caminho) else "."
    partes = [parte for parte in caminho.split(os.sep) if parte]
    flags_dir = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags_file = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd_dir = os.open(inicio, flags_dir)
    try:
        if not partes:
            raise OSError("entrada não é arquivo regular")
        for parte in partes[:-1]:
            novo = os.open(parte, flags_dir, dir_fd=fd_dir)
            os.close(fd_dir)
            fd_dir = novo
        fd = os.open(partes[-1], flags_file, dir_fd=fd_dir)
    finally:
        os.close(fd_dir)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("entrada não é arquivo regular")
        return fd
    except Exception:
        os.close(fd)
        raise


def _ler_entrada(caminho):
    if caminho == "-":
        dados = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        fd = _abrir_regular_sem_symlink(caminho)
        try:
            blocos = []
            total = 0
            while total <= MAX_BYTES:
                bloco = os.read(fd, min(65536, MAX_BYTES + 1 - total))
                if not bloco:
                    break
                blocos.append(bloco)
                total += len(bloco)
            dados = b"".join(blocos)
        finally:
            os.close(fd)
    if len(dados) > MAX_BYTES:
        raise _ProblemaJSON("entrada excede o limite")
    texto = dados.decode("utf-8", errors="strict")
    pacote = json.loads(texto, object_pairs_hook=_objeto_sem_duplicatas, parse_constant=_constante_invalida)
    _medir_json(pacote)
    return pacote


def main(argv=None):
    parser = _Parser(description="Valida consistência de pacote para o quadro (sem acesso à rede).")
    parser.add_argument("--entrada", required=True, help="caminho do pacote JSON, ou - para stdin")
    try:
        args = parser.parse_args(argv)
        pacote = _ler_entrada(args.entrada)
        resultado = avaliar(pacote)
    except SystemExit as erro:
        if erro.code == 0:
            return 0
        resultado = {"versao_esquema": 1, "decisao": "erro", "codigo": "entrada_invalida",
                     "motivos": ["argumentos_invalidos"]}
    except (OSError, UnicodeError, ValueError, _ProblemaJSON, json.JSONDecodeError, RecursionError):
        resultado = {"versao_esquema": 1, "decisao": "erro", "codigo": "entrada_invalida",
                     "motivos": ["entrada_invalida"]}
    sys.stdout.write(json.dumps(resultado, ensure_ascii=False, separators=(",", ":")) + "\n")
    return {"permitir": 0, "negar": 1, "erro": 2, "pendente": 3}[resultado["decisao"]]


if __name__ == "__main__":
    raise SystemExit(main())
