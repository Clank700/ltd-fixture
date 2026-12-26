#!/usr/bin/env python3
"""Export and synchronise a private objdiff report with LTD."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 does not include tomllib.
    tomllib = None  # type: ignore[assignment]
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# Cloudflare rejects the default "Python-urllib" signature (error 1010).
USER_AGENT = "ltd-export/1"
MAX_CHUNK = 200
HEX = set("0123456789abcdef")


class ExportError(Exception):
    pass


class ProjectClosed(Exception):
    """The project is no longer listed. That must not turn the maintainer's CI red."""


def load_manifest(path: Path) -> dict[str, Any]:
    if sys.version_info < (3, 11) or tomllib is None:
        raise ExportError("Python 3.11+ is required (tomllib is unavailable on Python 3.10).")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ExportError(f"cannot read manifest {path}: {exc}") from exc
    project = data.get("project")
    if not isinstance(project, dict):
        raise ExportError("manifest must contain a [project] table")
    slug, target = project.get("slug"), project.get("target")
    url = os.environ.get("LTD_URL") or project.get("url")
    report = project.get("report")
    if not isinstance(slug, str) or not __import__("re").fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", slug):
        raise ExportError("project.slug must match the LTD slug format")
    if not isinstance(target, str) or not __import__("re").fullmatch(r"[A-Za-z0-9._-]{1,48}", target):
        raise ExportError("project.target must match the LTD target format")
    if not isinstance(url, str):
        raise ExportError("set project.url or LTD_URL")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")):
        raise ExportError("LTD URL must use HTTPS (HTTP is allowed only for localhost/127.0.0.1)")
    if not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ExportError("LTD URL must be an origin or base path without credentials, query, or fragment")
    if report is not None and not isinstance(report, str):
        raise ExportError("project.report must be a path string")
    return {"slug": slug, "target": target, "url": url.rstrip("/"), "report": report,
            "fingerprints": project.get("fingerprints"), "meta": repo_meta(path, data)}


