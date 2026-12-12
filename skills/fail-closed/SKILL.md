---
name: fail-closed
description: "Make Claude Code security hooks block when they break instead of letting the action through. Use when writing, installing or reviewing PreToolUse hooks that guard dangerous actions, or when asked whether the agent's guardrails are safe. Based on arXiv:2612.16477."
---

# fail-closed

A pre-tool hook that crashes, times out or prints malformed output gives no
verdict, and the harness often lets the action proceed (arXiv:2612.16477).

## Procedure

1. Audit the configured gates: `python3 fail_closed.py audit` (the script is
   next to this file; pass `--settings FILE` for other settings files).
2. For each gate marked `wrapped: NO` that guards something dangerous, change
   its command in settings to
   `python3 /path/fail_closed.py --timeout <hook timeout - 5> -- <old command>`.
3. Fix any gate marked `✘`: it fails on a plain sample call right now.
4. Run the audit again.

## Example

```text
.claude/settings.json [Bash] python3 .claude/hooks/no_rm.py
  wrapped: NO · sample call: fail (exit code 1: SyntaxError) in 218 ms
  ✘ the gate fails on a plain sample call right now
```

## Validation

The audit exits 0 when every gate is wrapped and passes the sample call.

## If something goes wrong

- Every tool call is blocked after wrapping: the gate itself is broken; the
  deny reason shows its error. Fix the gate, not the wrapper.
- Do not wrap gates that only log or advise; fail-closed is for guards.
