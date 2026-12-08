#!/usr/bin/env python3
"""Calcular pisos de risco por caminhos, sem executar nem aprovar verificações."""

import argparse
import fnmatch
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


NIVEIS = {"leve": 0, "normal": 1, "critica": 2}
# INC-03: revisores mínimos (piso, nunca teto) calculados por matriz. Paridade com a tabela de
# agents/rules.md coberta por teste. Informativo: nenhum gate aplica a lista ainda (só revisores_criticos
# em crítica). Reduzir revisores exige baseline de custo e regressão, fora deste script.
REVISORES_POR_AREA = {"autorizacao": "neo", "controles": "neo", "dados": "neo", "dependencias": "neo",
                      "infraestrutura": "neo", "segredos": "neo", "contratos": "yoda"}
REVISORES_POR_CHECK = {"seguranca": "neo"}
REVISOR_CRITICA = "patrick-jane"
NOMES_SEGREDO = {".npmrc", ".pypirc", ".netrc", ".git-credentials", ".pgpass", "kubeconfig", "id_rsa", "id_dsa",
                 "id_ecdsa", "id_ed25519", "credentials", "credentials.json", ".htpasswd"}
SUFIXOS_SEGREDO = (".pem", ".key", ".p12", ".p8", ".pfx", ".jks", ".keystore", ".kdbx", ".enc", ".env", ".tfstate",
                   ".tfstate.backup")
PASTAS_SEGREDO = {"secrets", "segredos", ".secrets", ".kube", ".ssh", ".docker"}
# Arquivo de dados cujo nome tem o token secret(s)/segredo(s)/credential(s): secrets.yaml, client-secret.json.
NOME_SEGREDO = re.compile(r"(?:^|[._-])(?:secrets?|segredos?|credentials?|service-account)(?:[._-][^/]*)?"
                          r"\.(?:ya?ml|json|toml|ini|cfg|conf|properties|txt|env)\Z")
NOMES_INFRA = {"vagrantfile", "kustomization.yaml", "kustomization.yml", "chart.yaml", "helmfile.yaml"}
SUFIXOS_INFRA = (".tf", ".tf.json", ".tfvars", ".tfvars.json", ".hcl", ".tfstate", ".tfstate.backup")
COMPOSE = re.compile(r"(?:docker-)?compose(?:[._-][^/]*)?\.ya?ml(?:\.[a-z]+)?\Z")
PASTAS_INFRA = {"infra", "infraestrutura", "terraform", "k8s", "kubernetes", "helm", "charts", ".devcontainer",
                "ansible"}
DOCUMENTOS = (".md", ".rst", ".txt")
NOMES_CI = {".gitlab-ci.yml", ".gitlab-ci.yaml", "jenkinsfile", "azure-pipelines.yml", "bitbucket-pipelines.yml", ".travis.yml",
            ".drone.yml", "cloudbuild.yaml"}
ENV = re.compile(r"\.env(?!iron)")  # .env, .envrc, .env.local, .env-local, .envprod; não .environment.ts
HOOK = re.compile(r"(?:^|[._-])hooks?[._-]")  # hooks.json, mesclar-hooks.py; não webhook_handler.py
NOMES_GUARDA = {"gitleaks.toml", ".gitleaks.toml", ".gitleaksignore", ".pre-commit-config.yaml", "lefthook.yml",
                "lefthook.yaml", ".lefthook.yml"}


class ErroClassificacao(ValueError):
    pass


class ParserJSON(argparse.ArgumentParser):
    def error(self, mensagem):
        raise ErroClassificacao(mensagem)


def ler_politica(caminho):
    if caminho is None:
        return []
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as erro:
        raise ErroClassificacao("Não foi possível ler a política JSON.") from erro
    if not isinstance(dados, dict) or set(dados) != {"regras"}:
        raise ErroClassificacao("A política deve conter somente a lista regras.")
    if not isinstance(dados["regras"], list):
        raise ErroClassificacao("regras deve ser uma lista.")
    for regra in dados["regras"]:
        campos = {"padrao", "nivel", "area", "checks"}
        if not isinstance(regra, dict) or set(regra) != campos:
            raise ErroClassificacao("Cada regra exige padrao, nivel, area e checks.")
        if not isinstance(regra["nivel"], str) or regra["nivel"] not in NIVEIS:
            raise ErroClassificacao("Nível inválido na política.")
        for campo in ("padrao", "area"):
            if not isinstance(regra[campo], str) or not regra[campo].strip():
                raise ErroClassificacao(f"{campo} deve ser texto não vazio.")
        if not isinstance(regra["checks"], list) or any(
            not isinstance(check, str) or not check.strip() for check in regra["checks"]
        ):
            raise ErroClassificacao("checks deve ser lista de textos não vazios.")
    return dados["regras"]


