"""Prepare and validate chronological Q&A transcripts and interview retrospectives.

Supports:
1. Feishu Web Chinese TXT exports (with '文字记录:' / '文字记录：' separator and MM:SS or HH:MM:SS timestamps)
2. Official lark-cli TXT exports (`lark-cli minutes +detail --transcript`, with optional 'Keywords:' block and HH:MM:SS.mmm timestamps)
3. Headerless TXT exports whose very first line starts with `<speaker> <timestamp>`

Also supports:
- `--speakers` and `--replace` for fast, deterministic speaker mapping and certain-fix pre-replacement
- Header-style invariants (numbered speakers / role speakers / millisecond timestamps) so prose lines with timestamps are preserved with warnings instead of creating phantom speakers
- Unconditional protection against overwriting the source TXT when source and output resolve to the same file
- `--check` to verify chronological turn headings in complete Q&A Markdown (structure & timeline check)
- `--check-review` to validate standalone interview retrospective Markdown structure, unique sequential codes, self-intro-only Q1 exemption, and non-empty subsections
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys


TIMESTAMP = r"(?:\d{1,2}:)?\d{2}:\d{2}(?:\.\d{1,3})?"
MARKDOWN_TIMESTAMP = r"(?:\d{1,2}:)?\d{2}:\d{2}"
MS_TIMESTAMP_RE = re.compile(r"^\d{1,2}:\d{2}:\d{2}\.\d{1,3}$")
TURN_HEADER = re.compile(rf"(?P<speaker>\S[^\r\n]{{0,79}}?)\s+(?P<time>{TIMESTAMP})")
MARKDOWN_TURN = re.compile(rf"^#### (?P<time>{MARKDOWN_TIMESTAMP})(?: (?P<speaker>[^\n]*))?$", re.MULTILINE)

NUMBERED_SPEAKER_RE = re.compile(r"^(?:Speaker\s*\d+|说话人\s*\d+|发言人\s*\d+)$", re.IGNORECASE)
ROLE_SPEAKER_RE = re.compile(
    r"^(?:面试官(?:\s*[A-Za-z0-9]|（[^）]*）|\([^)]*\))?|候选人(?:（[^）]*）|\([^)]*\))?|求职者|应聘者|主持人|HR(?:（[^）]*）|\([^)]*\))?)$",
    re.IGNORECASE,
)
SELF_INTRO_TITLE_RE = re.compile(r"(?:自我介绍|个人介绍|背景介绍|简介|self[- ]?intro)", re.IGNORECASE)
PROSE_PUNCT_RE = re.compile(r"[，。？！；、,.?!;:\"]")
PROSE_END_CHARS = set("是了的着过呢吗吧啊呀哦嘛")
PROSE_START_PREFIXES = (
    "上线时间",
    "开始时间",
    "结束时间",
    "面试时间",
    "约定时间",
    "夜间维护",
    "维护窗口",
    "大概",
    "大约",
    "预计",
    "比如",
    "例如",
    "所以",
    "因为",
    "但是",
    "然后",
    "如果",
    "就是",
    "这个",
    "那个",
    "我们",
    "你们",
    "他们",
)

EDITORIAL_NOTE_RE = re.compile(r"[\[［](?:编者注|会后补核)\s*[：:]")
RESULT_FIELD_RE = re.compile(r"^\s*[-*]\s*\*\*面试结果\*\*|^\s*#{2,4}\s*面试结果", re.MULTILINE)
TIMELINE_LEAK_PATTERNS = (
    re.compile(r"(?<!\d)\d{1,2}:\d{2}:\d{2}(?!\d)"),
    re.compile(r"[\[［(（]\s*\d{2}:\d{2}\s*[\]］)）]"),
    re.compile(r"(?<!\d)\d{2}:\d{2}\s*[-–—~]\s*\d{2}:\d{2}(?!\d)"),
    re.compile(r"^#{1,6}\s+.*(?<!\d)\d{2}:\d{2}(?!\d)", re.MULTILINE),
    re.compile(r"(?:时间线|时间戳|见完整稿|详见)\s*[：:]?\s*\d{2}:\d{2}"),
)
SUBSECTION_LABEL_RE = re.compile(
    r"^\*\*(面试官完整问题|现场回答|答题思路|参考答法|参考答案|我的完整提问|面试官完整回答|内容汇总|参考问法)\*\*\s*$",
    re.MULTILINE,
)


@dataclass
class Turn:
    speaker: str
    time: str
    text: str


def time_seconds(value: str) -> int:
    core = value.split(".", 1)[0]
    seconds = 0
    for unit in core.split(":"):
        seconds = seconds * 60 + int(unit)
    return seconds


def normalize_display_time(value: str) -> str:
    sec = time_seconds(value)
    hours, rem = divmod(sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def load_json_arg(spec: str) -> object:
    if spec.startswith("@"):
        return json.loads(Path(spec[1:]).read_text(encoding="utf-8-sig"))
    return json.loads(spec)


def parse_replacements(data: object) -> list[tuple[str, str]]:
    if isinstance(data, dict):
        items = [(str(k), str(v)) for k, v in data.items() if str(k)]
        return sorted(items, key=lambda pair: len(pair[0]), reverse=True)
    if isinstance(data, list):
        pairs: list[tuple[str, str]] = []
        for item in data:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                src, dst = str(item[0]), str(item[1])
                if src:
                    pairs.append((src, dst))
            elif isinstance(item, dict) and "from" in item and "to" in item:
                src, dst = str(item["from"]), str(item["to"])
                if src:
                    pairs.append((src, dst))
            else:
                raise ValueError("--replace 列表项必须为 [old, new] 或 {\"from\": ..., \"to\": ...}。")
        return pairs
    raise ValueError("--replace 必须为 JSON 对象或替换对列表。")


def apply_transforms(
    turns: list[Turn],
    speaker_map: dict[str, str] | None = None,
    replacements: list[tuple[str, str]] | None = None,
) -> tuple[list[Turn], dict[str, int]]:
    counts: dict[str, int] = {}
    transformed: list[Turn] = []
    for turn in turns:
        speaker = speaker_map.get(turn.speaker, turn.speaker) if speaker_map else turn.speaker
        text = turn.text
        if replacements:
            for src, dst in replacements:
                hits = text.count(src)
                if hits:
                    text = text.replace(src, dst)
                    key = f"{src} -> {dst}"
                    counts[key] = counts.get(key, 0) + hits
        transformed.append(Turn(speaker=speaker, time=turn.time, text=text))
    return transformed, counts


def is_numbered_speaker(speaker: str) -> bool:
    return bool(NUMBERED_SPEAKER_RE.fullmatch(speaker.strip()))


def is_role_speaker(speaker: str) -> bool:
    return bool(ROLE_SPEAKER_RE.fullmatch(speaker.strip()))


def is_known_speaker(speaker: str) -> bool:
    return is_numbered_speaker(speaker) or is_role_speaker(speaker)


def looks_like_prose_not_speaker(speaker: str) -> bool:
    s = speaker.strip()
    if not s:
        return True
    if is_known_speaker(s):
        return False
    if PROSE_PUNCT_RE.search(s):
        return True
    if s[-1] in PROSE_END_CHARS:
        return True
    if any(s.startswith(prefix) for prefix in PROSE_START_PREFIXES):
        return True
    return False


def has_following_body_line(lines: list[str], idx: int) -> bool:
    if idx + 1 >= len(lines):
        return False
    nxt = lines[idx + 1].strip()
    if not nxt:
        return False
    return not bool(TURN_HEADER.fullmatch(nxt))


def paths_point_to_same_file(source: Path, output: Path) -> bool:
    if source.resolve() == output.resolve():
        return True
    if source.exists() and output.exists():
        try:
            return os.path.samefile(source, output)
        except OSError:
            return False
    return False


def parse_export_with_warnings(
    raw: str,
    known_speakers: set[str] | None = None,
) -> tuple[str, list[Turn], list[str]]:
    lines = raw.splitlines()
    warnings: list[str] = []
    explicit_speakers = {s.strip() for s in (known_speakers or set()) if s.strip()}

    marker_idx = next(
        (i for i, line in enumerate(lines) if line.strip() in {"文字记录:", "文字记录：", "Transcript:", "Transcript："}),
        None,
    )

    if marker_idx is not None:
        search_start = marker_idx + 1
        meta_slice = lines[:marker_idx]
    else:
        first_turn = None
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            if i == 0 or not lines[i - 1].strip():
                m = TURN_HEADER.fullmatch(stripped)
                if m:
                    sp = m["speaker"].strip()
                    recognized = (sp in explicit_speakers) or is_known_speaker(sp)
                    if recognized or (not looks_like_prose_not_speaker(sp) and has_following_body_line(lines, i)):
                        first_turn = i
                        break
        if first_turn is None:
            raise ValueError("未找到飞书 TXT 的‘文字记录’段，也未检测到带时间戳的说话人段落。请确认导出格式。")
        search_start = first_turn
        meta_slice = lines[:first_turn]

    # Detect established header style from the first real turn header
    first_header_idx = None
    first_header_match = None
    for i in range(search_start, len(lines)):
        stripped = lines[i].strip()
        if not stripped:
            continue
        m = TURN_HEADER.fullmatch(stripped)
        if m:
            first_header_idx = i
            first_header_match = m
        break

    if first_header_idx is None or first_header_match is None:
        raise ValueError("逐字稿正文开头无法对齐到带时间戳的说话人。")

    first_speaker = first_header_match["speaker"].strip()
    first_ts = first_header_match["time"].strip()
    uses_numbered = is_numbered_speaker(first_speaker)
    uses_role = is_role_speaker(first_speaker)
    uses_ms = bool(MS_TIMESTAMP_RE.fullmatch(first_ts))
    has_blank_sep = any(
        i > first_header_idx and not lines[i - 1].strip() and bool(TURN_HEADER.fullmatch(lines[i].strip()))
        for i in range(first_header_idx + 1, len(lines))
    )

    boundaries: list[tuple[int, re.Match[str]]] = []
    seen_speakers: set[str] = set(explicit_speakers)

    for i in range(first_header_idx, len(lines)):
        stripped = lines[i].strip()
        if not stripped:
            continue
        match = TURN_HEADER.fullmatch(stripped)
        if not match:
            continue

        speaker = match["speaker"].strip()
        ts = match["time"].strip()
        is_first = i == first_header_idx
        preceded_by_blank_or_start = is_first or (not lines[i - 1].strip())
        recognized = (speaker in seen_speakers) or is_known_speaker(speaker)

        if not is_first and speaker not in explicit_speakers:
            # 1. Millisecond CLI transcript invariant: prose timestamps without ms are never turn headers
            if uses_ms and not MS_TIMESTAMP_RE.fullmatch(ts):
                warnings.append(f"第 {i + 1} 行「{stripped}」时间戳格式与文稿不一致，已按正文保留，请人工核对。")
                continue

            # 2. Numbered speaker system (Speaker N / 说话人 N): non-numbered labels are prose unless explicitly declared
            if uses_numbered and not is_numbered_speaker(speaker) and speaker not in seen_speakers:
                warnings.append(f"第 {i + 1} 行「{stripped}」不符合当前文稿的编号说话人格式，已按正文保留，请人工核对。")
                continue

            # 3. Role-labeled speaker system (面试官 / 候选人): unfamiliar non-role labels are prose unless explicitly declared
            if uses_role and not is_role_speaker(speaker) and speaker not in seen_speakers:
                warnings.append(f"第 {i + 1} 行「{stripped}」非当前文稿的角色说话人标签，已按正文保留，请人工核对。")
                continue

            # 4. General prose & structural checks for named-speaker transcripts
            if not recognized and looks_like_prose_not_speaker(speaker):
                warnings.append(f"第 {i + 1} 行「{stripped}」含时间戳但判定为正文而非说话人，已保留原文，请人工核对。")
                continue

            if not recognized and not has_following_body_line(lines, i):
                warnings.append(f"第 {i + 1} 行「{stripped}」无后续正文且非已知说话人，已按正文保留，请人工核对。")
                continue

            if not preceded_by_blank_or_start and not recognized and has_blank_sep:
                warnings.append(f"第 {i + 1} 行「{stripped}」在空行分段文稿中缺少前置空行且非已知说话人，已按正文保留，请人工核对。")
                continue

            if not preceded_by_blank_or_start and not recognized:
                warnings.append(f"第 {i + 1} 行「{stripped}」无前置空行，已按新说话人分段，请人工核对。")

        boundaries.append((i, match))
        seen_speakers.add(speaker)

    if not boundaries:
        raise ValueError("逐字稿正文开头无法对齐到带时间戳的说话人。")

    turns = []
    previous = -1
    for pos, (line_idx, match) in enumerate(boundaries):
        end = boundaries[pos + 1][0] if pos + 1 < len(boundaries) else len(lines)
        raw_stamp = match["time"]
        seconds = time_seconds(raw_stamp)
        if seconds < previous:
            raise ValueError(f"第 {line_idx + 1} 行时间早于前一段。请检查原稿。")
        turns.append(
            Turn(
                speaker=match["speaker"].strip(),
                time=normalize_display_time(raw_stamp),
                text="\n".join(lines[line_idx + 1:end]).strip(),
            )
        )
        previous = seconds

    metadata = next((line.strip() for line in meta_slice if line.strip()), "")
    return metadata, turns, warnings


def parse_export(raw: str, known_speakers: set[str] | None = None) -> tuple[str, list[Turn]]:
    metadata, turns, _ = parse_export_with_warnings(raw, known_speakers=known_speakers)
    return metadata, turns


def markdown_draft(title: str, metadata: str, turns: list[Turn], meta_note: str = "") -> str:
    sections = [f"# {title}"]
    if metadata:
        meta_line = f"飞书妙记录音信息：{metadata}"
        if meta_note:
            meta_line = f"{meta_line}（{meta_note}）"
        sections.append(meta_line)
    elif meta_note:
        sections.append(f"飞书妙记录音信息：{meta_note}")
    sections.append("## 完整问答")
    for turn in turns:
        sections.append(f"#### {turn.time} {turn.speaker}")
        sections.append(turn.text or "［原转写无正文］")
    return "\n\n".join(sections) + "\n"


def check_timeline(markdown: str, turns: list[Turn]) -> None:
    if EDITORIAL_NOTE_RE.search(markdown):
        raise ValueError("完整问答稿正文中不应包含「编者注」或「会后补核」标记（请留待独立复盘中说明）。")

    headings = list(MARKDOWN_TURN.finditer(markdown))
    if len(headings) != len(turns):
        raise ValueError(f"发言段数量不匹配：逐字稿 {len(turns)} 段，Markdown {len(headings)} 个发言标题。")
    for i, (heading, turn) in enumerate(zip(headings, turns)):
        if time_seconds(heading["time"]) != time_seconds(turn.time):
            raise ValueError(f"第 {i + 1} 段时间不对应原稿（应为 {turn.time}，实际为 {heading['time']}）。")
        if not any(char.isalpha() for char in (heading["speaker"] or "")):
            raise ValueError(f"第 {i + 1} 段缺少说话人标记。")
        end = headings[i + 1].start() if i + 1 < len(headings) else len(markdown)
        body = markdown[heading.end():end].splitlines()
        if not any(line.strip() and not line.lstrip().startswith("#") for line in body):
            raise ValueError(f"第 {i + 1} 段缺少正文或缺失说明。")


def extract_subsection_bodies(block: str) -> dict[str, str]:
    matches = list(SUBSECTION_LABEL_RE.finditer(block))
    bodies: dict[str, str] = {}
    for idx, match in enumerate(matches):
        label = match.group(1)
        if label in bodies:
            raise ValueError(f"单题内出现重复小段标题：**{label}**。")
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(block)
        bodies[label] = block[match.end():end].strip()
    return bodies


def check_review(markdown: str) -> tuple[int, int]:
    h2_matches = list(re.finditer(r"^## (.+)$", markdown, re.MULTILINE))
    expected_h2 = ["1 面试信息与岗位", "2 面试官问题清单", "3 逐题作答与分析", "4 整体复盘"]
    actual_h2 = [m.group(1).strip() for m in h2_matches]
    if actual_h2 != expected_h2:
        raise ValueError(f"复盘二级标题不匹配：期望 {expected_h2}，实际 {actual_h2}。")

    sections = {}
    for idx, match in enumerate(h2_matches):
        end = h2_matches[idx + 1].start() if idx + 1 < len(h2_matches) else len(markdown)
        sections[match.group(1).strip()] = markdown[match.end():end]

    sec1 = sections["1 面试信息与岗位"]
    sec2 = sections["2 面试官问题清单"]
    sec3 = sections["3 逐题作答与分析"]
    sec4 = sections["4 整体复盘"]

    if RESULT_FIELD_RE.search(sec1):
        raise ValueError("第 1 节「面试信息与岗位」不应包含「面试结果」字段。")

    if re.search(r"\]\(#[^)]+\)", sec2 + sec3):
        raise ValueError("第 2/3 节不应包含题目跳转链接。")

    body_2_to_4 = sec2 + sec3 + sec4
    for pattern in TIMELINE_LEAK_PATTERNS:
        hit = pattern.search(body_2_to_4)
        if hit:
            raise ValueError(f"第 2–4 节正文中不应出现时间线标记：{hit.group(0)!r}。")

    list_items = re.findall(r"^-\s+\*\*([QR]\d+)\*\*[：:]\s*(.+)$", sec2, re.MULTILINE)
    if not list_items:
        raise ValueError("第 2 节未解析到 `- **Q1**：…` / `- **R1**：…` 格式的问题清单。")

    h3_matches = list(re.finditer(r"^### ([QR]\d+)\s+(.+)$", sec3, re.MULTILINE))
    h3_items = [(m.group(1), m.group(2).strip()) for m in h3_matches]

    if len(list_items) != len(h3_items):
        raise ValueError(f"问题清单与逐题分析数量不一致：清单 {len(list_items)} 题，分析 {len(h3_items)} 题。")

    seen_codes: set[str] = set()
    q_nums: list[int] = []
    r_nums: list[int] = []
    for (k1, t1), (k2, t2) in zip(list_items, h3_items):
        if k1 != k2 or t1.strip() != t2.strip():
            raise ValueError(f"清单与逐题标题不一致：清单 [{k1} {t1}] vs 分析 [{k2} {t2}]。")
        if k1 in seen_codes:
            raise ValueError(f"存在重复题号：{k1}。")
        seen_codes.add(k1)
        if k1.startswith("Q"):
            q_nums.append(int(k1[1:]))
        else:
            r_nums.append(int(k1[1:]))

    if q_nums != list(range(1, len(q_nums) + 1)):
        raise ValueError(f"面试官问题编号应从 Q1 起连续递增，实际为：{[f'Q{n}' for n in q_nums]}。")
    if r_nums and r_nums != list(range(1, len(r_nums) + 1)):
        raise ValueError(f"候选人反问编号应从 R1 起连续递增，实际为：{[f'R{n}' for n in r_nums]}。")

    q_count = 0
    r_count = 0
    for idx, match in enumerate(h3_matches):
        code = match.group(1)
        title = match.group(2).strip()
        end = h3_matches[idx + 1].start() if idx + 1 < len(h3_matches) else len(sec3)
        block = sec3[match.end():end]
        bodies = extract_subsection_bodies(block)

        if code.startswith("Q"):
            q_count += 1
            for req in ("面试官完整问题", "现场回答"):
                if req not in bodies:
                    raise ValueError(f"{code} 缺少必需小段：**{req}**。")
                if not bodies[req]:
                    raise ValueError(f"{code} 小段 **{req}** 正文为空。")
            is_self_intro = (code == "Q1") and bool(SELF_INTRO_TITLE_RE.search(title))
            if not is_self_intro:
                if "答题思路" not in bodies:
                    raise ValueError(f"{code} 缺少必需小段：**答题思路**。")
                if not bodies["答题思路"]:
                    raise ValueError(f"{code} 小段 **答题思路** 正文为空。")
                ref_key = "参考答法" if "参考答法" in bodies else ("参考答案" if "参考答案" in bodies else None)
                if not ref_key:
                    raise ValueError(f"{code} 缺少必需小段：**参考答法**。")
                if not bodies[ref_key]:
                    raise ValueError(f"{code} 小段 **{ref_key}** 正文为空。")
        else:
            r_count += 1
            for req in ("我的完整提问", "面试官完整回答", "内容汇总", "参考问法"):
                if req not in bodies:
                    raise ValueError(f"{code} 缺少必需小段：**{req}**。")
                if not bodies[req]:
                    raise ValueError(f"{code} 小段 **{req}** 正文为空。")

    for req_h3 in ("### 面试官主要关注方向", "### 候选人整体表现", "### 后续优化建议"):
        if req_h3 not in sec4:
            raise ValueError(f"第 4 节「整体复盘」缺少必需子标题：{req_h3}。")

    for req_dim in ("**知识和实践**", "**表达**", "**个人经历和开放题**", "**优先练习**"):
        if req_dim not in sec4:
            raise ValueError(f"第 4 节「整体复盘」缺少必需复盘维度：{req_dim}。")

    return q_count, r_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, help="Feishu Minutes TXT export (web or lark-cli)")
    parser.add_argument("output", nargs="?", type=Path, help="Chronological Markdown")
    parser.add_argument("--title", help="Title for a new draft")
    parser.add_argument("--meta-note", default="", help="Optional note appended in parentheses to metadata line")
    parser.add_argument("--speakers", help="JSON object or @file mapping raw speaker names to roles")
    parser.add_argument("--replace", help="JSON object/list or @file of deterministic text replacements")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite output Markdown if it already exists")
    parser.add_argument("--check", action="store_true", help="Check chronological turn headings in an existing draft")
    parser.add_argument("--check-review", type=Path, help="Validate a standalone interview retrospective Markdown")
    args = parser.parse_args()

    try:
        if args.check_review:
            q_count, r_count = check_review(args.check_review.read_text(encoding="utf-8-sig"))
            print(f"结构校验通过（独立复盘）：共 {q_count} 道面试官问题 + {r_count} 道候选人反问。")
            return

        if not args.source or not args.output:
            parser.error("生成或核对完整问答稿时必须提供 source 和 output 路径，或使用 --check-review <复盘.md>。")

        speaker_map = None
        if args.speakers:
            raw_sp = load_json_arg(args.speakers)
            if not isinstance(raw_sp, dict):
                raise ValueError("--speakers 必须为 JSON 对象。")
            speaker_map = {str(k): str(v) for k, v in raw_sp.items()}

        known_speakers = set(speaker_map.keys()) if speaker_map else None
        metadata, turns, warnings = parse_export_with_warnings(
            args.source.read_text(encoding="utf-8-sig"),
            known_speakers=known_speakers,
        )
        if args.check:
            check_timeline(args.output.read_text(encoding="utf-8-sig"), turns)
        else:
            if paths_point_to_same_file(args.source, args.output):
                raise ValueError("输入逐字稿与输出 Markdown 不能指向同一个文件，已拒绝覆盖原稿。")

            replacements = None
            if args.replace:
                replacements = parse_replacements(load_json_arg(args.replace))

            transformed, counts = apply_transforms(turns, speaker_map, replacements)
            title = args.title or args.output.stem
            mode = "w" if args.overwrite else "x"
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open(mode, encoding="utf-8") as target:
                target.write(markdown_draft(title, metadata, transformed, meta_note=args.meta_note))

            if counts:
                summary = "；".join(f"{rule}（{cnt} 处）" for rule, cnt in counts.items())
                print(f"已应用确定替换：{summary}")

        for warn in warnings:
            print(f"[核对提示] {warn}", file=sys.stderr)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(1, f"{error}\n")

    operation = "结构校验通过（完整问答稿）" if args.check else "已生成待校订稿"
    print(f"{operation}，{len(turns)} 段。")


if __name__ == "__main__":
    main()
