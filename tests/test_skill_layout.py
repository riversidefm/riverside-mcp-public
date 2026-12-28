"""Exercise each skill gate against the same package, as invoked by CI."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
GATES = ("cursor_package", "openai_package", "skill_references", "tool_names")


class SkillLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for directory in (
            "scripts", ".claude-plugin", ".cursor-plugin", ".codex-plugin",
            "agents", "assets", "skills",
        ):
            shutil.copytree(REPO_ROOT / directory, self.root / directory, symlinks=True)
        for name in (".mcp.json", "mcp.json", "expected-tools.txt", "README.md"):
            shutil.copyfile(REPO_ROOT / name, self.root / name)

    def run_gate(self, gate: str, expected: int) -> str:
        result = subprocess.run(
            [sys.executable, f"scripts/validate_{gate}.py"],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertEqual(expected, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def test_nested_entry_is_rejected_alongside_valid_flat_skills(self) -> None:
        for gate in GATES:
            with self.subTest(gate=gate, layout="flat"):
                self.run_gate(gate, 0)

        nested = "skills/group/nested/SKILL.md"
        path = self.root / nested
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: nested\ndescription: A valid description.\n---\n")
        for gate in GATES:
            with self.subTest(gate=gate, layout="nested"):
                error = self.run_gate(gate, 1)
                self.assertIn(nested, error)
                self.assertIn("skills/<skill-name>/SKILL.md", error)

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
