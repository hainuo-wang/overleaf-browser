"""Local change journal. No network or Overleaf credentials."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def relative(value):
    parts = value.split("/")
    for part in parts:
        if (not part or part.startswith(".") or part.endswith((" ", "."))
                or re.search(r'[\x00-\x1f<>:"\\|?*]', part)
                or re.match(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\.|$)",
                            part, re.I)):
            raise ValueError("Expected a portable project-relative path with / separators")
    return Path(*parts)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
    os.replace(out.name, path)


def metadata(step, record):
    write_atomic(step / "record.json", json.dumps(record, indent=2).encode())


def steps(root):
    return sorted((p for p in root.iterdir() if re.fullmatch(r"[0-9]{4,}", p.name)),
                  key=lambda p: int(p.name))


def rebuild(root):
    parts = steps(root)
    if not parts:
        raise ValueError("No recorded steps to rebuild")
    write_atomic(root / "changes.patch",
                 b"".join((p / "change.patch").read_bytes() for p in parts))


def stage(a, bulk=False):
    name = relative(a.path)
    before = a.before.read_bytes() if a.before else None
    after = a.after.read_bytes()
    if before == after or (a.excerpt and before is None):
        raise ValueError("Need changed content and a baseline for excerpts")
    root = a.task
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous = steps(root)
    if previous:
        first = json.loads((previous[0] / "record.json").read_bytes())
        if (first["status"] == "draft") != a.draft:
            raise ValueError("Use separate task directories for drafts and submissions")
    elif any(root.iterdir()):
        raise ValueError("Start with an empty private task directory")
    number = int(previous[-1].name) + 1 if previous else 1
    step = root / f"{number:04}"
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp) / "step"
        for label, data in (("before", before), ("after", after)):
            target = work / label / name
            target.parent.mkdir(parents=True)
            if data is not None:
                target.write_bytes(data)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_ATTR_NOSYSTEM="1", GIT_CEILING_DIRECTORIES=str(work.parent.resolve()))
        result = subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-c", "core.quotePath=false",
             "-c", f"core.attributesFile={os.devnull}", "diff", "--no-index",
             "--no-ext-diff", "--no-textconv", "--no-color", "--", "before", "after"],
            cwd=work, env=env, capture_output=True)
        if result.returncode != 1 or not result.stdout.startswith(b"diff --git"):
            raise ValueError("Git diff failed or did not detect a change")
        scope = "excerpt" if a.excerpt else "file"
        status = "draft" if a.draft else "pending"
        metadata(work, dict(path=a.path, scope=scope, status=status,
                            before_sha256=digest(before) if before is not None else None,
                            after_sha256=digest(after)))
        heading = f"# Step {step.name} ({scope}) - see record.json for verification\n"
        patch = heading.encode() + result.stdout
        (work / "change.patch").write_bytes(patch)
        work.rename(step)
    if bulk:
        return number
    aggregate = root / "changes.patch"
    expected_size = sum((p / "change.patch").stat().st_size for p in previous)
    if aggregate.is_symlink() or not aggregate.exists() or aggregate.stat().st_size != expected_size:
        rebuild(root)
    else:
        with aggregate.open("ab") as out:
            out.write(patch)
    print(step.name, status, scope)


def verify(a, bulk=False):
    step = a.task / f"{a.step:04}"
    record = json.loads((step / "record.json").read_bytes())
    if record["status"] == "draft":
        raise ValueError("Drafts cannot be verified as remote submissions")
    expected = (step / "after" / relative(record["path"])).read_bytes()
    if digest(expected) != record["after_sha256"]:
        raise ValueError("Staged snapshot changed")
    actual = a.observed.read_bytes()
    match = actual == expected
    record.update(observed_sha256=digest(actual), status="matched" if match else "mismatch")
    metadata(step, record)
    if not bulk or not match:
        print(step.name, record["status"], record["scope"])
    return 0 if match else 1


def batch(a):
    entries = json.loads(a.manifest.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("Expected a non-empty JSON array")
    base = a.manifest.parent.resolve()

    def file(name):
        if not isinstance(name, str):
            raise ValueError("Expected an input filename")
        source = (base / relative(name)).resolve()
        if not source.is_relative_to(base):
            raise ValueError("Input escapes manifest directory")
        return source

    staging = a.command == "stage-many"
    allowed = {"path", "before", "after", "excerpt"} if staging else {"step", "observed"}
    done = []
    seen = set()
    failed = 0
    try:
        for index, item in enumerate(entries, 1):
            try:
                if not isinstance(item, dict) or item.keys() - allowed:
                    raise ValueError("Unexpected manifest fields")
                if staging:
                    if not isinstance(item.get("path"), str) or type(item.get("excerpt", False)) is not bool:
                        raise ValueError("Invalid path or excerpt flag")
                    args = argparse.Namespace(task=a.task, path=item["path"], draft=a.draft,
                                              excerpt=item.get("excerpt", False),
                                              before=file(item["before"]) if "before" in item else None,
                                              after=file(item["after"]))
                    done.append(stage(args, bulk=True))
                else:
                    step = item["step"]
                    if type(step) is not int or step < 1 or step in seen:
                        raise ValueError("Expected a unique positive integer step")
                    seen.add(step)
                    failed += verify(argparse.Namespace(task=a.task, step=step,
                                                        observed=file(item["observed"])), bulk=True)
            except (OSError, ValueError, KeyError) as error:
                print(f"Item {index}: {error}", file=sys.stderr)
                if staging:
                    return 2
                failed += 1
    finally:
        if done:
            rebuild(a.task)
            print(f"{done[0]:04}-{done[-1]:04}", "draft" if a.draft else "pending")
    if not staging:
        print(f"{len(entries) - failed}/{len(entries)} matched")
    return int(bool(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("stage")
    p.add_argument("task", type=Path)
    p.add_argument("path")
    p.add_argument("--before", type=Path)
    p.add_argument("--after", type=Path, required=True)
    p.add_argument("--draft", action="store_true")
    p.add_argument("--excerpt", action="store_true")
    v = commands.add_parser("verify")
    v.add_argument("task", type=Path)
    v.add_argument("step", type=int)
    v.add_argument("--observed", type=Path, required=True)
    for command in ("stage-many", "verify-many", "rebuild"):
        group = commands.add_parser(command)
        group.add_argument("task", type=Path)
        if command != "rebuild":
            group.add_argument("manifest", type=Path)
        if command == "stage-many":
            group.add_argument("--draft", action="store_true")
    args = parser.parse_args()
    try:
        if args.command.endswith("-many"):
            return batch(args)
        if args.command == "rebuild":
            return rebuild(args.task)
        return stage(args) if args.command == "stage" else verify(args)
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