def repo_meta(manifest_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    """What the repository declares: marathon opt-in, franchise and art beside the manifest."""
    project = data["project"]
    marathon = data.get("marathon")
    meta: dict[str, Any] = {"marathon": bool(isinstance(marathon, dict) and marathon.get("ready") is True)}
    franchise = project.get("franchise")
    if franchise is not None:
        if not isinstance(franchise, str) or not 1 <= len(franchise.strip()) <= 40 or any(c in franchise for c in "<>\r\n"):
            raise ExportError("project.franchise must be 1 to 40 characters without < or >")
        meta["franchise"] = franchise.strip()
    for name in ("cover", "banner"):
        for ext in ("png", "jpg", "webp"):
            if (manifest_path.parent / f"{name}.{ext}").is_file():
                meta[name] = ext
                break
    return meta


def resolve_path(manifest_path: Path, value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else manifest_path.parent / p


def git_value(args: list[str], cwd: Path) -> str:
    try:
        return subprocess.check_output(["git", *args], cwd=cwd, text=True, stderr=subprocess.PIPE).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ExportError(f"git {' '.join(args)} failed: {exc}") from exc


def require_clean(cwd: Path, allow_dirty: bool) -> None:
    if allow_dirty:
        return
    status = git_value(["status", "--porcelain", "--untracked-files=no"], cwd)
    if status:
        raise ExportError("tracked worktree is dirty; commit changes or pass --allow-dirty")


def read_fingerprints(path: Path | None) -> dict[tuple[str, str], str]:
    if path is None:
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExportError(f"cannot read fingerprints file {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ExportError("fingerprints JSON must be a nested {unit: {symbol: hex}} object")
    result: dict[tuple[str, str], str] = {}
    for unit, symbols in raw.items():
        if not isinstance(unit, str) or not isinstance(symbols, dict):
            raise ExportError("fingerprints JSON must be a nested {unit: {symbol: hex}} object")
        for symbol, digest in symbols.items():
            if not isinstance(symbol, str) or not isinstance(digest, str) or not (16 <= len(digest) <= 64) or any(c not in HEX for c in digest):
                raise ExportError(f"invalid fingerprint for {unit!r}/{symbol!r}")
            result[(unit, symbol)] = digest
    return result


def parse_size(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ExportError("objdiff function size must be an integer or decimal string")
    try:
        if isinstance(value, str):
            if not value.isascii() or not value.isdecimal():
                raise ValueError("not a decimal integer")
            size = int(value, 10)
        elif isinstance(value, float):
            if not value.is_integer():
                raise ValueError("not an integer")
            size = int(value)
        else:
            size = value
    except (ValueError, OverflowError) as exc:
        raise ExportError("objdiff function size must be a decimal integer") from exc
    if size < 1 or size > 4_000_000:
        raise ExportError("function size must be between 1 and 4000000")
    return size


def build_functions(report: dict[str, Any], target: str, fingerprints: dict[tuple[str, str], str]) -> list[dict[str, Any]]:
    units = report.get("units")
    if not isinstance(units, list):
        raise ExportError("objdiff report must contain a units array")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for unit_info in units:
        if not isinstance(unit_info, dict) or not isinstance(unit_info.get("name"), str):
            raise ExportError("each objdiff unit must have a name")
        unit_name = unit_info["name"]
        unit_id = hashlib.sha256(f"{target}\0{unit_name}".encode("utf-8")).hexdigest()[:16]
        functions = unit_info.get("functions", [])
        if not isinstance(functions, list):
            raise ExportError(f"functions for unit {unit_name!r} must be an array")
        for function in functions:
            if not isinstance(function, dict) or not isinstance(function.get("name"), str):
                raise ExportError(f"each function in unit {unit_name!r} must have a name")
            name = function["name"]
            size = parse_size(function.get("size"))
            matched_percent = function.get("fuzzy_match_percent", 0)
            if isinstance(matched_percent, bool) or not isinstance(matched_percent, (int, float)):
                raise ExportError(f"invalid fuzzy_match_percent for {unit_name!r}/{name!r}")
            ident = hashlib.sha256(f"{target}\0{unit_name}\0{name}".encode("utf-8")).hexdigest()[:32]
            if ident in seen:
                raise ExportError(f"duplicate function identifier in objdiff report: {ident}")
            seen.add(ident)
            supplied = fingerprints.get((unit_name, name))
            fingerprint = supplied[:32] if supplied else hashlib.sha256(str(size).encode("ascii")).hexdigest()[:32]
            out.append({"id": ident, "unit": unit_id, "size": size, "matched": matched_percent == 100,
                        "fingerprint": fingerprint})
    return out


def validate_report_body(body: dict[str, Any]) -> None:
    import re
    keys = {"schema", "target", "revision", "based_on", "committed_at", "functions", "final"}
    if not isinstance(body, dict) or not keys.issubset(body) or set(body) - (keys | {"remove", "meta"}):
        raise ExportError("report body has fields outside the ltd.report/1 schema")
    if (body["schema"] != "ltd.report/1" or not isinstance(body["target"], str)
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,48}", body["target"])):
        raise ExportError("invalid schema or target")
    if not isinstance(body["revision"], str) or not re.fullmatch(r"[0-9a-f]{40}", body["revision"]):
        raise ExportError("revision must be 40 lowercase hex characters")
    if body["based_on"] is not None and not re.fullmatch(r"[0-9a-f]{40}", str(body["based_on"])):
        raise ExportError("index revision must be 40 lowercase hex characters")
    if isinstance(body["committed_at"], bool) or not isinstance(body["committed_at"], int) or body["committed_at"] <= 0:
        raise ExportError("committed_at must be a positive integer")
    if not isinstance(body["final"], bool):
        raise ExportError("final must be a boolean")
    if not isinstance(body["functions"], list) or len(body["functions"]) > MAX_CHUNK:
        raise ExportError(f"functions must have at most {MAX_CHUNK} entries")
    removed = body.get("remove", [])
    if not isinstance(removed, list) or len(removed) > MAX_CHUNK:
        raise ExportError(f"remove must have at most {MAX_CHUNK} entries")
    for fn in body["functions"]:
        if not isinstance(fn, dict) or set(fn) != {"id", "unit", "size", "matched", "fingerprint"}:
            raise ExportError("function has fields outside the report schema")
        if (not isinstance(fn["id"], str) or not re.fullmatch(r"[0-9a-f]{32}", fn["id"])
                or not isinstance(fn["unit"], str) or not re.fullmatch(r"[0-9a-f]{16}", fn["unit"])):
            raise ExportError("invalid function id or unit")
        if isinstance(fn["size"], bool) or not isinstance(fn["size"], int) or not 1 <= fn["size"] <= 4_000_000:
            raise ExportError("function size must be between 1 and 4000000")
        if not isinstance(fn["matched"], bool) or not isinstance(fn["fingerprint"], str) or not re.fullmatch(r"[0-9a-f]{16,64}", fn["fingerprint"]):
            raise ExportError("invalid matched or fingerprint field")
    if any(not isinstance(i, str) or not re.fullmatch(r"[0-9a-f]{32}", i) for i in removed):
        raise ExportError("remove entries must be 32 lowercase hex characters")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise ExportError("server redirected request; redirects are not followed")


def request_json(url: str, token: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="GET" if data is None else "POST")
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=30) as response:
            parsed = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        if exc.code == 403 and "project_closed" in detail:
            raise ProjectClosed from exc
        raise ExportError(f"LTD returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise ExportError(f"LTD request failed: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ExportError("LTD response was not a JSON object")
    return parsed


def get_index(base: str, slug: str, token: str) -> tuple[str | None, dict[str, dict[str, Any]]]:
    revision: str | None = None
    result: dict[str, dict[str, Any]] = {}
    after: str | None = None
    cursors: set[str] = set()
    while True:
        query = "" if after is None else "?after=" + urllib.parse.quote(after, safe="")
        page = request_json(f"{base}/api/sync/{slug}/index{query}", token)
        if after is None:
            revision = page.get("revision")
        rows = page.get("functions")
        if not isinstance(rows, list):
            raise ExportError("index response is missing functions array")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                raise ExportError("invalid function in index response")
            result[row["id"]] = row
        nxt = page.get("next")
        if nxt is None:
            break
        if not isinstance(nxt, str) or nxt in cursors:
            raise ExportError("invalid pagination cursor in index response")
        cursors.add(nxt)
        after = nxt
    return revision, result


def chunks(functions: list[dict[str, Any]], removed: list[str], metadata: dict[str, Any]) -> list[dict[str, Any]]:
    count = max(1, (len(functions) + MAX_CHUNK - 1) // MAX_CHUNK, (len(removed) + MAX_CHUNK - 1) // MAX_CHUNK)
    result = []
    for i in range(count):
        body = {**metadata, "functions": functions[i * MAX_CHUNK:(i + 1) * MAX_CHUNK],
                "remove": removed[i * MAX_CHUNK:(i + 1) * MAX_CHUNK], "final": i == count - 1}
        validate_report_body(body)
        result.append(body)
    return result


def oidc_token(base: str) -> str | None:
    request_url, request_token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not request_url or not request_token:
        return None
    origin = urllib.parse.urlsplit(base)
    audience = f"{origin.scheme}://{origin.netloc}"
    sep = "&" if "?" in request_url else "?"
    url = request_url + sep + urllib.parse.urlencode({"audience": audience})
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {request_token}", "Accept": "application/json",
                                                  "User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            value = json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise ExportError(f"cannot request GitHub Actions OIDC token: {exc}") from exc
    token = value.get("value") if isinstance(value, dict) else None
    return token if isinstance(token, str) and token else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=".ltd/manifest.toml")
    parser.add_argument("--report")
    parser.add_argument("--revision")
    parser.add_argument("--committed-at", type=int)
    parser.add_argument("--allow-dirty", action="store_true")
    parser.add_argument("--allow-mass-removal", action="store_true",
                        help="really remove more than half of the functions LTD knows")
    parser.add_argument("--check", action="store_true", help="validate everything and print totals; sends nothing")
    parser.add_argument("--dry-run", action="store_true", help="print the exact data that would be sent; sends nothing")
    args = parser.parse_args(argv)
    offline = args.check or args.dry_run
    try:
        manifest_path = Path(args.manifest).resolve()
        manifest = load_manifest(manifest_path)
        cwd = Path.cwd()
        require_clean(cwd, args.allow_dirty or offline)
        revision = args.revision or git_value(["rev-parse", "HEAD"], cwd)
        committed_at = args.committed_at if args.committed_at is not None else int(git_value(["show", "-s", "--format=%ct", "HEAD"], cwd))
        report_arg = args.report or manifest["report"]
        if not report_arg:
            raise ExportError("set project.report in the manifest or pass --report")
        report_path = Path(report_arg).resolve() if args.report else resolve_path(manifest_path, report_arg)
        try:
            report_data = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ExportError(f"cannot read objdiff report {report_path}: {exc}") from exc
        if not isinstance(report_data, dict):
            raise ExportError("objdiff report must be a JSON object")
        fp_path = manifest.get("fingerprints")
        fps = read_fingerprints(resolve_path(manifest_path, fp_path) if isinstance(fp_path, str) else None)
        functions = build_functions(report_data, manifest["target"], fps)
        if not functions:
            raise ExportError(f"{report_path} lists no functions, which would empty the project; check the build step")
        token = os.environ.get("LTD_SYNC_TOKEN") or (oidc_token(manifest["url"]) if not offline else None)
        if not offline and not token:
            raise ExportError("set LTD_SYNC_TOKEN or run in GitHub Actions with OIDC token request variables")
        local = {fn["id"]: fn for fn in functions}
        for attempt in range(3):
            based_on, current = (None, {}) if offline else get_index(manifest["url"], manifest["slug"], token or "")
            changed = [fn for fn in functions if fn["id"] not in current or any(current[fn["id"]].get(k) != fn[k] for k in ("unit", "size", "matched", "fingerprint"))]
            removed = sorted(set(current) - set(local))
            if len(removed) > len(current) // 2 and not args.allow_mass_removal:
                raise ExportError(f"this report would remove {len(removed)} of {len(current)} functions; "
                                  "check the build step, or pass --allow-mass-removal if that is intended")
            metadata = {"schema": "ltd.report/1", "target": manifest["target"], "revision": revision, "based_on": based_on, "committed_at": committed_at,
                        "meta": manifest["meta"]}
            payloads = chunks(changed, removed, metadata)
            if args.check:
                matched = [fn for fn in functions if fn["matched"]]
                total, done = sum(fn["size"] for fn in functions), sum(fn["size"] for fn in matched)
                print(f"ok: {manifest['slug']} ({manifest['target']}) for {manifest['url']}")
                print(f"functions: {len(matched)} of {len(functions)} matched")
                print(f"bytes: {done} of {total} matched ({100 * done / total:.2f}%)")
                print("one entry, as LTD would receive it: " + json.dumps(functions[0]))
            elif args.dry_run:
                print(json.dumps(payloads, indent=2))
            else:
                for sent, body in enumerate(payloads):
                    try:
                        request_json(f"{manifest['url']}/api/sync/{manifest['slug']}/report", token or "", body)
                    except ExportError as exc:
                        if "stale_index" in str(exc) and attempt < 2:
                            break
                        if "sync_quota" not in str(exc):
                            raise
                        raise ExportError(f"daily upload limit reached after {sent} of {len(payloads)} parts. Nothing is lost: "
                                          "run this again after 00:00 UTC and it continues where it stopped") from exc
                else:
                    print(json.dumps({"uploaded_chunks": len(payloads), "changed": len(changed), "removed": len(removed)}))
                    break
                continue
            if offline:
                break
    except ProjectClosed:
        print("LTD no longer lists this project. You can delete .ltd/ and .github/workflows/ltd.yml.")
    except (ExportError, ValueError) as exc:
        print(f"export: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
