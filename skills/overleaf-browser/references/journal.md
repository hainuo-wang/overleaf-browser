# Local change journal

From the skill folder, use Python 3.9+ and Git. Choose a fresh private TASK path per task outside synced folders and repositories. Keep scratch files outside TASK. Use literal UTF-8 with original newlines. Never interpolate source into shell commands.

## Single change

```sh
python scripts/journal.py stage TASK paper.tex --before OLD --after NEW --excerpt
python scripts/journal.py verify TASK 0001 --observed READBACK
```

Include unchanged, unique context in excerpts. Omit `--excerpt` for whole files. Omit `--before` only for additions. For local-only work, stage with `--draft` and skip verification. When approved, start a fresh task.

## Batch

Stage ready edits together. Use separate non-overlapping excerpts so later changes do not invalidate earlier checks. Apply them individually in the browser. Verify after saving, using the returned step numbers in input order.

```sh
python scripts/journal.py stage-many TASK plan.json
python scripts/journal.py verify-many TASK checks.json
```

Example plan and checks, each a separate UTF-8 JSON array. Input paths use / and are relative to the manifest directory. `path` is project-relative. Draft batches accept `--draft`.

```json
[{"path":"paper.tex","before":"old.txt","after":"new.txt","excerpt":true},
 {"path":"figs/plot.png","after":"plot.png"}]
```
```json
[{"step":1,"observed":"saved.txt"},{"step":2,"observed":"download.png"}]
```

Verify with independently read content of the same scope. File presence alone cannot verify bytes. Leave missing evidence pending. Staging stops at the first error, keeping prior steps. Resolve before writing. Verification continues after mismatches. Inspect failed steps only. One writer per task.

## Recovery

`changes.patch` includes planned edits with excerpt-relative line numbers. Per-step snapshots and `record.json` retain scope and status. After interruption, inspect pending steps and use `python scripts/journal.py rebuild TASK` to restore the aggregate. For requested undo, recheck confirmed steps in reverse against current context and record inverse edits separately. Do not apply the aggregate blindly.
