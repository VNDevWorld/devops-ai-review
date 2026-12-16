import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import review_pr  # noqa: E402


SAMPLE_DIFF = """diff --git Sources/Login.swift Sources/Login.swift
index 1111111..2222222 100644
--- Sources/Login.swift
+++ Sources/Login.swift
@@ -1,4 +1,5 @@
 struct LoginView {
-    let token = getToken()
+    let token = getToken()!
+    let user = loadUser()
     var body: some View { EmptyView() }
 }
diff --git README.md README.md
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ README.md
@@ -0,0 +1,2 @@
+# Demo
+hello
diff --git old.txt old.txt
deleted file mode 100644
index 4444444..0000000
--- old.txt
+++ /dev/null
@@ -1,2 +0,0 @@
-one
-two
"""


class DiffParserTests(unittest.TestCase):
    def test_parses_hunks_and_line_numbers(self):
        files = review_pr.parse_diff(SAMPLE_DIFF)
        self.assertEqual([item.path for item in files], ["Sources/Login.swift", "README.md", "old.txt"])

        login = files[0]
        self.assertEqual(login.right_lines, {1, 2, 3, 4, 5})
        self.assertEqual(login.left_lines, {1, 2, 3, 4})

        readme = files[1]
        self.assertTrue(readme.is_new)
        self.assertEqual(readme.right_lines, {1, 2})
        self.assertEqual(readme.left_lines, set())

        deleted = files[2]
        self.assertTrue(deleted.is_deleted)
        self.assertEqual(deleted.right_lines, set())
        self.assertEqual(deleted.left_lines, {1, 2})

    def test_ignores_empty_diff(self):
        self.assertEqual(review_pr.parse_diff(""), [])

    def test_decodes_quoted_git_path(self):
        self.assertEqual(review_pr._unquote_git_path('"a/hello\\303\\251.txt"'), "a/hello\xc3\xa9.txt")


class FilterTests(unittest.TestCase):
    def test_excludes_lock_project_generated_and_pods(self):
        self.assertTrue(review_pr.is_excluded_path("Podfile.lock"))
        self.assertTrue(review_pr.is_excluded_path("App.xcodeproj/project.pbxproj"))
        self.assertTrue(review_pr.is_excluded_path("Pods/Alamofire/Source/Core.swift"))
        self.assertTrue(review_pr.is_excluded_path("lib/model.g.dart"))
        self.assertFalse(review_pr.is_excluded_path("Sources/Login.swift"))

    def test_filter_returns_skipped_names(self):
        files = review_pr.parse_diff(SAMPLE_DIFF)
        kept, skipped = review_pr.filter_diff_files(files)
        self.assertEqual(len(kept), 3)
        self.assertEqual(skipped, [])


class ResponseParsingTests(unittest.TestCase):
    def test_parses_fenced_json_and_normalizes_finding(self):
        raw = """```json
{
  "summary": "There is one risk.",
  "findings": [
    {
      "path": "./Sources/Login.swift",
      "line": "2",
      "side": "right",
      "severity": "major",
      "title": "Force unwrap",
      "body": "Token may be nil."
    }
  ]
}
```"""
        parsed = review_pr.parse_review_response(raw)
        self.assertIsNone(parsed.parse_error)
        self.assertEqual(parsed.summary, "There is one risk.")
        self.assertEqual(len(parsed.findings), 1)
        finding = parsed.findings[0]
        self.assertEqual(finding.path, "Sources/Login.swift")
        self.assertEqual(finding.line, 2)
        self.assertEqual(finding.side, "RIGHT")
        self.assertEqual(finding.severity, "high")

    def test_accepts_top_level_findings_list(self):
        raw = json.dumps(
            [
                {
                    "path": "a.swift",
                    "line": 1,
                    "side": "RIGHT",
                    "severity": "low",
                    "title": "x",
                    "body": "y",
                }
            ]
        )
        parsed = review_pr.parse_review_response(raw)
        self.assertIsNone(parsed.parse_error)
        self.assertEqual(len(parsed.findings), 1)

    def test_invalid_json_is_reported(self):
        parsed = review_pr.parse_review_response("not json at all")
        self.assertIsNotNone(parsed.parse_error)
        self.assertEqual(parsed.findings, [])

    def test_unknown_severity_becomes_medium(self):
        parsed = review_pr.parse_review_response(
            '{"summary":"", "findings":[{"severity":"weird","title":"t","body":"b"}]}'
        )
        self.assertEqual(parsed.findings[0].severity, "medium")


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.files = review_pr.parse_diff(SAMPLE_DIFF)
        self.lookup = review_pr.build_file_lookup(self.files)

    def test_drops_unknown_path(self):
        finding = review_pr.Finding("nope.swift", 1, "RIGHT", "high", "t", "b")
        result = review_pr.validate_findings([finding], self.lookup)
        self.assertEqual(result, [])

    def test_clears_invalid_line_but_keeps_finding(self):
        finding = review_pr.Finding("Sources/Login.swift", 99, "RIGHT", "high", "t", "b")
        result = review_pr.validate_findings([finding], self.lookup)
        self.assertEqual(len(result), 1)
        self.assertIsNone(result[0].line)
        self.assertIsNone(result[0].side)

    def test_infers_left_side_for_deleted_file(self):
        finding = review_pr.Finding("old.txt", 2, None, "medium", "t", "b")
        result = review_pr.validate_findings([finding], self.lookup)
        self.assertEqual(result[0].side, "LEFT")

    def test_deduplicates_same_location_and_title(self):
        findings = [
            review_pr.Finding("Sources/Login.swift", 2, "RIGHT", "high", "Same", "one"),
            review_pr.Finding("Sources/Login.swift", 2, "RIGHT", "medium", "same", "two"),
        ]
        self.assertEqual(len(review_pr.dedupe_findings(findings)), 1)


