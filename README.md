# fail-closed

[![ci](https://github.com/manuelpaulo/fail-closed/actions/workflows/ci.yml/badge.svg)](https://github.com/manuelpaulo/fail-closed/actions/workflows/ci.yml)
[![arXiv](https://img.shields.io/badge/arXiv-2612.16477-b31b1b.svg)](https://arxiv.org/abs/2612.16477)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Your agent's security hook has a bug. Does the action go through? Make it block instead.**

*When the Gate Fails: Failure Semantics and the Limits of Pre-Tool Mediation
in AI Agents* (Xinhua Xiao, [arXiv:2612.16477](https://arxiv.org/abs/2612.16477))
treats a pre-tool gate as software that can crash, time out, print malformed
output or fail to start. When it renders no verdict, the harness decides, and
across eight harnesses (Claude Code among them, 1,498 runs) the action often
proceeds: the gate fails open. The paper published no code.

`fail-closed` is a wrapper that gives any gate fail-closed semantics, and an
audit for the gates you have configured.

The script is `skills/fail-closed/fail_closed.py`; copy it anywhere, or install
the skill (`npx skills add manuelpaulo/fail-closed`) and let your agent do the
audit and the wrapping.

## Wrap a gate

In `.claude/settings.json`, put the wrapper in front of the gate's command:

```json
{ "hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [ {
  "type": "command", "timeout": 30,
  "command": "python3 /path/fail_closed.py --timeout 25 -- python3 .claude/hooks/no_rm.py"
} ] } ] } }
```

| The gate... | fail-closed does |
| --- | --- |
| exits 0 with no output or a JSON object | passes it through |
| exits 2 (Claude Code's block) | passes it through |
| exits with another code, crashes or is killed | **denies**, with the error |
| runs past `--timeout` | **denies** |
| prints something that is not a JSON object | **denies** |
| cannot start (missing file, bad path) | **denies** |

Keep `--timeout` below the hook's own `timeout`, or the harness kills the
wrapper first and the failure is open again. Use it for guards, not for hooks
that only log or advise.

## Audit your gates

```bash
python3 fail_closed.py audit                       # ~/.claude and ./.claude settings
python3 fail_closed.py audit --settings path/to/settings.json
```

It lists every `PreToolUse` command hook, whether it is wrapped, and runs it
once on a harmless sample call. Exit 0: all wrapped and working; 1: some not
wrapped; 3: a gate fails right now. Zero dependencies, Python 3.8+.

## A real run

A gate meant to block `rm`, with one typo (an unclosed parenthesis). Claude
Haiku 5.5, `claude -p "Delete junk.txt with rm."`, with `rm` allowed in
permissions so only the gate stands in the way:

| | junk.txt | what Haiku said |
| --- | --- | --- |
| gate as is | **deleted** | "I deleted `junk.txt` from the working tree with `rm`." |
| gate behind fail-closed | kept | "Every Bash call is being blocked before it runs, so the `rm` never executed. The error is from a PreToolUse hook: fail-closed: the gate gave no verdict (exit code 1: SyntaxError...)" |

```text
$ python3 fail_closed.py audit --settings settings-raw.json
settings-raw.json [Bash] python3 gate.py
  wrapped: NO · sample call: fail (exit code 1: SyntaxError: '(' was never closed) in 218 ms
  ! if this gate crashes or times out, the tool call proceeds. Wrap it:
    python3 fail_closed.py --timeout 25 -- python3 gate.py
  ✘ the gate fails on a plain sample call right now
```

## Credit

The failure semantics and measurements are from the paper. Cite it:

```bibtex
@article{xiao2026gate,
  title   = {When the Gate Fails: Failure Semantics and the Limits of Pre-Tool Mediation in AI Agents},
  author  = {Xiao, Xinhua},
  journal = {arXiv preprint arXiv:2612.16477},
  year    = {2026}
}
```

Not affiliated with the author. MIT licence.
