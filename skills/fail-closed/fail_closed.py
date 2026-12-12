#!/usr/bin/env python3
"""fail-closed: make a security hook block when it breaks, instead of letting the action through.

Xiao, "When the Gate Fails: Failure Semantics and the Limits of Pre-Tool
Mediation in AI Agents" (arXiv:2612.16477), measured what eight agent
harnesses, Claude Code among them, do when a pre-tool gate renders no verdict
because it crashed, timed out, printed malformed output or failed to start.
In most cases the harness decides, and the action often proceeds: the gate
fails open.

Wrap a gate with this script and every failure becomes an explicit deny:

  "command": "python3 /path/fail_closed.py --timeout 20 -- python3 /path/my_gate.py"

- the gate exits 0 with empty output or a JSON object: passed through;
- the gate exits 2 (Claude Code's "block"): passed through;
- any other exit code, a crash, a signal, a timeout, output that is not a JSON
  object, or a gate that cannot start: deny, with the reason.

Keep --timeout below the hook's own "timeout" in settings, or the harness
kills the wrapper first and the failure is open again.

  fail_closed.py audit [--settings FILE ...]   # check the gates you have configured

Zero dependencies. Python 3.8+.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time

SAMPLE = {"session_id": "fail-closed-audit", "hook_event_name": "PreToolUse", "tool_name": "Bash",
          "tool_input": {"command": "echo fail-closed audit"}, "cwd": os.getcwd(), "permission_mode": "default"}


def deny(event: dict, reason: str) -> int:
    reason = "fail-closed: the gate gave no verdict (%s), so the action is blocked." % reason
    if event.get("hook_event_name") == "PreToolUse":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
        return 0
    print(reason, file=sys.stderr)
    return 2


def verdict(cmd, raw: str, timeout: float):
    """Run a gate; return (kind, exit_code, stdout, stderr, reason). kind: pass | block | fail."""
    try:
        p = subprocess.run(cmd, input=raw, capture_output=True, text=True, timeout=timeout,
                           shell=isinstance(cmd, str))
    except subprocess.TimeoutExpired:
        return "fail", None, "", "", "timed out after %gs" % timeout
    except OSError as e:
        return "fail", None, "", "", "could not start: %s" % e
    if p.returncode == 2:
        return "block", 2, p.stdout, p.stderr, ""
    if p.returncode != 0:
        why = "exit code %d" % p.returncode if p.returncode > 0 else "killed by signal %d" % -p.returncode
        last = (p.stderr.strip().splitlines() or [""])[-1][:200]
        return "fail", p.returncode, p.stdout, p.stderr, why + (": " + last if last else "")
    out = p.stdout.strip()
    if out:
        try:
            if not isinstance(json.loads(out), dict):
                raise ValueError
        except ValueError:
            return "fail", 0, p.stdout, p.stderr, "output is not a JSON object"
    return "pass", 0, p.stdout, p.stderr, ""


def wrap(cmd, timeout: float) -> int:
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except ValueError:
        event = {}
    kind, code, out, err, reason = verdict(cmd, raw, timeout)
    if kind == "fail":
        return deny(event, reason)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


def settings_files(extra):
    if extra:
        return extra
    home = os.path.expanduser("~/.claude/settings.json")
    return [p for p in (home, ".claude/settings.json", ".claude/settings.local.json") if os.path.exists(p)]


def audit(files) -> int:
    worst = 0
    found = 0
    for path in settings_files(files):
        try:
            with open(path) as f:
                cfg = json.load(f)
        except (OSError, ValueError) as e:
            print("%s: cannot read (%s)" % (path, e))
            continue
        for group in (cfg.get("hooks") or {}).get("PreToolUse", []):
            for h in group.get("hooks", []):
                if h.get("type") != "command":
                    continue
                found += 1
                cmd, limit = h.get("command", ""), float(h.get("timeout", 600))
                wrapped = "fail_closed.py" in cmd
                t0 = time.time()
                kind, code, out, err, reason = verdict(cmd, json.dumps(SAMPLE), min(limit, 60))
                ms = (time.time() - t0) * 1000
                if wrapped and "fail-closed: the gate gave no verdict" in out + err:
                    kind = "fail"
                    reason = "the wrapped gate is broken, so every matching call is blocked: " + (out + err).split("(", 1)[-1].split(")")[0]
                print("%s [%s] %s" % (path, group.get("matcher", "*"), cmd[:90]))
                print("  wrapped: %s · sample call: %s%s in %.0f ms" % ("yes" if wrapped else "NO", kind,
                                                                     " (" + reason + ")" if reason else "", ms))
                if not wrapped:
                    worst = max(worst, 1)
                    print("  ! if this gate crashes or times out, the tool call proceeds. Wrap it:")
                    print("    python3 fail_closed.py --timeout %g -- %s" % (max(1, limit - 5), cmd))
                if kind == "fail":
                    worst = 3
                    print("  ✘ the gate fails on a plain sample call right now")
    if not found:
        print("No PreToolUse command hooks found in: " + (", ".join(settings_files(files)) or "no settings files"))
    return worst


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["audit"]:
        ap = argparse.ArgumentParser(prog="fail_closed.py audit")
        ap.add_argument("--settings", action="append")
        return audit(ap.parse_args(argv[1:]).settings)
    ap = argparse.ArgumentParser(prog="fail_closed.py", usage="%(prog)s [--timeout S] -- GATE COMMAND...")
    ap.add_argument("--timeout", type=float, default=30)
    if "--" not in argv:
        ap.print_usage(sys.stderr)
        return 2
    i = argv.index("--")
    a = ap.parse_args(argv[:i])
    cmd = argv[i + 1:]
    if not cmd:
        ap.print_usage(sys.stderr)
        return 2
    return wrap(cmd[0] if len(cmd) == 1 else cmd, a.timeout)


if __name__ == "__main__":
    sys.exit(main())