class ChunkingTests(unittest.TestCase):
    def test_limits_files_and_chunks_with_notes(self):
        files = review_pr.parse_diff(SAMPLE_DIFF)
        cfg = SimpleNamespace(
            max_files=1,
            max_chunk_chars=200,
            max_total_chars=100000,
            max_chunks=1,
        )
        chunks, notes = review_pr.prepare_chunks(files, cfg)
        self.assertEqual(len(chunks), 1)
        self.assertTrue(any("MAX_FILES" in note for note in notes))
        self.assertIn("Sources/Login.swift", chunks[0].files[0])

    def test_truncates_oversized_unit(self):
        files = review_pr.parse_diff(SAMPLE_DIFF)
        chunks, _ = review_pr.prepare_chunks(
            files,
            SimpleNamespace(
                max_files=10,
                max_chunk_chars=120,
                max_total_chars=100000,
                max_chunks=10,
            ),
        )
        self.assertTrue(chunks)
        self.assertTrue(all(len(chunk.text) <= 120 for chunk in chunks))


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.cfg = SimpleNamespace(
            pr_number=7,
            tech_stack="ios",
            deepseek_model="deepseek-chat",
            head_sha="abcdef1234567890",
            review_language="en",
            github_server_url="https://github.com",
            repository="org/app",
            max_comment_chars=60000,
            inline_max_comments=15,
        )

    def test_summary_has_marker_and_finding(self):
        finding = review_pr.Finding(
            "Sources/Login.swift",
            2,
            "RIGHT",
            "high",
            "Force unwrap",
            "Token may be nil.",
        )
        body = review_pr.build_summary_body(
            cfg=self.cfg,
            findings=[finding],
            summaries=["There is one risk."],
            scope_notes=[],
            chunk_errors=[],
            chunk_count=1,
            reviewed_files=1,
            total_files=1,
        )
        self.assertIn(review_pr.SUMMARY_MARKER, body)
        self.assertIn("Force unwrap", body)
        self.assertIn("Sources/Login.swift:2", body)

    def test_neutralizes_mentions(self):
        self.assertEqual(review_pr.neutralize_mentions("ping @octocat"), "ping @\u200boctocat")
        self.assertEqual(review_pr.neutralize_mentions("mail a@example.com"), "mail a@example.com")

    def test_inline_comments_are_right_side_only(self):
        files = review_pr.parse_diff(SAMPLE_DIFF)
        lookup = review_pr.build_file_lookup(files)
        findings = [
            review_pr.Finding("Sources/Login.swift", 2, "RIGHT", "high", "t", "b"),
            review_pr.Finding("old.txt", 1, "LEFT", "low", "deleted", "b"),
        ]
        comments, not_inlined = review_pr.build_inline_comments(findings, lookup, self.cfg)
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0]["path"], "Sources/Login.swift")
        self.assertEqual(comments[0]["side"], "RIGHT")
        self.assertEqual(len(not_inlined), 1)


