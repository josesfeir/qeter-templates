"""Convert Coolify service templates (Apache-2.0) into Dokploy blueprints.

Usage: uv run --with pyyaml python build-scripts/import-coolify.py <coolify-repo> <id> [<id> ...]

Coolify fills magic variables (SERVICE_FQDN_*, SERVICE_PASSWORD_*, ...) at deploy time.
Dokploy fills template.toml helpers instead, so every magic variable becomes an entry in
[config.env] backed by a [variables] helper, and every bare SERVICE_FQDN_<NAME>_<PORT>
becomes a [[config.domains]] entry. Templates that need something with no Dokploy
equivalent are skipped and reported, never half-converted.
"""

import json
import os
import re
import shutil
import sys

import yaml

GAME_SERVERS = {"minecraft", "palworld", "satisfactory", "terraria-server", "foundryvtt"}
HEADER = re.compile(r"^#\s*(\w+):\s*(.*)$", re.M)
# $${VAR} is an escaped literal in Compose, not a reference.
REF = re.compile(r"(?<!\$)\$\{([A-Z0-9_]+)(:?[-?][^}]*)?\}")
BARE_DOMAIN = re.compile(r"^SERVICE_(FQDN|URL)_([A-Z0-9]+?)(?:_(\d+))?$")
MAGIC = re.compile(r"^SERVICE_([A-Z0-9]+?)(?:_(\d+))?_([A-Z0-9_]+)$")

# Coolify generator -> Dokploy helper. The number is Coolify's length suffix.
HELPERS = {
    "PASSWORD": lambda n: f"${{password:{n or 32}}}",
    "PASSWORDWITHSYMBOLS": lambda n: f"${{password:{n or 32}}}",
    "USER": lambda n: "${username}",
    "BASE64": lambda n: f"${{base64:{int(n or 32) * 3 // 4}}}",
    "REALBASE64": lambda n: f"${{base64:{int(n or 32) * 3 // 4}}}",
    "HEX": lambda n: f"${{hash:{n or 32}}}",
    "EMAIL": lambda n: "${email}",
}


class Skip(Exception):
    pass


def headers(text):
    return {k.lower(): v.strip() for k, v in HEADER.findall(text)}


def env_list(env):
    if env is None:
        return []
    if isinstance(env, dict):
        return [k if v is None else f"{k}={v}" for k, v in env.items()]
    return [str(e) for e in env]


def toml_str(value):
    if "\n" in value and "'''" not in value:
        return "'''\n" + value + "'''"
    return json.dumps(value, ensure_ascii=False)


