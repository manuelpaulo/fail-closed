"""Offline tests for fail-closed."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FC = os.path.join(HERE, "..", "skills", "fail-closed", "fail_closed.py")
EV = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "rm x"}})


def run(*gate, ev=EV, timeout="5"):
    return subprocess.run([sys.executable, FC, "--timeout", timeout, "--"] + list(gate), input=ev, capture_output=True, text=True)


def py(code):
    return [sys.executable, "-c", code]


class WrapTest(unittest.TestCase):
    def denied(self, p):
        return p.returncode == 0 and json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"

    def test_pass_through_allow_and_json(self):
        self.assertEqual((run(*py("pass")).returncode, run(*py("pass")).stdout), (0, ""))
        out = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}
        p = run(*py("import json;print(json.dumps(%r))" % out))
        self.assertEqual(json.loads(p.stdout), out)

    def test_pass_through_block(self):
        p = run(*py("import sys;print('no rm',file=sys.stderr);sys.exit(2)"))
        self.assertEqual(p.returncode, 2)
        self.assertIn("no rm", p.stderr)

    def test_crash_denies(self):
        p = run(*py("raise SystemExit(1)"))
        self.assertTrue(self.denied(p))
        p = run(*py("import json; json.loads('{')"))
        self.assertTrue(self.denied(p))
        self.assertIn("exit code 1", p.stdout)

    def test_timeout_denies(self):
        p = run(*py("import time;time.sleep(5)"), timeout="0.5")
        self.assertTrue(self.denied(p))
        self.assertIn("timed out", p.stdout)

    def test_malformed_output_denies(self):
        self.assertTrue(self.denied(run(*py("print('ok')"))))
        self.assertTrue(self.denied(run(*py("print('[1]')"))))

    def test_missing_gate_denies(self):
        self.assertTrue(self.denied(run("/no/such/gate")))

    def test_other_events_exit_2(self):
        p = run(*py("raise SystemExit(1)"), ev=json.dumps({"hook_event_name": "UserPromptSubmit"}))
        self.assertEqual(p.returncode, 2)
        self.assertIn("fail-closed", p.stderr)

    def test_shell_string_gate(self):
        p = run("exit 3")
        self.assertTrue(self.denied(p))

    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            s = os.path.join(d, "settings.json")
            with open(s, "w") as f:
                json.dump({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                    {"type": "command", "command": "%s -c 'raise SystemExit(1)'" % sys.executable, "timeout": 10}]}]}}, f)
            p = subprocess.run([sys.executable, FC, "audit", "--settings", s], capture_output=True, text=True)
            self.assertEqual(p.returncode, 3)
            self.assertIn("wrapped: NO", p.stdout)
            self.assertIn("✘", p.stdout)
            with open(s, "w") as f:
                json.dump({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                    {"type": "command", "command": "%s %s -- %s -c 'raise SystemExit(1)'" % (sys.executable, FC, sys.executable)}]}]}}, f)
            p = subprocess.run([sys.executable, FC, "audit", "--settings", s], capture_output=True, text=True)
            self.assertEqual(p.returncode, 3)
            self.assertIn("wrapped: yes", p.stdout)
            self.assertIn("wrapped gate is broken", p.stdout)


if __name__ == "__main__":
    unittest.main()