class PromptTests(unittest.TestCase):
    def test_ios_prompt_and_language_instruction(self):
        cfg = SimpleNamespace(
            prompts_dir=ROOT / "prompts",
            tech_stack="ios",
            review_language="vi",
        )
        prompt = review_pr.build_system_prompt(cfg)
        self.assertIn("Retain cycle", prompt)
        self.assertIn("in Vietnamese", prompt)

    def test_prompts_are_ascii_english(self):
        # Non-ASCII text costs far more tokens; keep everything sent to the model in English.
        for path in (ROOT / "prompts").glob("*.txt"):
            self.assertTrue(path.read_text(encoding="utf-8").isascii(), path.name)
        cfg = SimpleNamespace(repository="org/app", pr_number=7)
        chunk = review_pr.Chunk(text="diff", files=["a.swift"])
        self.assertTrue(review_pr.build_user_prompt(cfg, chunk, 1, 1).isascii())

    def test_flutter_prompt_is_selected(self):
        cfg = SimpleNamespace(
            prompts_dir=ROOT / "prompts",
            tech_stack="flutter",
            review_language="en",
        )
        prompt = review_pr.build_system_prompt(cfg)
        self.assertIn("Flutter/Dart", prompt)
        self.assertEqual(review_pr.STACK_PROMPT_FILES["flutter"], "flutter.txt")

    def test_unknown_stack_falls_back_to_general(self):
        cfg = SimpleNamespace(
            prompts_dir=ROOT / "prompts",
            tech_stack="something-new",
            review_language="en",
        )
        prompt = review_pr.build_system_prompt(cfg)
        self.assertIn("General checks", prompt)
        self.assertIn("Write the summary, title and body in English.", prompt)


class DeepSeekCallTests(unittest.TestCase):
    def setUp(self):
        self.cfg = SimpleNamespace(
            deepseek_api_key="test-key",
            deepseek_base_url="https://api.example.test",
            deepseek_model="deepseek-chat",
            temperature=0.2,
            max_tokens=100,
            timeout_seconds=30,
            reasoning_effort="",
            thinking="",
        )

    def test_success_sends_json_mode_request(self):
        response = mock.Mock()
        response.status_code = 200
        response.json.return_value = {
            "choices": [{"message": {"content": "{\"summary\":\"ok\",\"findings\":[]}"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        with mock.patch.object(review_pr.requests, "post", return_value=response) as post:
            content = review_pr.call_deepseek(self.cfg, "system", "user")
        self.assertIn("findings", content)
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "deepseek-chat")
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertFalse(payload["stream"])

    def test_retries_without_response_format_when_unsupported(self):
        unsupported = mock.Mock()
        unsupported.status_code = 400
        unsupported.text = "response_format is not supported"
        unsupported.headers = {}

        success = mock.Mock()
        success.status_code = 200
        success.json.return_value = {
            "choices": [{"message": {"content": "{\"summary\":\"ok\",\"findings\":[]}"}}],
            "usage": {},
        }

        with mock.patch.object(
            review_pr.requests, "post", side_effect=[unsupported, success]
        ) as post:
            content = review_pr.call_deepseek(self.cfg, "system", "user")
        self.assertIn("findings", content)
        self.assertEqual(post.call_count, 2)
        self.assertNotIn("response_format", post.call_args_list[1].kwargs["json"])


class MainDryRunTests(unittest.TestCase):
    def test_dry_run_prints_summary_and_returns_zero(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            diff_path = Path(temp_dir) / "pr.diff"
            diff_path.write_text(SAMPLE_DIFF, encoding="utf-8")
            env = {
                "DEEPSEEK_API_KEY": "test-key",
                "DIFF_FILE": str(diff_path),
                "GITHUB_REPOSITORY": "org/app",
                "PR_NUMBER": "9",
                "TECH_STACK": "ios",
                "DRY_RUN": "1",
                "MAX_CHUNK_CHARS": "100000",
                "MAX_TOTAL_CHARS": "200000",
                "MAX_CHUNKS": "3",
                "MAX_FILES": "10",
            }
            ai_response = json.dumps(
                {
                    "summary": "There is one risk.",
                    "findings": [
                        {
                            "path": "Sources/Login.swift",
                            "line": 2,
                            "side": "RIGHT",
                            "severity": "high",
                            "title": "Force unwrap",
                            "body": "Token may be nil.",
                        }
                    ],
                }
            )
            with mock.patch.dict(os.environ, env, clear=True):
                with mock.patch.object(review_pr, "call_deepseek", return_value=ai_response):
                    output = StringIO()
                    with redirect_stdout(output):
                        code = review_pr.main()

        self.assertEqual(code, 0)
        self.assertIn(review_pr.SUMMARY_MARKER, output.getvalue())
        self.assertIn("Force unwrap", output.getvalue())


if __name__ == "__main__":
    unittest.main()
