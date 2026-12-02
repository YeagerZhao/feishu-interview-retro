import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import feishu_helper as fh
import prepare_transcript as pt


SAMPLE_WEB_TXT = """2026年3月18日 14:00
文字记录:
面试官（架构组-后端研发平台） 00:05
你好，请先做一下自我介绍。

候选人 01:02:15
您好，这是超过一小时后的段落测试。
"""

ADJACENT_NO_BLANK_TXT = """2026年3月18日 14:00
文字记录:
面试官 00:05
请先做自我介绍。
候选人 00:12
您好，我叫林明。
"""

HEADERLESS_FIRST_LINE_TXT = """Speaker 1 00:05
第一段开场提问。

Speaker 2 00:12
第二段候选人回答。
"""

PROSE_TIMESTAMP_TXT = """2026年3月18日 14:00
文字记录:
面试官 00:05
请说明系统发布窗口。
上线时间是 00:10

候选人 00:15
好的，我们通常在夜间低峰发布。
"""

CHINESE_NAME_HEADERLESS_TXT = """李达 00:01
你好，请问可以开始吗？

王芳 00:05
可以，请讲。
"""

STANDALONE_PROSE_WINDOW_TXT = """2026年3月18日 14:00
文字记录:
面试官 00:05
请介绍发布计划。

夜间维护窗口 00:10

候选人 00:15
好的。
"""

VALID_REVIEW_MD = """# 星辰科技-AI应用开发工程师（技术二面）-2026-03-18-面试复盘

## 1 面试信息与岗位

- **公司**：星辰科技
- **部门**：AI 平台部
- **岗位**：AI应用开发工程师
- **面试轮次**：技术二面
- **约定时间**：2026-03-18 14:00
- **录音开始时间**：2026-03-18 14:00:00（12 分 30 秒）
- **场次核对说明**：时间与岗位一致（本说明不记录面试结果）。

### 完整 JD（来源：用户提供）

**【岗位职责】**
1. 负责企业级 RAG 与 Agent 应用研发。

## 2 面试官问题清单

- **Q1**：简单自我介绍
- **Q2**：文档问答项目中检索与重排如何配合
- **R1**：团队在 Agent 落地上的主要业务方向

## 3 逐题作答与分析

### Q1 简单自我介绍

**面试官完整问题**
请先做一个简单的自我介绍。

**现场回答**
您好，我叫林明，目前在读计算机硕士，主要研究大模型应用与 RAG 工程。

### Q2 文档问答项目中检索与重排如何配合

**面试官完整问题**
你在简历里提到了文档问答项目，能讲一下检索和重排是怎么配合的吗？另外每天 09:30 的离线索引任务怎么更新？

**现场回答**
我们采用 BM25 和向量双路召回，用 RRF 融合，最后根据业务阈值做重排截断。

**答题思路**
- **考察意图**：考察 RAG 召回与精排的工程协同。
- **回答结构**：先讲双路互补，再讲融合与阈值截断。
- **避坑提醒**：避免只提模型名不讲过滤与评估。

**参考答法**
我的文档问答系统采用双路召回加精排截断的两阶段方案。

在线检索先做 BM25 与向量双路召回并用 RRF 融合，再通过重排模型打分并结合阈值过滤低相关片段。

### R1 团队在 Agent 落地上的主要业务方向

**我的完整提问**
想了解一下团队目前在 Agent 落地上的主要业务方向。

**面试官完整回答**
目前主要聚焦企业内部知识助手与自动化运维场景。

**内容汇总**
- **核心场景**：企业知识助手与自动化运维。

**参考问法**
- **（备选追问）**：「这些场景目前处于原型验证还是规模化上线阶段？」

## 4 整体复盘

### 面试官主要关注方向

1. **RAG 检索与重排闭环（Q2）**：重点关注双路召回与精排阈值。

### 候选人整体表现

- **表现较好的部分**：结构清晰（Q1、Q2）。
- **明显失分或未讲透的部分**：未补充离线评估指标（Q2）。

### 后续优化建议

- **知识和实践**：补充 Hit/Recall/MRR/nDCG 指标体系。
- **表达**：回答可补充具体例子。
- **个人经历和开放题**：反问可进一步追问项目阶段（R1）。
- **优先练习**：
  1. **RAG 评估闭环演练（对应 Q2）**：60 秒内讲清在线过滤与离线金标评测。
"""


