"""Cross-platform helper for lark-cli operations (Python 3.9+, stdlib only).

Eliminates common Windows PowerShell / sandbox pitfalls while enforcing strict safety guards:
- Resolves `lark-cli` executable cleanly on Windows (.cmd/.exe) and POSIX via shutil.which
- Uses workspace-local temporary paths (`.feishu-helper-tmp/`) instead of system TEMP for Windows sandbox compatibility
- Enforces pinned `profile`, `app_id`, split `read_identity`/`write_identity`, and `user_open_id` (for user writes) via `whoami`
- Allows identity-only config (without base_token/table_id) for pure minutes/doc read-only flows
- Writes temporary JSON payloads in strict UTF-8 without BOM (Python 3.9+ compatible) and cleans up automatically
- Retries transient network errors ONLY on read-only operations (write operations never auto-retry)
- Validates non-empty transcripts and protects existing local raw transcripts from overwrite
- Paginates full Base tables via `has_more` / `--offset` and extracts JD links ONLY from configured JD fields
- Requires explicit `--record-id`, restricts writable fields to review-doc links by default, checks Bot `permission_grant.status == "granted"`, and verifies exact record_id & written link values via `+record-get` readback
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlparse
import uuid


TRANSIENT_HINTS = ("unexpected eof", "eof", "connection reset", "context deadline exceeded", "timed out")
DOCX_URL_RE = re.compile(r"https://[^\s\"'()]+/docx/[A-Za-z0-9]+")
ANY_URL_RE = re.compile(r"https?://[^\s\"'()\[\]<>]+")
DEFAULT_JD_FIELDS = ("岗位 JD", "岗位正文", "JD")
WORKSPACE_TMP_DIRNAME = ".feishu-helper-tmp"


def find_lark_cli() -> str:
    exe = shutil.which("lark-cli")
    if not exe:
        raise RuntimeError("未找到 lark-cli 可执行文件，请先确认已安装 @larksuite/cli 并在 PATH 中。")
    return exe


def extract_minute_token(url_or_token: str) -> str:
    text = url_or_token.strip()
    if "://" in text:
        parsed = urlparse(text)
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            raise ValueError(f"无法从链接解析 minute_token：{url_or_token}")
        return parts[-1]
    return text.split("?", 1)[0].split("#", 1)[0]


def extract_json_payload(stdout: str) -> dict:
    text = stdout.strip()
    if not text:
        raise RuntimeError("lark-cli 返回空输出。")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        idx = text.find("{")
        if idx != -1:
            return json.loads(text[idx:])
        raise


def build_lark_cmd(args: list[str], profile: str | None = None) -> list[str]:
    exe = find_lark_cli()
    prefix = [exe]
    if profile:
        prefix.extend(["--profile", profile])
    return [*prefix, *args]


def run_lark_json(args: list[str], retries: int = 0, profile: str | None = None, is_write: bool = False) -> dict:
    """Execute lark-cli and parse JSON.

    Write operations enforce retries=0 so ambiguous network failures like `unexpected EOF`
    never silently create duplicate cloud resources.
    """
    effective_retries = 0 if is_write else max(0, retries)
    cmd = build_lark_cmd(args, profile=profile)
    last_err = ""
    for attempt in range(effective_retries + 1):
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        combined = f"{proc.stdout}\n{proc.stderr}".strip()
        if proc.returncode == 0:
            try:
                data = extract_json_payload(proc.stdout)
                if isinstance(data, dict) and data.get("ok") is False:
                    msg = json.dumps(data, ensure_ascii=False)
                    if attempt < effective_retries and any(h in msg.lower() for h in TRANSIENT_HINTS):
                        time.sleep(1.0)
                        continue
                    raise RuntimeError(msg)
                return data
            except json.JSONDecodeError as exc:
                last_err = f"JSON 解析失败：{exc}；原始输出：{combined[:500]}"
        else:
            last_err = combined or f"退出码 {proc.returncode}"
        if attempt < effective_retries and any(h in last_err.lower() for h in TRANSIENT_HINTS):
            time.sleep(1.0)
            continue
        break

    hint = "（写操作已禁用自动重试以防重复创建，请先核查远端是否已生效后再决定是否重试）" if is_write else ""
    raise RuntimeError(f"lark-cli 执行失败（{' '.join(args[:3])}）：{last_err}{hint}")


def load_binding_config(path: Path, require_base: bool = True) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"绑定配置必须为 JSON 对象：{path}")
    if require_base and (not data.get("base_token") or not data.get("table_id")):
        raise ValueError(f"绑定配置缺少 base_token 或 table_id：{path}")
    return data


def resolve_bound_auth(
    args: argparse.Namespace,
    cfg: dict | None = None,
    mode: str = "read",
    strict: bool = False,
    require_complete_write: bool = False,
) -> tuple[str | None, str]:
    """Resolve (profile, identity) for read or write mode, rejecting conflicts and incomplete write bindings."""
    cfg = cfg or {}
    cfg_profile = str(cfg["profile"]).strip() if cfg.get("profile") else None
    cli_profile = getattr(args, "profile", None)
    cli_profile = str(cli_profile).strip() if cli_profile else None

    if strict and cfg_profile and cli_profile and cli_profile != cfg_profile:
        raise ValueError(f"参数 --profile={cli_profile!r} 与绑定配置中的 profile={cfg_profile!r} 冲突，拒绝执行。")
    profile = cli_profile or cfg_profile

    mode_key = "write_identity" if mode == "write" else "read_identity"
    raw_cfg_id = cfg.get(mode_key) or cfg.get("identity")
    cfg_identity = str(raw_cfg_id).strip() if raw_cfg_id else None
    cli_identity = getattr(args, "identity", None)
    cli_identity = str(cli_identity).strip() if cli_identity else None

    if strict and cfg_identity and cli_identity and cli_identity != cfg_identity:
        raise ValueError(f"参数 --identity={cli_identity!r} 与绑定配置中的 {mode_key}/identity={cfg_identity!r} 冲突，拒绝执行。")
    identity = cli_identity or cfg_identity

    if require_complete_write:
        missing = []
        if not profile:
            missing.append("profile")
        if not str(cfg.get("app_id") or "").strip():
            missing.append("app_id")
        if not identity:
            missing.append("write_identity/identity")
        if identity == "user" and not str(cfg.get("user_open_id") or "").strip():
            missing.append("user_open_id")
        if missing:
            raise ValueError(
                f"绑定配置不完整，写操作必须显式锁定 {', '.join(missing)}（禁止静默退回默认登录或未核验账号）。"
            )

    return profile, identity or "user"


def verify_bound_identity(
    profile: str | None,
    expected_app_id: str | None,
    identity: str,
    expected_user_open_id: str | None = None,
) -> dict:
    """Verify via `lark-cli whoami --as <identity>` that active appId, identity, and user openId match bound config."""
    info = run_lark_json(["whoami", "--as", identity], retries=0, profile=profile, is_write=False)
    actual_identity = str(info.get("identity") or "").strip()
    if actual_identity and actual_identity != identity:
        raise RuntimeError(
            f"当前 profile={profile or '(default)'} 生效身份 identity={actual_identity!r} "
            f"与期望写身份 {identity!r} 不一致，已中止写操作。"
        )
    actual_app_id = str(info.get("appId") or "").strip()
    if expected_app_id and actual_app_id != expected_app_id:
        raise RuntimeError(
            f"当前 profile={profile or '(default)'} 对应的 appId={actual_app_id!r} "
            f"与绑定配置中的 app_id={expected_app_id!r} 不一致，已中止写操作。"
        )
    if identity == "user" and expected_user_open_id:
        on_behalf = info.get("onBehalfOf") or {}
        actual_open_id = str(on_behalf.get("openId") or "").strip()
        if actual_open_id != expected_user_open_id:
            raise RuntimeError(
                f"当前 profile={profile or '(default)'} 登录用户 openId={actual_open_id!r} "
                f"与绑定配置中的 user_open_id={expected_user_open_id!r} 不一致，已中止写操作。"
            )
    return info


def workspace_tmp_root(base_dir: Path | None = None) -> Path:
    root = (base_dir or Path.cwd()) / WORKSPACE_TMP_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def write_temp_json(payload: object, prefix: str = "lark_payload_", base_dir: Path | None = None) -> Path:
    """Write UTF-8 no-BOM JSON payload inside workspace-local temp dir (Python 3.9+ & Windows sandbox safe)."""
    tmp_dir = workspace_tmp_root(base_dir)
    path = tmp_dir / f"{prefix}{uuid.uuid4().hex[:12]}.json"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return path


def cleanup_temp_file(path: Path) -> None:
    path.unlink(missing_ok=True)
    parent = path.parent
    if parent.name == WORKSPACE_TMP_DIRNAME:
        try:
            parent.rmdir()
        except OSError:
            pass


def filter_table_records(res: dict, keywords: list[str]) -> list[dict]:
    data = res.get("data") or {}
    fields = data.get("fields") or []
    rows = data.get("data") or []
    rids = data.get("record_id_list") or []
    lower_kws = [k.lower() for k in keywords if k]
    matches: list[dict] = []
    for rid, row in zip(rids, rows):
        record = dict(zip(fields, row))
        blob = json.dumps(record, ensure_ascii=False).lower()
        if not lower_kws or any(kw in blob for kw in lower_kws):
            matches.append({"record_id": rid, "fields": record})
    return matches


def extract_jd_doc_links(records: list[dict], cfg: dict | None = None) -> list[dict[str, str]]:
    """Extract Feishu docx links strictly from the configured JD column, preserving record_id."""
    cfg = cfg or {}
    fmap = cfg.get("field_map") or {}
    configured_jd = str(fmap["jd_doc"]).strip() if fmap.get("jd_doc") else ""
    excluded = {
        str(fmap[k]).strip()
        for k in ("qa_doc", "review_doc")
        if fmap.get(k)
    } | {"完整问答稿", "面试复盘"}

    candidate_fields = (configured_jd,) if configured_jd else DEFAULT_JD_FIELDS
    results: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in records:
        rid = str(item.get("record_id") or "")
        fields = item.get("fields") or {}
        for col in candidate_fields:
            if not col or col in excluded or col not in fields:
                continue
            val = fields.get(col)
            if val is None:
                continue
            text = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
            for url in DOCX_URL_RE.findall(text):
                key = (rid, url)
                if key not in seen:
                    seen.add(key)
                    results.append({"record_id": rid, "field": col, "url": url})
    return results


def inspect_bot_doc_permission(res: dict, identity: str) -> dict[str, object]:
    """Inspect official lark-cli `permission_grant` contract (`status == 'granted'`)."""
    if identity != "bot":
        return {"applicable": False, "user_access_verified": True, "status": "not_applicable", "warning": ""}
    data = res.get("data") or {}
    grant = (
        data.get("permission_grant")
        or (data.get("document") or {}).get("permission_grant")
        or res.get("permission_grant")
    )
    if isinstance(grant, dict):
        status = str(grant.get("status") or "").strip().lower()
        if status == "granted" or grant.get("ok") is True:
            return {"applicable": True, "user_access_verified": True, "status": status or "granted", "warning": ""}
        return {
            "applicable": True,
            "user_access_verified": False,
            "status": status or "unknown",
            "warning": f"Bot 创建文档的用户访问授权未成功（status={status or 'unknown'}），请确认目标用户可打开该文档后再回填表格。",
        }
    return {
        "applicable": True,
        "user_access_verified": False,
        "status": "missing",
        "warning": "Bot 创建文档响应中未包含 permission_grant 确认，请先核实目标用户可打开该链接后再回填表格。",
    }


def cmd_fetch_minute(args: argparse.Namespace) -> dict:
    cfg = load_binding_config(Path(args.config), require_base=False) if getattr(args, "config", None) else {}
    profile, identity = resolve_bound_auth(args, cfg, mode="read", strict=bool(cfg))
    token = extract_minute_token(args.minute)
    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        out_dir = workspace_tmp_root() / f"minutes_{token}_{uuid.uuid4().hex[:6]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    res = run_lark_json(
        [
            "minutes",
            "+detail",
            "--as",
            identity,
            "--minute-tokens",
            token,
            "--summary",
            "--chapter",
            "--keyword",
            "--transcript",
            "--overwrite",
            "--output-dir",
            str(out_dir),
        ],
        retries=1,
        profile=profile,
        is_write=False,
    )
    minutes = (res.get("data") or {}).get("minutes") or []
    if not minutes:
        raise RuntimeError(f"未获取到妙记 {token} 的返回记录。")
    raw_file = (minutes[0].get("artifacts") or {}).get("transcript_file") or ""
    src = Path(raw_file) if raw_file else None
    if not src or not src.is_file():
        raise RuntimeError(f"妙记 {token} 未生成逐字稿文件（artifacts.transcript_file 缺失或不存在）。")
    content = src.read_text(encoding="utf-8-sig")
    if not content.strip():
        raise RuntimeError(f"妙记 {token} 导出的逐字稿文件为空：{src}")

    copied_to = None
    if args.copy_to:
        dst = Path(args.copy_to)
        if dst.exists() and not args.overwrite_copy:
            raise FileExistsError(f"目标原稿文件已存在，默认拒绝覆盖：{dst}（如需覆盖请显式传入 --overwrite-copy）")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied_to = str(dst)
    return {
        "minute_token": token,
        "profile": profile,
        "identity": identity,
        "out_dir": str(out_dir),
        "transcript_file": str(src),
        "transcript_bytes": src.stat().st_size,
        "copied_to": copied_to,
        "result": res,
    }


def fetch_all_matching_records(
    base_token: str,
    table_id: str,
    identity: str,
    keywords: list[str],
    page_size: int = 200,
    profile: str | None = None,
    max_pages: int = 100,
) -> tuple[list[dict], int, int]:
    """Paginate through all records in a Base table using --offset / has_more."""
    limit = max(1, min(page_size, 200))
    offset = 0
    pages = 0
    scanned = 0
    seen_ids: set[str] = set()
    matches: list[dict] = []

    while pages < max_pages:
        cmd = [
            "base",
            "+record-list",
            "--as",
            identity,
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--format",
            "json",
            "--limit",
            str(limit),
        ]
        if offset > 0:
            cmd.extend(["--offset", str(offset)])
        res = run_lark_json(cmd, retries=1, profile=profile, is_write=False)
        pages += 1
        data = res.get("data") or {}
        rids = data.get("record_id_list") or []
        scanned += len(rids)
        for item in filter_table_records(res, keywords):
            rid = item["record_id"]
            if rid not in seen_ids:
                seen_ids.add(rid)
                matches.append(item)

        has_more = bool(data.get("has_more"))
        next_offset = data.get("next_offset")
        if not has_more:
            break
        if isinstance(next_offset, int) and next_offset > offset:
            offset = next_offset
        elif len(rids) > 0:
            offset += len(rids)
        else:
            break

    return matches, scanned, pages


def cmd_search_base(args: argparse.Namespace) -> dict:
    cfg = load_binding_config(Path(args.config), require_base=True) if args.config else {}
    profile, identity = resolve_bound_auth(args, cfg, mode="read", strict=bool(cfg))
    base_token = args.base_token or cfg.get("base_token")
    table_id = args.table_id or cfg.get("table_id")
    if not base_token or not table_id:
        raise ValueError("必须提供 --config 或同时提供 --base-token 与 --table-id。")

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] if args.keywords else []
    targets: list[tuple[str, str]] = [("main", table_id)]
    if args.include_aux and cfg.get("aux_tables"):
        for name, aux_id in cfg["aux_tables"].items():
            if aux_id:
                targets.append((name, aux_id))

    def _query(label_tid: tuple[str, str]) -> tuple[str, list[dict], int, int]:
        label, tid = label_tid
        matched, scanned, pages = fetch_all_matching_records(
            base_token=base_token,
            table_id=tid,
            identity=identity,
            keywords=keywords,
            page_size=args.limit,
            profile=profile,
        )
        return label, matched, scanned, pages

    output: dict[str, list[dict]] = {}
    stats: dict[str, dict[str, int]] = {}
    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        for label, matched, scanned, pages in pool.map(_query, targets):
            output[label] = matched
            stats[label] = {"scanned_records": scanned, "pages": pages, "matched": len(matched)}

    jd_links = extract_jd_doc_links(output.get("main", []), cfg)

    return {
        "base_token": base_token,
        "table_id": table_id,
        "profile": profile,
        "identity": identity,
        "keywords": keywords,
        "scan_stats": stats,
        "matches": output,
        "detected_jd_links": jd_links,
    }


def cmd_fetch_doc(args: argparse.Namespace) -> dict:
    cfg = load_binding_config(Path(args.config), require_base=False) if getattr(args, "config", None) else {}
    profile, identity = resolve_bound_auth(args, cfg, mode="read", strict=bool(cfg))
    return run_lark_json(
        ["docs", "+fetch", "--as", identity, "--doc", args.doc],
        retries=2,
        profile=profile,
        is_write=False,
    )


def cmd_create_url_fields(args: argparse.Namespace) -> dict:
    cfg = load_binding_config(Path(args.config), require_base=True)
    profile, identity = resolve_bound_auth(args, cfg, mode="write", strict=True, require_complete_write=True)
    verify_bound_identity(profile, cfg.get("app_id"), identity, cfg.get("user_open_id"))
    names = [n.strip() for n in args.names.split(",") if n.strip()]
    if not names:
        raise ValueError("必须通过 --names 提供至少一个字段名。")
    payload = [{"name": n, "type": "text", "style": {"type": "url"}} for n in names]
    tmp = write_temp_json(payload, prefix="lark_fields_")
    try:
        return run_lark_json(
            [
                "base",
                "+field-create",
                "--as",
                identity,
                "--base-token",
                cfg["base_token"],
                "--table-id",
                cfg["table_id"],
                "--json",
                f"@{tmp}",
            ],
            retries=0,
            profile=profile,
            is_write=True,
        )
    finally:
        cleanup_temp_file(tmp)


def cmd_create_doc(args: argparse.Namespace) -> dict:
    cfg = load_binding_config(Path(args.config), require_base=False)
    profile, identity = resolve_bound_auth(args, cfg, mode="write", strict=True, require_complete_write=True)
    verify_bound_identity(profile, cfg.get("app_id"), identity, cfg.get("user_open_id"))
    md_path = Path(args.file)
    if not md_path.is_file():
        raise ValueError(f"Markdown 文件不存在：{md_path}")
    res = run_lark_json(
        [
            "docs",
            "+create",
            "--as",
            identity,
            "--doc-format",
            "markdown",
            "--title",
            args.title,
            "--content",
            f"@{md_path}",
        ],
        retries=0,
        profile=profile,
        is_write=True,
    )
    perm = inspect_bot_doc_permission(res, identity)
    if getattr(args, "require_user_access", False) and not perm["user_access_verified"]:
        raise RuntimeError(str(perm["warning"]))
    return {"profile": profile, "identity": identity, "permission_check": perm, "result": res}


def allowed_write_fields(cfg: dict, allow_mapped: bool = False) -> set[str]:
    fmap = cfg.get("field_map") or {}
    if allow_mapped:
        return {str(v) for v in fmap.values() if v}
    review_fields = {str(fmap[k]) for k in ("qa_doc", "review_doc") if fmap.get(k)}
    return review_fields or {"完整问答稿", "面试复盘"}


def extract_urls(text: str) -> set[str]:
    return {u.rstrip(".,;:!?") for u in ANY_URL_RE.findall(text)}


def field_value_matches(expected: object, actual: object) -> bool:
    if actual is None:
        return False
    exp_text = expected if isinstance(expected, str) else json.dumps(expected, ensure_ascii=False)
    act_text = actual if isinstance(actual, str) else json.dumps(actual, ensure_ascii=False)
    exp_urls = extract_urls(exp_text)
    if exp_urls:
        act_urls = extract_urls(act_text)
        return exp_urls.issubset(act_urls)
    return actual == expected or act_text.strip() == exp_text.strip()


def readback_record(
    base_token: str,
    table_id: str,
    record_id: str,
    fields_written: dict,
    identity: str,
    profile: str | None,
) -> dict:
    cmd = [
        "base",
        "+record-get",
        "--as",
        identity,
        "--base-token",
        base_token,
        "--table-id",
        table_id,
        "--record-id",
        record_id,
        "--format",
        "json",
    ]
    for col in fields_written:
        cmd.extend(["--field-id", col])
    res = run_lark_json(cmd, retries=1, profile=profile, is_write=False)
    matches = filter_table_records(res, [])
    target = next((item for item in matches if item.get("record_id") == record_id), None)
    if target is None:
        returned_ids = [item.get("record_id") for item in matches]
        raise RuntimeError(f"回填后回读校验失败：期望记录 {record_id}，实际返回 {returned_ids}。")

    actual = target["fields"]
    mismatched: list[str] = []
    for col, expected_val in fields_written.items():
        if not field_value_matches(expected_val, actual.get(col)):
            mismatched.append(f"{col}(期望={expected_val!r}, 实际={actual.get(col)!r})")
    if mismatched:
        raise RuntimeError(f"回填后回读值不匹配（记录 {record_id}）：{'; '.join(mismatched)}。")
    return {"verified": True, "record_id": record_id, "fields": actual}


def cmd_upsert_record(args: argparse.Namespace) -> dict:
    cfg = load_binding_config(Path(args.config), require_base=True)
    profile, identity = resolve_bound_auth(args, cfg, mode="write", strict=True, require_complete_write=True)
    verify_bound_identity(profile, cfg.get("app_id"), identity, cfg.get("user_open_id"))
    if not args.record_id and not args.allow_create:
        raise ValueError("默认回写必须提供已匹配的 --record-id，避免误增新行；如确需新增岗位记录请显式传入 --allow-create。")

    raw = Path(args.fields[1:]).read_text(encoding="utf-8-sig") if args.fields.startswith("@") else args.fields
    fields_obj = json.loads(raw)
    if not isinstance(fields_obj, dict) or not fields_obj:
        raise ValueError("--fields 必须为非空 JSON 对象。")

    if not args.allow_any_field:
        allowed = allowed_write_fields(cfg, allow_mapped=args.allow_mapped_fields)
        disallowed = [k for k in fields_obj if k not in allowed]
        if disallowed:
            raise ValueError(
                f"默认回写仅允许更新复盘链接列 {sorted(allowed)}，拒绝修改字段 {disallowed}；"
                "若经用户确认需更新其他映射字段，请传入 --allow-mapped-fields 或 --allow-any-field。"
            )

    tmp = write_temp_json(fields_obj, prefix="lark_upsert_")
    try:
        cmd = [
            "base",
            "+record-upsert",
            "--as",
            identity,
            "--base-token",
            cfg["base_token"],
            "--table-id",
            cfg["table_id"],
            "--json",
            f"@{tmp}",
        ]
        if args.record_id:
            cmd.extend(["--record-id", args.record_id])
        write_res = run_lark_json(cmd, retries=0, profile=profile, is_write=True)
    finally:
        cleanup_temp_file(tmp)

    readback = None
    target_rid = args.record_id or str(((write_res.get("data") or {}).get("record") or {}).get("id") or "")
    if not getattr(args, "no_verify", False) and target_rid:
        readback = readback_record(
            base_token=cfg["base_token"],
            table_id=cfg["table_id"],
            record_id=target_rid,
            fields_written=fields_obj,
            identity=identity,
            profile=profile,
        )

    return {"profile": profile, "identity": identity, "result": write_res, "readback": readback}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_min = sub.add_parser("fetch-minute", help="Fetch Feishu minutes detail & verify non-empty transcript")
    p_min.add_argument("minute", help="Feishu minutes URL or minute_token")
    p_min.add_argument("--config", help="Optional path to binding config (identity-only config supported)")
    p_min.add_argument("--profile", help="Explicit lark-cli profile name")
    p_min.add_argument("--out-dir", help="Allowlisted output directory (defaults to workspace-local .feishu-helper-tmp)")
    p_min.add_argument("--copy-to", help="Optional destination path to copy transcript.txt (no overwrite by default)")
    p_min.add_argument("--overwrite-copy", action="store_true", help="Allow overwriting existing --copy-to file")
    p_min.add_argument("--identity", choices=("user", "bot"))
    p_min.set_defaults(func=cmd_fetch_minute)

    p_search = sub.add_parser("search-base", help="Paginate and search main + optional aux Base tables in parallel")
    p_search.add_argument("--config", help="Path to .interview-retro-feishu.json")
    p_search.add_argument("--profile", help="Explicit lark-cli profile name")
    p_search.add_argument("--base-token", help="Override base_token")
    p_search.add_argument("--table-id", help="Override table_id")
    p_search.add_argument("--keywords", default="", help="Comma-separated search keywords")
    p_search.add_argument("--limit", type=int, default=200, help="Page size per request (max 200 for json)")
    p_search.add_argument("--include-aux", action="store_true", help="Also query aux_tables in parallel")
    p_search.add_argument("--identity", choices=("user", "bot"))
    p_search.set_defaults(func=cmd_search_base)

    p_doc = sub.add_parser("fetch-doc", help="Fetch Feishu cloud doc content with read-only retry")
    p_doc.add_argument("doc", help="Feishu docx URL or document_id")
    p_doc.add_argument("--config", help="Optional path to binding config (identity-only config supported)")
    p_doc.add_argument("--profile", help="Explicit lark-cli profile name")
    p_doc.add_argument("--identity", choices=("user", "bot"))
    p_doc.set_defaults(func=cmd_fetch_doc)

    p_fields = sub.add_parser("create-url-fields", help="Create URL fields in locked Base table (strict identity check, no retry)")
    p_fields.add_argument("--config", required=True, help="Path to .interview-retro-feishu.json")
    p_fields.add_argument("--profile", help="Explicit lark-cli profile name (must match config)")
    p_fields.add_argument("--names", required=True, help="Comma-separated field names")
    p_fields.add_argument("--identity", choices=("user", "bot"))
    p_fields.set_defaults(func=cmd_create_url_fields)

    p_cdoc = sub.add_parser("create-doc", help="Create Feishu cloud doc from local Markdown (strict identity check, no retry)")
    p_cdoc.add_argument("--config", required=True, help="Path to .interview-retro-feishu.json")
    p_cdoc.add_argument("--title", required=True)
    p_cdoc.add_argument("--file", required=True)
    p_cdoc.add_argument("--profile", help="Explicit lark-cli profile name (must match config)")
    p_cdoc.add_argument("--require-user-access", action="store_true", help="Fail if Bot doc creation does not confirm user access")
    p_cdoc.add_argument("--identity", choices=("user", "bot"))
    p_cdoc.set_defaults(func=cmd_create_doc)

    p_upsert = sub.add_parser("upsert-record", help="Update a locked Base record with exact post-write readback verification")
    p_upsert.add_argument("--config", required=True, help="Path to .interview-retro-feishu.json")
    p_upsert.add_argument("--profile", help="Explicit lark-cli profile name (must match config)")
    p_upsert.add_argument("--record-id", help="Matched record_id to update (required unless --allow-create)")
    p_upsert.add_argument("--fields", required=True, help="JSON object or @file of fields to write")
    p_upsert.add_argument("--allow-create", action="store_true", help="Explicitly allow creating a new row without --record-id")
    p_upsert.add_argument("--allow-mapped-fields", action="store_true", help="Allow writing any field mapped in config.field_map")
    p_upsert.add_argument("--allow-any-field", action="store_true", help="Allow writing arbitrary fields (use only with explicit user confirmation)")
    p_upsert.add_argument("--no-verify", action="store_true", help="Skip post-write +record-get readback verification")
    p_upsert.add_argument("--identity", choices=("user", "bot"))
    p_upsert.set_defaults(func=cmd_upsert_record)

    args = parser.parse_args()
    try:
        result = args.func(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