def caminhos_diff(repo, base, head):
    # Rev-parse antes do diff impede tratar uma ref arbitrária como opção/caminho.
    shas = []
    for ref in (base, head):
        resultado = subprocess.run(
            ["git", "-C", repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
            capture_output=True,
        )
        if resultado.returncode:
            raise ErroClassificacao("Referência Git inválida ou indisponível.")
        shas.append(resultado.stdout.decode("ascii").strip())
    resultado = subprocess.run(
        ["git", "-C", repo, "diff", "--no-ext-diff", "--no-textconv", "--name-status", "-z",
         "--find-renames", "--find-copies", "--find-copies-harder", *shas, "--"],
        capture_output=True,
    )
    if resultado.returncode:
        raise ErroClassificacao("Não foi possível obter o diff Git.")
    partes = resultado.stdout.split(b"\0")
    if partes[-1] != b"":
        raise ErroClassificacao("Diff Git sem delimitador final.")
    partes.pop()
    caminhos = set()
    indice = 0
    while indice < len(partes):
        status = partes[indice].decode("ascii", errors="strict")
        indice += 1
        if not status or status[0] not in "AMDTCR":
            raise ErroClassificacao("Status Git não reconhecido.")
        quantidade = 2 if status[0] in "RC" else 1
        if indice + quantidade > len(partes):
            raise ErroClassificacao("Diff Git incompleto.")
        for caminho in partes[indice:indice + quantidade]:
            nome = caminho.decode("utf-8", errors="strict")
            if not nome or nome.startswith("/") or ".." in PurePosixPath(nome).parts:
                raise ErroClassificacao("Caminho Git inválido.")
            caminhos.add(nome)
        indice += quantidade
    if not caminhos:
        raise ErroClassificacao("Diff vazio; não há mudança para classificar.")
    return sorted(caminhos)


def regras_padrao(caminho):
    nome = PurePosixPath(caminho).name.lower()
    partes = set(PurePosixPath(caminho.lower()).parts)
    baixo = caminho.lower()
    regras = []
    config_agente = (nome == ".mcp.json"
                     or (partes & {".claude", "claude", ".codex", "codex"} and nome.endswith((".json", ".toml"))))
    guarda = (nome in NOMES_GUARDA or partes & {".husky", ".githooks", "git-hooks", "githooks"}
              or (HOOK.search(nome) and nome.endswith((".py", ".sh", ".json", ".toml", ".yml", ".yaml"))))
    if (nome in {"rules.md", "classificar-mudanca.py"} or nome in NOMES_CI
            or baixo.startswith(".github/") or ".circleci" in partes
            or config_agente or guarda
            or "hooks" in partes
            or PurePosixPath(baixo).parts[-2:] == (".puck", "gates.json")
            or ("classifica" in nome and nome.endswith(".json"))):
        regras.append(("critica", "controles", {"revisao-politica", "seguranca"}))
    if partes & {"auth", "authentication", "authorization", "autenticacao", "autorizacao"}:
        regras.append(("critica", "autorizacao", {"seguranca", "integracao-afetada"}))
    if (ENV.match(nome) or nome in NOMES_SEGREDO or nome.endswith(SUFIXOS_SEGREDO)
            or NOME_SEGREDO.search(nome) or partes & PASTAS_SEGREDO):
        regras.append(("critica", "segredos", {"seguranca", "segredos"}))
    # Documentação dentro de pasta de infraestrutura não muda a infraestrutura; nome de arquivo sim.
    if not nome.endswith(DOCUMENTOS) and (
            "dockerfile" in nome or "containerfile" in nome or nome in NOMES_INFRA or COMPOSE.match(nome)
            or nome.endswith(SUFIXOS_INFRA) or partes & PASTAS_INFRA):
        regras.append(("critica", "infraestrutura", {"seguranca", "infraestrutura"}))
    if partes & {"migration", "migrations", "migracoes"}:
        regras.append(("critica", "dados", {"migracao-recuperacao", "integracao-afetada"}))
    if partes & {"contratos", "contracts"}:
        regras.append(("critica", "contratos", {"produtores-consumidores", "integracao-afetada"}))
    if nome in {"agents.md", "claude.md"} or partes & {
        "agentes", "agents", "roles", "skills", ".agents", ".claude", ".codex", "codex", "claude"
    }:
        regras.append(("normal", "governanca", {"revisao-politica"}))
    if nome in {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock",
                "cargo.lock", "go.sum", "gemfile.lock", "composer.lock", "packages.lock.json"}:
        regras.append(("normal", "dependencias", {"dependencias", "seguranca"}))
    if nome in {"package.json", "pom.xml", "pyproject.toml", "requirements.txt", "go.mod",
                "cargo.toml", "gemfile", "composer.json"}:
        regras.append(("normal", "dependencias", {"dependencias", "seguranca"}))
    if partes & {"frontend", "front-end", "ui", "web"}:
        nivel = "leve" if nome.endswith((".css", ".scss")) else "normal"
        regras.append((nivel, "frontend", {"frontend", "visual"}))
    if not regras and (nome.endswith((".md", ".rst", ".txt")) or (
        "docs" in partes and nome.endswith((".png", ".jpg", ".jpeg", ".mp4", ".pdf"))
    )):
        regras.append(("leve", "documentacao", {"documentacao"}))
    if not regras:
        regras.append(("normal", "desconhecida", {"analise-impacto", "testes-afetados"}))
    return regras


def classificar(caminhos, nivel_agente, politica):
    if not caminhos or nivel_agente not in NIVEIS:
        raise ErroClassificacao("Caminhos e nível válido são obrigatórios.")
    piso = "leve"
    checks = {"diff", "segredos"}
    areas = set()
    motivos = []
    for caminho in caminhos:
        regras = regras_padrao(caminho)
        regras.extend(
            (regra["nivel"], regra["area"], set(regra["checks"]))
            for regra in politica if fnmatch.fnmatchcase(caminho, regra["padrao"])
        )
        for nivel, area, exigencias in regras:
            piso = max((piso, nivel), key=NIVEIS.__getitem__)
            areas.add(area)
            checks.update(exigencias)
            motivos.append({"caminho": caminho, "piso": nivel, "area": area})
    efetivo = max((piso, nivel_agente), key=NIVEIS.__getitem__)
    if NIVEIS[efetivo] >= NIVEIS["normal"]:
        checks.update({"testes-afetados", "revisao-independente"})
    if efetivo == "critica":
        checks.add("qa-independente")
    return {
        "nivel_agente": nivel_agente, "piso": piso, "nivel_efetivo": efetivo,
        "areas": sorted(areas), "checks_minimos": sorted(checks),
        "revisores_minimos": revisores_minimos(areas, checks, efetivo), "motivos": motivos,
        "caminhos": caminhos,
    }


def revisores_minimos(areas, checks, nivel):
    """Conjunto mínimo de revisores nomeados (INC-03); a matriz só acrescenta, nunca remove."""
    revisores = {REVISORES_POR_AREA[a] for a in areas if a in REVISORES_POR_AREA}
    revisores |= {REVISORES_POR_CHECK[c] for c in checks if c in REVISORES_POR_CHECK}
    if nivel == "critica":
        revisores.add(REVISOR_CRITICA)
    return sorted(revisores)


def main(argv=None):
    parser = ParserJSON(description=(
        "Combina risco proposto pelo agente com pisos por caminhos. Não executa checks nem aprova. "
        "Compara --base e --head diretamente: em PR, fornecer o merge-base como --base. "
        "Caminhos não revelam semântica: o agente deve elevar riscos ocultos em UI/docs. "
        "Política opcional só adiciona regras; não reduz defaults."
    ))
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--nivel", required=True, choices=NIVEIS)
    parser.add_argument("--repo", default=".", help="Checkout Git (padrão: diretório atual).")
    parser.add_argument("--politica", help="JSON {regras:[{padrao,nivel,area,checks}]} com globs aditivos.")
    try:
        args = parser.parse_args(argv)
        politica = ler_politica(args.politica)
        resultado = classificar(caminhos_diff(args.repo, args.base, args.head), args.nivel, politica)
    except (ErroClassificacao, OSError, UnicodeError) as erro:
        print(json.dumps({"erro": str(erro)}, ensure_ascii=False))
        return 2
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