class TestPrepareTranscript(unittest.TestCase):
    def test_parse_cli_sample_and_check_timeline(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample_transcript_cli.txt"
        metadata, turns = pt.parse_export(sample.read_text(encoding="utf-8"))
        self.assertIn("2026-03-18", metadata)
        self.assertEqual(len(turns), 6)
        self.assertEqual(turns[0].time, "00:05")
        draft = pt.markdown_draft("示例-完整问答稿", metadata, turns)
        pt.check_timeline(draft, turns)

    def test_parse_web_chinese_and_long_speaker(self) -> None:
        metadata, turns = pt.parse_export(SAMPLE_WEB_TXT)
        self.assertEqual(metadata, "2026年3月18日 14:00")
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[1].time, "01:02:15")
        draft = pt.markdown_draft("示例", metadata, turns)
        pt.check_timeline(draft, turns)

    def test_parse_adjacent_turns_without_blank_line(self) -> None:
        metadata, turns = pt.parse_export(ADJACENT_NO_BLANK_TXT)
        self.assertEqual(metadata, "2026年3月18日 14:00")
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].speaker, "面试官")
        self.assertEqual(turns[0].text, "请先做自我介绍。")
        self.assertEqual(turns[1].speaker, "候选人")
        self.assertEqual(turns[1].text, "您好，我叫林明。")
        draft = pt.markdown_draft("示例", metadata, turns)
        pt.check_timeline(draft, turns)

    def test_parse_headerless_first_line_speaker(self) -> None:
        metadata, turns, warnings = pt.parse_export_with_warnings(HEADERLESS_FIRST_LINE_TXT)
        self.assertEqual(metadata, "")
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].speaker, "Speaker 1")
        self.assertEqual(turns[0].text, "第一段开场提问。")
        self.assertEqual(turns[1].speaker, "Speaker 2")
        self.assertEqual(turns[1].text, "第二段候选人回答。")
        self.assertEqual(warnings, [])
        draft = pt.markdown_draft("示例", metadata, turns)
        pt.check_timeline(draft, turns)

    def test_parse_prose_timestamp_not_misclassified_as_speaker(self) -> None:
        metadata, turns, warnings = pt.parse_export_with_warnings(PROSE_TIMESTAMP_TXT)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].speaker, "面试官")
        self.assertIn("上线时间是 00:10", turns[0].text)
        self.assertEqual(turns[1].speaker, "候选人")
        self.assertTrue(any("上线时间是 00:10" in w for w in warnings))
        draft = pt.markdown_draft("示例", metadata, turns)
        pt.check_timeline(draft, turns)

    def test_parse_headerless_chinese_name_ending_with_da(self) -> None:
        metadata, turns, warnings = pt.parse_export_with_warnings(CHINESE_NAME_HEADERLESS_TXT)
        self.assertEqual(metadata, "")
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].speaker, "李达")
        self.assertEqual(turns[0].text, "你好，请问可以开始吗？")
        self.assertEqual(turns[1].speaker, "王芳")
        self.assertEqual(turns[1].text, "可以，请讲。")
        self.assertEqual(warnings, [])

    def test_parse_standalone_prose_line_with_timestamp_not_speaker(self) -> None:
        metadata, turns, warnings = pt.parse_export_with_warnings(STANDALONE_PROSE_WINDOW_TXT)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].speaker, "面试官")
        self.assertIn("夜间维护窗口 00:10", turns[0].text)
        self.assertEqual(turns[1].speaker, "候选人")
        self.assertTrue(any("夜间维护窗口 00:10" in w for w in warnings))

    def test_same_source_and_output_rejected_even_with_overwrite(self) -> None:
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "raw.txt"
            original = "2026年3月18日 14:00\n文字记录:\n面试官 00:05\n你好。\n"
            p.write_text(original, encoding="utf-8")
            script = Path(__file__).resolve().parents[1] / "scripts" / "prepare_transcript.py"
            res = subprocess.run(
                [sys.executable, "-B", str(script), str(p), str(p), "--overwrite"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertEqual(p.read_text(encoding="utf-8"), original)

    def test_check_review_rejects_technical_q1_without_analysis(self) -> None:
        bad = VALID_REVIEW_MD.replace("- **Q1**：简单自我介绍", "- **Q1**：Redis 持久化机制 RDB 和 AOF 区别").replace(
            "### Q1 简单自我介绍", "### Q1 Redis 持久化机制 RDB 和 AOF 区别"
        )
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_rollback_window_line_not_promoted_in_cli_or_role_transcripts(self) -> None:
        cli_with_rollback = (
            "2026-03-18 14:00:00 CST|12min 30s\n\n"
            "Speaker 1 00:00:05.120\n请说明变更方案。\n\n回滚窗口 00:10\n如遇异常立刻切换。\n\n"
            "Speaker 2 00:00:20.000\n明白。\n"
        )
        _, turns1, warns1 = pt.parse_export_with_warnings(cli_with_rollback)
        self.assertEqual(len(turns1), 2)
        self.assertIn("回滚窗口 00:10", turns1[0].text)
        self.assertTrue(any("回滚窗口 00:10" in w for w in warns1))

        role_with_rollback = (
            "2026年3月18日 14:00\n文字记录:\n"
            "面试官 00:05\n请说明变更方案。\n\n回滚窗口 00:10\n如遇异常立刻切换。\n\n"
            "候选人 00:20\n明白。\n"
        )
        _, turns2, warns2 = pt.parse_export_with_warnings(role_with_rollback)
        self.assertEqual(len(turns2), 2)
        self.assertIn("回滚窗口 00:10", turns2[0].text)
        self.assertTrue(any("回滚窗口 00:10" in w for w in warns2))

    def test_bundled_sample_qa_and_review_pass_checks(self) -> None:
        ex_dir = Path(__file__).resolve().parents[1] / "examples"
        _, turns = pt.parse_export((ex_dir / "sample_transcript_cli.txt").read_text(encoding="utf-8"))
        pt.check_timeline((ex_dir / "sample_qa.md").read_text(encoding="utf-8"), turns)
        q_count, r_count = pt.check_review((ex_dir / "sample_review.md").read_text(encoding="utf-8"))
        self.assertEqual((q_count, r_count), (2, 1))

    def test_reject_editorial_note_in_complete_qa(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample_transcript_cli.txt"
        metadata, turns = pt.parse_export(sample.read_text(encoding="utf-8"))
        draft = pt.markdown_draft("示例", metadata, turns) + "\n[编者注：不应出现在完整稿]\n"
        with self.assertRaises(ValueError):
            pt.check_timeline(draft, turns)

    def test_check_review_valid_and_allows_business_clock_time(self) -> None:
        q_count, r_count = pt.check_review(VALID_REVIEW_MD)
        self.assertEqual((q_count, r_count), (2, 1))

    def test_check_review_rejects_result_field(self) -> None:
        bad = VALID_REVIEW_MD.replace(
            "- **面试轮次**：技术二面",
            "- **面试轮次**：技术二面\n- **面试结果**：通过",
        )
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_check_review_rejects_timeline_leak(self) -> None:
        for leak in ("[02:10]", "00:02:10", "02:10-03:00", "时间戳：02:10"):
            bad = VALID_REVIEW_MD.replace("采用双路召回", f"采用双路召回 {leak}")
            with self.assertRaises(ValueError):
                pt.check_review(bad)

    def test_check_review_rejects_duplicate_question_code(self) -> None:
        bad = VALID_REVIEW_MD.replace("- **Q2**：", "- **Q1**：").replace("### Q2 ", "### Q1 ")
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_check_review_rejects_empty_required_subsection(self) -> None:
        bad = VALID_REVIEW_MD.replace(
            "**现场回答**\n我们采用 BM25 和向量双路召回，用 RRF 融合，最后根据业务阈值做重排截断。",
            "**现场回答**\n",
        )
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_check_review_rejects_missing_reference_question_in_r(self) -> None:
        bad = VALID_REVIEW_MD.replace("**参考问法**", "**补充说明**")
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_check_review_rejects_missing_section4_dimension(self) -> None:
        bad = VALID_REVIEW_MD.replace("**优先练习**", "**后续计划**")
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_check_review_rejects_missing_followup_heading(self) -> None:
        bad = VALID_REVIEW_MD.replace("### 后续优化建议", "---")
        with self.assertRaises(ValueError):
            pt.check_review(bad)

    def test_speaker_mapping_and_deterministic_replacements(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples" / "sample_transcript_cli.txt"
        metadata, turns = pt.parse_export(sample.read_text(encoding="utf-8"))
        speaker_map = {"Speaker 1": "面试官", "Speaker 2": "候选人"}
        repls = pt.parse_replacements({"Agent": "智能体", "RAG": "检索增强生成"})
        transformed, counts = pt.apply_transforms(turns, speaker_map, repls)
        self.assertEqual(transformed[0].speaker, "面试官")
        self.assertEqual(transformed[1].speaker, "候选人")
        self.assertTrue(counts)
        draft = pt.markdown_draft("示例", metadata, transformed, meta_note="测试来源")
        self.assertIn("（测试来源）", draft)
        pt.check_timeline(draft, turns)


class TestFeishuHelper(unittest.TestCase):
    def test_extract_minute_token_and_filter_records(self) -> None:
        url = "https://example.feishu.cn/minutes/obcn00000000000000000000?from=list_page"
        self.assertEqual(fh.extract_minute_token(url), "obcn00000000000000000000")
        fake_res = {
            "data": {
                "fields": ["公司", "职位"],
                "data": [["星辰科技", "AI Agent开发"], ["其他公司", "后端"]],
                "record_id_list": ["rec1", "rec2"],
            }
        }
        matched = fh.filter_table_records(fake_res, ["星辰科技"])
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["record_id"], "rec1")

    def test_build_lark_cmd_prepends_profile(self) -> None:
        with mock.patch.object(fh, "find_lark_cli", return_value="lark-cli"):
            cmd = fh.build_lark_cmd(["base", "+record-list"], profile="interview-retro")
            self.assertEqual(cmd, ["lark-cli", "--profile", "interview-retro", "base", "+record-list"])
            cmd_default = fh.build_lark_cmd(["base", "+record-list"], profile=None)
            self.assertEqual(cmd_default, ["lark-cli", "base", "+record-list"])

    def test_write_operation_never_auto_retries_on_eof(self) -> None:
        fake_proc = mock.Mock(returncode=1, stdout="", stderr="unexpected EOF")
        with mock.patch.object(fh, "find_lark_cli", return_value="lark-cli"), mock.patch.object(
            fh.subprocess, "run", return_value=fake_proc
        ) as run_mock:
            with self.assertRaises(RuntimeError) as ctx:
                fh.run_lark_json(["docs", "+create"], retries=2, is_write=True)
            self.assertEqual(run_mock.call_count, 1)
            self.assertIn("禁止自动重试" if "禁止" in str(ctx.exception) else "禁用自动重试", str(ctx.exception))

    def test_fetch_minute_rejects_missing_or_empty_transcript_and_protects_existing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            empty_file = tmp_dir / "empty.txt"
            empty_file.write_text("   \n", encoding="utf-8")
            valid_file = tmp_dir / "valid.txt"
            valid_file.write_text("2026-03-18 14:00:00 CST|1min\n\nSpeaker 1 00:00:01.000\n你好\n", encoding="utf-8")
            existing_dst = tmp_dir / "原始逐字稿.txt"
            existing_dst.write_text("原稿已存在", encoding="utf-8")

            # Missing transcript_file
            with mock.patch.object(fh, "run_lark_json", return_value={"data": {"minutes": [{"artifacts": {}}]}}):
                ns = argparse.Namespace(
                    minute="obcn00000000000000000000",
                    config=None,
                    profile=None,
                    out_dir=str(tmp_dir),
                    copy_to=None,
                    overwrite_copy=False,
                    identity="user",
                )
                with self.assertRaises(RuntimeError):
                    fh.cmd_fetch_minute(ns)

            # Empty transcript_file
            with mock.patch.object(
                fh,
                "run_lark_json",
                return_value={"data": {"minutes": [{"artifacts": {"transcript_file": str(empty_file)}}]}},
            ):
                with self.assertRaises(RuntimeError):
                    fh.cmd_fetch_minute(ns)

            # Existing destination rejected without --overwrite-copy
            with mock.patch.object(
                fh,
                "run_lark_json",
                return_value={"data": {"minutes": [{"artifacts": {"transcript_file": str(valid_file)}}]}},
            ):
                ns_copy = argparse.Namespace(
                    minute="obcn00000000000000000000",
                    config=None,
                    profile=None,
                    out_dir=str(tmp_dir),
                    copy_to=str(existing_dst),
                    overwrite_copy=False,
                    identity="user",
                )
                with self.assertRaises(FileExistsError):
                    fh.cmd_fetch_minute(ns_copy)

    def test_search_base_paginates_all_pages(self) -> None:
        page1 = {
            "ok": True,
            "data": {
                "fields": ["公司", "职位"],
                "data": [["甲公司", "后端"], ["乙公司", "前端"]],
                "record_id_list": ["rec1", "rec2"],
                "has_more": True,
                "next_offset": 2,
            },
        }
        page2 = {
            "ok": True,
            "data": {
                "fields": ["公司", "职位"],
                "data": [["星辰科技", "AI开发"]],
                "record_id_list": ["rec3"],
                "has_more": False,
            },
        }
        with mock.patch.object(fh, "run_lark_json", side_effect=[page1, page2]) as mock_run:
            matches, scanned, pages = fh.fetch_all_matching_records(
                base_token="bas_test",
                table_id="tbl_test",
                identity="user",
                keywords=["星辰科技"],
                page_size=2,
                profile="interview-retro",
            )
            self.assertEqual(mock_run.call_count, 2)
            self.assertEqual(pages, 2)
            self.assertEqual(scanned, 3)
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0]["record_id"], "rec3")

    def test_upsert_requires_record_id_and_enforces_field_allowlist(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / ".interview-retro-feishu.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "tier": "L2b",
                        "identity": "user",
                        "profile": "interview-retro",
                        "app_id": "cli_expected_app",
                        "user_open_id": "ou_expected_user",
                        "base_token": "bas_locked",
                        "table_id": "tbl_locked",
                        "field_map": {"qa_doc": "完整问答稿", "review_doc": "面试复盘", "status": "投递状态"},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            whoami_ok = {"appId": "cli_expected_app", "onBehalfOf": {"openId": "ou_expected_user"}}

            # Missing record_id without --allow-create -> rejected
            ns_no_id = argparse.Namespace(
                config=str(cfg_path),
                profile=None,
                record_id=None,
                fields='{"完整问答稿":"https://example.feishu.cn/docx/abc"}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=False,
                identity=None,
            )
            with mock.patch.object(fh, "run_lark_json", return_value=whoami_ok):
                with self.assertRaises(ValueError):
                    fh.cmd_upsert_record(ns_no_id)

            # Disallowed field by default -> rejected
            ns_bad_field = argparse.Namespace(
                config=str(cfg_path),
                profile=None,
                record_id="rec123",
                fields='{"投递状态":["面试"]}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=False,
                identity=None,
            )
            with mock.patch.object(fh, "run_lark_json", return_value=whoami_ok):
                with self.assertRaises(ValueError):
                    fh.cmd_upsert_record(ns_bad_field)

            # Valid review-doc link fields with record_id -> verifies whoami, writes with retries=0, then readback verifies
            ns_ok = argparse.Namespace(
                config=str(cfg_path),
                profile=None,
                record_id="rec123",
                fields='{"完整问答稿":"https://example.feishu.cn/docx/a","面试复盘":"https://example.feishu.cn/docx/b"}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=False,
                identity=None,
            )
            readback_ok = {
                "ok": True,
                "data": {
                    "fields": ["完整问答稿", "面试复盘"],
                    "data": [["https://example.feishu.cn/docx/a", "https://example.feishu.cn/docx/b"]],
                    "record_id_list": ["rec123"],
                },
            }
            with mock.patch.object(fh, "run_lark_json", side_effect=[whoami_ok, {"ok": True}, readback_ok]) as mock_run:
                res = fh.cmd_upsert_record(ns_ok)
                self.assertTrue(res["result"]["ok"])
                self.assertTrue(res["readback"]["verified"])
                self.assertEqual(mock_run.call_count, 3)
                # Second call is the actual upsert write
                _, write_kwargs = mock_run.call_args_list[1]
                self.assertEqual(write_kwargs["profile"], "interview-retro")
                self.assertTrue(write_kwargs["is_write"])
                self.assertEqual(write_kwargs["retries"], 0)

    def test_fetch_minute_accepts_identity_only_config(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            cfg_path = tmp_dir / "identity_only.json"
            cfg_path.write_text(json.dumps({"profile": "interview-retro", "identity": "user"}), encoding="utf-8")
            valid_file = tmp_dir / "valid.txt"
            valid_file.write_text("2026-03-18 14:00:00 CST|1min\n\nSpeaker 1 00:00:01.000\n你好\n", encoding="utf-8")
            with mock.patch.object(
                fh,
                "run_lark_json",
                return_value={"data": {"minutes": [{"artifacts": {"transcript_file": str(valid_file)}}]}},
            ) as mock_run:
                ns = argparse.Namespace(
                    minute="obcn00000000000000000000",
                    config=str(cfg_path),
                    profile=None,
                    out_dir=str(tmp_dir),
                    copy_to=None,
                    overwrite_copy=False,
                    identity=None,
                )
                out = fh.cmd_fetch_minute(ns)
                self.assertEqual(out["profile"], "interview-retro")
                _, kwargs = mock_run.call_args
                self.assertEqual(kwargs["profile"], "interview-retro")

    def test_write_rejects_conflicting_profile_identity_and_app_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_dir = Path(td)
            cfg_path = tmp_dir / ".interview-retro-feishu.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "tier": "L2b",
                        "identity": "user",
                        "profile": "interview-retro",
                        "app_id": "cli_expected_app",
                        "user_open_id": "ou_expected_user",
                        "base_token": "bas_locked",
                        "table_id": "tbl_locked",
                        "field_map": {"qa_doc": "完整问答稿", "review_doc": "面试复盘"},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            # Incomplete config missing profile/app_id/user_open_id -> rejected
            incomplete_cfg = tmp_dir / "incomplete.json"
            incomplete_cfg.write_text(json.dumps({"base_token": "bas_locked", "table_id": "tbl_locked"}), encoding="utf-8")
            ns_incomplete = argparse.Namespace(
                config=str(incomplete_cfg),
                profile=None,
                record_id="rec123",
                fields='{"完整问答稿":"https://example.feishu.cn/docx/a"}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=True,
                identity=None,
            )
            with self.assertRaises(ValueError):
                fh.cmd_upsert_record(ns_incomplete)

            # Conflicting profile -> rejected
            ns_bad_prof = argparse.Namespace(
                config=str(cfg_path),
                profile="other-profile",
                record_id="rec123",
                fields='{"完整问答稿":"https://example.feishu.cn/docx/a"}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=True,
                identity=None,
            )
            with self.assertRaises(ValueError):
                fh.cmd_upsert_record(ns_bad_prof)

            # Conflicting identity -> rejected
            ns_bad_id = argparse.Namespace(
                config=str(cfg_path),
                profile=None,
                record_id="rec123",
                fields='{"完整问答稿":"https://example.feishu.cn/docx/a"}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=True,
                identity="bot",
            )
            with self.assertRaises(ValueError):
                fh.cmd_upsert_record(ns_bad_id)

            # Mismatched app_id from whoami -> rejected
            ns_ok_args = argparse.Namespace(
                config=str(cfg_path),
                profile=None,
                record_id="rec123",
                fields='{"完整问答稿":"https://example.feishu.cn/docx/a"}',
                allow_create=False,
                allow_mapped_fields=False,
                allow_any_field=False,
                no_verify=True,
                identity=None,
            )
            with mock.patch.object(fh, "run_lark_json", return_value={"appId": "cli_wrong_app"}):
                with self.assertRaises(RuntimeError):
                    fh.cmd_upsert_record(ns_ok_args)

            # Same app_id but switched user openId -> rejected
            with mock.patch.object(
                fh,
                "run_lark_json",
                return_value={"appId": "cli_expected_app", "onBehalfOf": {"openId": "ou_other_user"}},
            ):
                with self.assertRaises(RuntimeError):
                    fh.cmd_upsert_record(ns_ok_args)

    def test_workspace_temp_json_and_split_bot_doc_permission(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            tmp = fh.write_temp_json({"k": "v"}, base_dir=ws)
            self.assertEqual(tmp.parent.name, fh.WORKSPACE_TMP_DIRNAME)
            self.assertEqual(tmp.parent.parent.resolve(), ws.resolve())
            fh.cleanup_temp_file(tmp)
            self.assertFalse(tmp.exists())

            # Strategy B: read_identity=user, write_identity=bot; Bot doc without confirmed user grant warns / fails when required
            cfg_path = ws / ".interview-retro-feishu.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "tier": "L2b",
                        "read_identity": "user",
                        "write_identity": "bot",
                        "profile": "interview-retro",
                        "app_id": "cli_bot_app",
                        "base_token": "bas_locked",
                        "table_id": "tbl_locked",
                    }
                ),
                encoding="utf-8",
            )
            md = ws / "review.md"
            md.write_text("# 复盘\n", encoding="utf-8")
            ns_doc = argparse.Namespace(
                config=str(cfg_path),
                title="复盘",
                file=str(md),
                profile=None,
                identity=None,
                require_user_access=True,
            )
            with mock.patch.object(
                fh,
                "run_lark_json",
                side_effect=[{"appId": "cli_bot_app"}, {"ok": True, "data": {"document": {"url": "https://example.feishu.cn/docx/x"}}}],
            ):
                with self.assertRaises(RuntimeError):
                    fh.cmd_create_doc(ns_doc)

    def test_bot_permission_grant_status_granted_and_failed(self) -> None:
        granted = {"ok": True, "data": {"permission_grant": {"status": "granted"}}}
        res_ok = fh.inspect_bot_doc_permission(granted, "bot")
        self.assertTrue(res_ok["user_access_verified"])
        self.assertEqual(res_ok["status"], "granted")

        failed = {"ok": True, "data": {"permission_grant": {"status": "failed"}}}
        res_fail = fh.inspect_bot_doc_permission(failed, "bot")
        self.assertFalse(res_fail["user_access_verified"])
        self.assertEqual(res_fail["status"], "failed")

    def test_readback_rejects_wrong_record_id_or_stale_link(self) -> None:
        expected_fields = {"完整问答稿": "[问答稿](https://example.feishu.cn/docx/NEW111)"}

        # Wrong record_id returned -> rejected
        wrong_id_res = {
            "ok": True,
            "data": {
                "fields": ["完整问答稿"],
                "data": [["[问答稿](https://example.feishu.cn/docx/NEW111)"]],
                "record_id_list": ["rec_OTHER"],
            },
        }
        with mock.patch.object(fh, "run_lark_json", return_value=wrong_id_res):
            with self.assertRaises(RuntimeError):
                fh.readback_record("bas1", "tbl1", "rec_TARGET", expected_fields, "user", "prof1")

        # Stale/old link returned -> rejected
        stale_link_res = {
            "ok": True,
            "data": {
                "fields": ["完整问答稿"],
                "data": [["[问答稿](https://example.feishu.cn/docx/OLD999)"]],
                "record_id_list": ["rec_TARGET"],
            },
        }
        with mock.patch.object(fh, "run_lark_json", return_value=stale_link_res):
            with self.assertRaises(RuntimeError):
                fh.readback_record("bas1", "tbl1", "rec_TARGET", expected_fields, "user", "prof1")

        # Exact matching record_id & new link -> verified
        exact_res = {
            "ok": True,
            "data": {
                "fields": ["完整问答稿"],
                "data": [["[问答稿](https://example.feishu.cn/docx/NEW111)"]],
                "record_id_list": ["rec_TARGET"],
            },
        }
        with mock.patch.object(fh, "run_lark_json", return_value=exact_res):
            out = fh.readback_record("bas1", "tbl1", "rec_TARGET", expected_fields, "user", "prof1")
            self.assertTrue(out["verified"])

    def test_readback_rejects_url_prefix_substring_match(self) -> None:
        expected_fields = {"完整问答稿": "[问答稿](https://example.feishu.cn/docx/abc)"}
        prefix_collision_res = {
            "ok": True,
            "data": {
                "fields": ["完整问答稿"],
                "data": [["[问答稿](https://example.feishu.cn/docx/abcd)"]],
                "record_id_list": ["rec_TARGET"],
            },
        }
        with mock.patch.object(fh, "run_lark_json", return_value=prefix_collision_res):
            with self.assertRaises(RuntimeError):
                fh.readback_record("bas1", "tbl1", "rec_TARGET", expected_fields, "user", "prof1")

    def test_verify_bound_identity_passes_as_flag_and_checks_returned_identity(self) -> None:
        with mock.patch.object(
            fh,
            "run_lark_json",
            return_value={"appId": "cli_expected", "identity": "user", "onBehalfOf": {"openId": "ou_expected"}},
        ) as mock_run:
            fh.verify_bound_identity("interview-retro", "cli_expected", "user", "ou_expected")
            args_passed, kwargs_passed = mock_run.call_args
            self.assertEqual(args_passed[0], ["whoami", "--as", "user"])
            self.assertEqual(kwargs_passed["profile"], "interview-retro")

        with mock.patch.object(
            fh,
            "run_lark_json",
            return_value={"appId": "cli_expected", "identity": "bot"},
        ):
            with self.assertRaises(RuntimeError):
                fh.verify_bound_identity("interview-retro", "cli_expected", "user", "ou_expected")

    def test_extract_jd_doc_links_ignores_review_columns_and_keeps_record_id(self) -> None:
        records = [
            {
                "record_id": "rec_job_1",
                "fields": {
                    "公司": ["星辰科技"],
                    "岗位正文": "[查看 JD](https://example.feishu.cn/docx/JDdoc111111)",
                    "完整问答稿": "[完整问答稿](https://example.feishu.cn/docx/QAdoc222222)",
                    "面试复盘": "[面试复盘](https://example.feishu.cn/docx/RVdoc333333)",
                },
            }
        ]
        cfg = {"field_map": {"jd_doc": "岗位正文", "qa_doc": "完整问答稿", "review_doc": "面试复盘"}}
        links = fh.extract_jd_doc_links(records, cfg)
        self.assertEqual(
            links,
            [{"record_id": "rec_job_1", "field": "岗位正文", "url": "https://example.feishu.cn/docx/JDdoc111111"}],
        )


if __name__ == "__main__":
    unittest.main()
