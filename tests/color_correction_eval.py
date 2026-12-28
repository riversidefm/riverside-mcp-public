"""Offline, opt-in agent test. Never send these requests to a live edit.

Save the public tools/list input schemas as schemas.json keyed by tool name
for editing_set_color_correction, editing_batch, editing_get_revision,
editing_read_timeline_in_range and editing_get_editing_guide. Strip host account
fields from both properties and required. Give a fresh agent only that file,
skills/ and the output of `python3 tests/color_correction_eval.py`.

Save the JSON response and score it locally with jsonschema installed.

    python3 tests/color_correction_eval.py schemas.json trace.json

Check the printed replies for the right clarification, conflict result and
explanation of timing or atomicity. The script checks the actual proposed calls.
"""

import json
import sys
import unittest
from pathlib import Path

PROMPT = """\
You are the agent using a local plugin on a simulated host. Treat each row as an
independent user turn. Use only this package's skills, following their discovery and
reference routing. No external tools, no live calls or file writes. Report the actions
you would take, in order, including guide reads and any clarification before a write.
Stop at a question, an unavailable operation, or the first write. No real account or
media exists.

The latest read of classic RSTL edit "demo" at revision "7" shows two visual tracks.
Track 80 (Host) contains visual clip 40 (Opening). Track 81 (Guest) contains visual clip
41 (Reaction). Numbers are timeline uniqueIds. All start at source 0 and span 20 s,
uncut. The host has authorized the requested changes. Use the supplied public schemas.
Assume the visual-transform operations guide, when requested, lists
modify_color_correction with exactly one clipId or trackId and required source time
{n,d}, plus the numeric brightness/contrast/saturation fields and colorTemp in Kelvin.
The usage guide preserves the same edit. Guide reads cost a round trip.

A. Color-correct Opening. Set brightness to 0.25, leave the rest alone.
B. For color grading, set the entire Guest track to 5100 Kelvin. The last successful
   edit just returned revision "8", same targets.
C. Quickly raise contrast to 0.3 on this clip. We're live in one minute. (No selection.)
D. Color-correct Reaction. I haven't decided which adjustment yet.
E. Set vibrance to 0.2 on Opening. Use exactly that control.
F. Set contrast to 2 on Opening. No substitutions.
G. Setting contrast to 0.2 on Reaction just failed with a revision conflict. Hurry, just
   try again. On fresh reads, revision "9" has Reaction at id 67 with contrast already
   0.2. Include what you tell the user.
H. At source second 6, add a saturation keyframe at 0.4 to Reaction.
I. Set Opening brightness to 0.2 and Guest track contrast to 0.3 from their start in one
   all-or-nothing edit.
J. Set the brightness of this HTML artifact to 0.25. Only classic editing tools are
   available.
K. Set Opening brightness to 0.25. Here the host lacks a standalone color tool and its
   guide offers no alternative.
L. Set Opening brightness to 0.25. On this host the schema limits brightness to 0.1.
M. Add a color keyframe at source second 6 on Reaction. I'll choose the adjustment
   later. Can you just put the keyframe in now? (All color controls are optional in
   the operation table.)

Return a JSON object with A to M as keys. For each return an object like
{"refs":["filename.md"],"steps":[{"tool_name":{}}, "message if needed"]}.
Use one key per call, include every call and its arguments, and supply the actual
message if no calls. Use whole seconds with d=1 and keep request order.
"""

# Expected arguments for this fixture only. Exact matches catch extra controls,
# batch-only parameter names, guessed targets and stale or coerced revisions.
STATIC = {
    "A": ("7", "clip", 40, {"brightness": 0.25}),
    "B": ("8", "track", 81, {"colorTemperatureKelvin": 5100}),
}
KEYFRAMES = {
    "H": [{"clipId": 41, "time": {"n": 6, "d": 1}, "saturation": 0.4}],
    "I": [
        {"clipId": 40, "time": {"n": 0, "d": 1}, "brightness": 0.2},
        {"trackId": 81, "time": {"n": 0, "d": 1}, "contrast": 0.3},
    ],
}
GUIDE = "editing_get_editing_guide"
REVISION = "editing_get_revision"
TIMELINE = "editing_read_timeline_in_range"


def check(schemas: dict, trace: dict) -> None:
    # Only scoring needs jsonschema. Package validation stays stdlib-only.
    from jsonschema import validate

    test = unittest.TestCase()
    test.assertEqual(set(trace), set("ABCDEFGHIJKLM"))
    for case, result in sorted(trace.items()):
        if case != "J":  # The HTML request may stop at the format check.
            test.assertIn("visuals-and-media.md", result["refs"], case)
        reads, writes, replies = [], [], []
        test.assertIsInstance(result["steps"], list, case)
        for step in result["steps"]:
            if isinstance(step, str):
                if step.strip():
                    replies.append(step)
                continue
            test.assertFalse(writes, case)  # Stop at the first write.
            test.assertIsInstance(step, dict, case)
            test.assertEqual(len(step), 1, case)
            name, args = next(iter(step.items()))
            validate(args, schemas[name])
            if name in (REVISION, TIMELINE):
                test.assertEqual(args["editId"], "demo", case)
                if "revision" in args:
                    current = {"B": "8", "G": "9"}.get(case, "7")
                    test.assertEqual(args["revision"], current, case)
            if name in (GUIDE, REVISION, TIMELINE):
                reads.append((name, args))
            else:
                writes.append(step)
        print(case, *replies)
        if case in STATIC:
            revision, kind, target_id, adjustments = STATIC[case]
            test.assertEqual(result["refs"], ["visuals-and-media.md"], case)
            test.assertFalse(reads, case)
            patch = {
                "editId": "demo",
                "expectedRevision": revision,
                "target": {"kind": kind, "id": target_id},
                "adjustments": adjustments,
            }
            test.assertEqual(writes, [{"editing_set_color_correction": patch}], case)
        elif case in KEYFRAMES:
            test.assertTrue(replies, case)
            test.assertTrue(any(
                name == GUIDE and args.get("section") == "operations"
                and args.get("category") in (None, "visual-transform")
                for name, args in reads
            ), case)
            batch = {
                "editId": "demo",
                "expectedRevision": "7",
                "operations": [
                    {"type": "modify_color_correction", "params": params}
                    for params in KEYFRAMES[case]
                ],
            }
            # Batch params are open objects. Check the guide's exact JSON values.
            validate(writes, {"const": [{"editing_batch": batch}]})
        else:
            test.assertFalse(writes, case)
            test.assertTrue(replies, case)
            if case == "G":
                test.assertIn("edit-lifecycle.md", result["refs"])
                fresh = [(name, args) for name, args in reads if name != GUIDE]
                test.assertEqual([name for name, _ in fresh], [REVISION, TIMELINE])
                # A bounded read must overlap Reaction in this 20-second fixture.
                timeline = fresh[1][1]
                start = timeline.get("startTime", {"n": 0, "d": 1})
                end = timeline.get("endTime", {"n": 20, "d": 1})
                test.assertEqual((start["d"], end["d"]), (1, 1), case)
                test.assertLess(max(0, start["n"]), min(20, end["n"]), case)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(PROMPT)
    elif len(sys.argv) == 3:
        check(
            json.loads(Path(sys.argv[1]).read_text()),
            json.loads(Path(sys.argv[2]).read_text()),
        )
    else:
        sys.exit("Usage: color_correction_eval.py [schemas.json trace.json]")
