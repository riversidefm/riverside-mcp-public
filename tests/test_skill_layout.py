"""Exercise each skill gate against the same package, as invoked by CI."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests"))

from test_validate_openai_package import build_package, write_json  # noqa: E402


GATES = ("cursor_package", "openai_package", "skill_references", "tool_names")


class SkillLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Generate all mutable files here. A checkout can contain symlinks,
        # so never rewrite a copy of its manifests or skill tree.
        build_package(self.root, claude_version="1.0.0", version="1.0.0")
        write_json(self.root / ".cursor-plugin/plugin.json", {
            "name": "riverside", "version": "1.0.0", "license": "MIT",
            "description": "Layout fixture", "skills": "skills/", "mcpServers": "mcp.json",
        })
        (self.root / "expected-tools.txt").write_text("editing_set_captions\n")
        shutil.copytree(REPO_ROOT / "scripts", self.root / "scripts", symlinks=True)

    def run_gate(self, gate: str, expected: int) -> str:
        result = subprocess.run(
            [sys.executable, "-B", f"scripts/validate_{gate}.py"],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertEqual(expected, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def set_skills_directory(self, host: str, directory: str) -> None:
        manifest = self.root / f".{host}-plugin/plugin.json"
        data = json.loads(manifest.read_text())
        data["skills"] = directory
        manifest.write_text(json.dumps(data))

    def add_entrypoint(self, relative_path: str) -> None:
        path = self.root / relative_path
        path.parent.mkdir(parents=True)
        path.write_text(f"---\nname: {path.parent.name}\ndescription: Example.\n---\n")

    def test_nested_entry_is_rejected_alongside_valid_flat_skills(self) -> None:
        for gate in GATES:
            with self.subTest(gate=gate, layout="flat"):
                self.run_gate(gate, 0)

        nested = "skills/group/nested/SKILL.md"
        self.add_entrypoint(nested)
        for gate in GATES:
            with self.subTest(gate=gate, layout="nested"):
                error = self.run_gate(gate, 1)
                self.assertIn(nested, error)
                self.assertIn("skills/<skill-name>/SKILL.md", error)

    def test_manifest_cannot_make_a_nested_entry_look_flat(self) -> None:
        nested = "skills/group/nested/SKILL.md"
        self.add_entrypoint(nested)
        for host, gate in (("cursor", "cursor_package"), ("codex", "openai_package")):
            with self.subTest(host=host):
                self.set_skills_directory(host, "./skills/group/")
                error = self.run_gate(gate, 1)
                self.assertIn(nested, error)
                self.assertIn("skills/<skill-name>/SKILL.md", error)

    def test_cursor_cannot_load_skills_outside_the_shared_root(self) -> None:
        self.add_entrypoint("other/example/SKILL.md")
        self.set_skills_directory("cursor", "other/")

        error = self.run_gate("cursor_package", 1)
        self.assertIn(".cursor-plugin/plugin.json", error)
        self.assertIn("skills/", error)

    def test_unreadable_flat_skill_does_not_hide_a_redirected_entry(self) -> None:
        self.set_skills_directory("cursor", "./skills/group/")
        self.add_entrypoint("skills/group/nested/SKILL.md")
        (self.root / "skills/setup/SKILL.md").write_bytes(b"\xff")

        error = self.run_gate("cursor_package", 1)
        self.assertIn("skills/group/nested/SKILL.md", error)
        self.assertIn("skills/setup/SKILL.md", error)
        self.assertIn(".cursor-plugin/plugin.json", error)

    def test_bad_nested_entry_does_not_abort_recursive_tool_checks(self) -> None:
        group = self.root / "skills/group"
        (group / "linked").mkdir(parents=True)
        (group / "linked/SKILL.md").symlink_to("missing.md")
        (group / "nested").mkdir()
        (group / "nested/SKILL.md").write_bytes(b"\xff")
        (group / "nested/notes.md").write_text("Call `editing_missing_tool`.\n")

        error = self.run_gate("tool_names", 1)
        self.assertIn("skills/group/linked/SKILL.md", error)
        self.assertIn("skills/group/nested/SKILL.md", error)
        self.assertIn("skills/<skill-name>/SKILL.md", error)
        self.assertIn("editing_missing_tool", error)
