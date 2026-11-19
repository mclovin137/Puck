#!/usr/bin/env python3
"""Mescla o template de hooks do Puck em settings.json (Claude) ou hooks.json (Codex) sem perder hooks de terceiros.

Uso: mesclar-hooks.py <arquivo-local> <template> <HOME> [<dir-backup>]

Regras:
- `__HOME__` do template vira HOME.
- Hook do Puck = comando que aponta para ~/.agents/hooks|scripts ou chamada do ai-memory com o mesmo
  (--event, --agent) de um hook do template. Esses são removidos do local e substituídos pelos do
  template (sem duplicar). Qualquer outro hook (roadmap, acervo, ai-memory de outro agente...) é mantido.
- Chaves de topo: as do template valem; chaves só locais são mantidas e listadas no stdout para revisão
  humana, junto com os hooks de terceiros mantidos. `disableAllHooks` e `allowManagedHooksOnly` são sempre
  removidas; `permissions.defaultMode == "bypassPermissions"` aborta sem gravar. `permissions.deny/ask`
  são a união de local e template.
- Se o arquivo local for symlink, grava no alvo resolvido e mantém o link.
- Arquivo local ausente: grava o template. JSON inválido ou formato inesperado: sai com 1 sem gravar.
- Backup do arquivo local em <dir-backup> e escrita atômica (temporário + os.replace).
"""
import json
import os
import re
import shutil
import sys
import tempfile

CHAVES_PROIBIDAS = ("disableAllHooks", "allowManagedHooksOnly")
AI_MEMORY = re.compile(r"ai-memory\b.*--event\s+(\S+).*--agent\s+(\S+)|ai-memory\b.*--agent\s+(\S+).*--event\s+(\S+)")


def falhar(msg):
    print(f"mesclar-hooks: {msg}", file=sys.stderr)
    sys.exit(1)


def carregar(caminho, rotulo):
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError) as erro:
        falhar(f"{rotulo} inválido ({caminho}): {erro}")
    if not isinstance(dados, dict):
        falhar(f"{rotulo} não é objeto JSON ({caminho})")
    return dados


def chave_ai_memory(comando):
    m = AI_MEMORY.search(comando)
    if not m:
        return None
    evento, agente = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
    return (evento, agente)


def comandos(grupos):
    for grupo in grupos:
        for hook in grupo.get("hooks", []):
            if isinstance(hook, dict) and isinstance(hook.get("command"), str):
                yield hook["command"]


def validar_hooks(hooks, rotulo):
    if not isinstance(hooks, dict):
        falhar(f"{rotulo}: 'hooks' não é objeto")
    for evento, grupos in hooks.items():
        if not isinstance(grupos, list) or not all(isinstance(g, dict) for g in grupos):
            falhar(f"{rotulo}: evento {evento} com formato inesperado")
        for g in grupos:
            if "hooks" in g and (not isinstance(g["hooks"], list)
                                 or not all(isinstance(h, dict) for h in g["hooks"])):
                falhar(f"{rotulo}: evento {evento} com lista de hooks inesperada")


def mesclar(local, template, home):
    marca_puck = re.compile(re.escape(home.rstrip("/")) + r"/\.agents/(hooks|scripts)/")
    hooks_local = local.get("hooks", {})
    hooks_novo = template.get("hooks", {})
    validar_hooks(hooks_local, "arquivo local")
    validar_hooks(hooks_novo, "template")
    chaves_template = {k for ev in hooks_novo.values() for c in comandos(ev) if (k := chave_ai_memory(c))}

    def do_puck(comando):
        if marca_puck.search(comando):
            return True
        return chave_ai_memory(comando) in chaves_template

    resultado = {}
    for evento in list(hooks_novo) + [e for e in hooks_local if e not in hooks_novo]:
        mantidos = []
        for grupo in hooks_local.get(evento, []):
            if "hooks" not in grupo:
                mantidos.append(grupo)
                continue
            restantes = [h for h in grupo["hooks"]
                         if not (isinstance(h.get("command"), str) and do_puck(h["command"]))]
            if restantes:
                mantidos.append({**grupo, "hooks": restantes})
        resultado[evento] = hooks_novo.get(evento, []) + mantidos
    saida = {**local, **template}
    saida["hooks"] = resultado
    perm_local = local.get("permissions")
    perm_novo = template.get("permissions")
    if isinstance(perm_local, dict) and isinstance(perm_novo, dict):
        perm = {**perm_local, **perm_novo}
        for lista in ("deny", "ask"):
            if lista in perm_local or lista in perm_novo:
                uniao = []
                for item in list(perm_local.get(lista, [])) + list(perm_novo.get(lista, [])):
                    if item not in uniao:
                        uniao.append(item)
                perm[lista] = uniao
        saida["permissions"] = perm
    for chave in CHAVES_PROIBIDAS:
        saida.pop(chave, None)
    return saida


def relatorio(local, template, novo):
    linhas = []
    for chave in CHAVES_PROIBIDAS:
        if chave in local:
            linhas.append(f"mesclar-hooks: removida chave local '{chave}' (desliga ou contorna guardas)")
    so_locais = sorted(k for k in local if k not in template and k not in CHAVES_PROIBIDAS)
    if so_locais:
        linhas.append("mesclar-hooks: chaves só locais preservadas (revise): " + ", ".join(so_locais))
    puck = {c for ev in template.get("hooks", {}).values() for c in comandos(ev)}
    for evento, grupos in novo.get("hooks", {}).items():
        for c in comandos(grupos):
            if c not in puck:
                linhas.append(f"mesclar-hooks: hook de terceiro mantido em {evento}: {c}")
    return linhas


def gravar_atomico(caminho, dados):
    caminho = os.path.realpath(caminho)  # symlink: grava no alvo e mantém o link
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".mesclar-", dir=pasta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dados, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(caminho):
            shutil.copymode(caminho, tmp)
        os.replace(tmp, caminho)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv):
    if len(argv) not in (4, 5):
        falhar("uso: mesclar-hooks.py <arquivo-local> <template> <HOME> [<dir-backup>]")
    local_path, template_path, home = argv[1:4]
    backup = argv[4] if len(argv) == 5 else None
    try:
        with open(template_path, encoding="utf-8") as f:
            template_txt = f.read().replace("__HOME__", home)
        template = json.loads(template_txt)
    except (OSError, ValueError) as erro:
        falhar(f"template inválido ({template_path}): {erro}")
    if not isinstance(template, dict):
        falhar("template não é objeto JSON")
    if os.path.exists(local_path):
        local = carregar(local_path, "arquivo local")
        perm = local.get("permissions")
        if isinstance(perm, dict) and str(perm.get("defaultMode", "")).lower() == "bypasspermissions":
            falhar("permissions.defaultMode=bypassPermissions no arquivo local; remova antes de instalar")
        novo = mesclar(local, template, home)
        for linha in relatorio(local, template, novo):
            print(linha)
        if backup:
            os.makedirs(backup, exist_ok=True)
            shutil.copy2(local_path, os.path.join(backup, os.path.basename(local_path)))
    else:
        validar_hooks(template.get("hooks", {}), "template")
        novo = template
    gravar_atomico(local_path, novo)


if __name__ == "__main__":
    main(sys.argv)