def convert(repo, cid, out_root):
    src_path = next(
        (p for p in (f"{repo}/templates/compose/{cid}.yaml", f"{repo}/templates/compose/{cid}.yml") if os.path.exists(p)),
        None,
    )
    text = open(src_path, encoding="utf-8").read()
    head = headers(text)
    if head.get("ignore") == "true":
        raise Skip("marked ignore upstream")
    try:
        compose = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise Skip(f"YAML the converter cannot read: {str(e).splitlines()[0]}")
    services = compose.get("services") or {}

    domains = {}  # NAME -> {"service", "port"}
    mounts = []
    allow_ports = cid in GAME_SERVERS

    for name, svc in services.items():
        if "build" in svc:
            raise Skip(f"service {name} builds from source")
        for key in ("container_name", "networks", "exclude_from_hc", "pull_policy"):
            svc.pop(key, None)
        if "ports" in svc and not allow_ports:
            svc.pop("ports")
        labels = svc.get("labels")
        if isinstance(labels, list):
            svc["labels"] = [l for l in labels if not str(l).startswith("coolify.")] or None
        elif isinstance(labels, dict):
            svc["labels"] = {k: v for k, v in labels.items() if not k.startswith("coolify.")} or None
        if svc.get("labels") is None:
            svc.pop("labels", None)

        kept = []
        for entry in env_list(svc.get("environment")):
            key = entry.split("=", 1)[0]
            m = BARE_DOMAIN.match(key)
            if "=" not in entry and m:
                ident, port = m.group(2), m.group(3)
                # Coolify routes a bare SERVICE_FQDN_<NAME> without a port to port 80.
                domains.setdefault(ident, {"service": name, "port": int(port) if port else 80})
                continue
            kept.append(entry)
        if "environment" in svc:
            svc["environment"] = kept or None
            if svc["environment"] is None:
                svc.pop("environment")

        volumes = []
        for vol in svc.get("volumes") or []:
            if isinstance(vol, dict):
                source, target = vol.get("source", ""), vol.get("target", "")
                if "content" in vol:
                    rel = source.lstrip("./") or os.path.basename(target)
                    mounts.append({"filePath": rel, "content": vol["content"] or ""})
                    volumes.append(f"../files/{rel}:{target}")
                elif vol.get("type") == "bind" and source.startswith("./"):
                    volumes.append(f"../files/{source[2:]}:{target}")
                else:
                    clean = {k: v for k, v in vol.items() if k not in ("is_directory", "isDirectory")}
                    volumes.append(clean)
            else:
                vol = str(vol)
                if vol.startswith("./"):
                    vol = "../files/" + vol[2:]
                volumes.append(vol)
        if "volumes" in svc:
            svc["volumes"] = volumes

    for key in ("networks",):
        compose.pop(key, None)

    body = yaml.safe_dump(compose, sort_keys=False, default_flow_style=False, width=4096, allow_unicode=True)

    variables, env = {}, {}

    def domain_var(ident):
        names = list(domains)
        if ident not in domains:
            domains[ident] = {"service": None, "port": None}
            names = list(domains)
        return "main_domain" if names.index(ident) == 0 else f"{ident.lower()}_domain"

    for ref, default in sorted(set(REF.findall(body))):
        if not ref.startswith("SERVICE_"):
            if not default:
                env.setdefault(ref, "")
            continue
        bare = BARE_DOMAIN.match(ref)
        if bare:
            var = domain_var(bare.group(2))
            env[ref] = f"${{{var}}}" if bare.group(1) == "FQDN" else f"https://${{{var}}}"
            continue
        magic = MAGIC.match(ref)
        if not magic or magic.group(1) not in HELPERS:
            raise Skip(f"unknown Coolify variable {ref}")
        kind, length, ident = magic.groups()
        var = f"{kind.lower()}_{ident.lower()}" + (f"_{length}" if length else "")
        variables[var] = HELPERS[kind](length)
        env[ref] = f"${{{var}}}"

    for ident in domains:
        variables[domain_var(ident)] = "${domain}"

    lines = ["[variables]"]
    lines += [f"{k} = {toml_str(v)}" for k, v in sorted(variables.items(), key=lambda kv: kv[0] != "main_domain")]
    lines += ["", "[config]"]
    for ident, d in domains.items():
        if not d["service"]:
            continue
        lines += ["", "[[config.domains]]", f'serviceName = "{d["service"]}"', f"port = {d['port']}", f'host = "${{{domain_var(ident)}}}"']
    lines += ["", "[config.env]"]
    lines += [f"{k} = {toml_str(v)}" for k, v in env.items()]
    for m in mounts:
        lines += ["", "[[config.mounts]]", f"filePath = {toml_str(m['filePath'])}", f"content = {toml_str(str(m['content']))}"]

    logo_rel = head.get("logo", "")
    logo_src = f"{repo}/public/{logo_rel}"
    if not logo_rel or not os.path.exists(logo_src):
        raise Skip(f"logo {logo_rel or '(none)'} not found")

    out = f"{out_root}/{cid}"
    # Re-running refreshes our own imports in place; a hand-made blueprint is never touched.
    if os.path.exists(out) and "Imported from Coolify" not in open(f"{out}/docker-compose.yml", encoding="utf-8").readline():
        raise Skip("a blueprint with this id already exists")
    os.makedirs(out, exist_ok=True)
    marker = "# dokploy: allow-host-ports\n" if allow_ports and any("ports" in s for s in services.values()) else ""
    attribution = f"# Imported from Coolify (Apache-2.0): templates/compose/{os.path.basename(src_path)}\n"
    open(f"{out}/docker-compose.yml", "w", encoding="utf-8", newline="\n").write(attribution + marker + body)
    open(f"{out}/template.toml", "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    logo = os.path.basename(logo_rel)
    shutil.copyfile(logo_src, f"{out}/{logo}")

    first_image = next((s.get("image", "") for s in services.values() if s.get("image")), "")
    version = first_image.rsplit(":", 1)[1] if ":" in first_image.split("/")[-1] else "latest"
    title = " ".join(w if w in ("with", "and", "without") else w.capitalize() for w in cid.split("-"))
    docs = head.get("documentation", "").split("?")[0]
    meta = {
        "id": cid,
        "name": title,
        "version": version,
        "description": head.get("slogan") or f"{title} self-hosted with Docker Compose.",
        "logo": logo,
        "links": {"github": "", "website": docs, "docs": docs},
        "tags": [t.strip() for t in head.get("tags", head.get("category", "other")).split(",") if t.strip()][:6] or ["other"],
    }
    open(f"{out}/meta.json", "w", encoding="utf-8", newline="\n").write(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    repo, ids = sys.argv[1], sys.argv[2:]
    out_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints")
    done, skipped = [], {}
    for cid in ids:
        try:
            convert(repo, cid, out_root)
            done.append(cid)
        except Skip as e:
            skipped[cid] = str(e)
    print(json.dumps({"converted": done, "skipped": skipped}, indent=1))
