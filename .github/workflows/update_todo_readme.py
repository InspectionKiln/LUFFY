#!/usr/bin/env python3
"""Temporary helper: synchronize README TODO entries for main-to-dev Python changes."""
from __future__ import annotations

import pathlib
import re
import subprocess

ROOT = pathlib.Path(".")
README = ROOT / "README.md"
TITLE = "### 📝 Complete TODO List"

ITEM_RE = re.compile(
    r"^- \[ \] \*\*(?P<path>.+?):(?P<line>\d+)\*\* - (?P<msg>.*)$"
)
TODO_RE = re.compile(
    r"#\s*TODO\s*(?:\((?P<author>[^)]*)\))?\s*:?\s*(?P<text>.*)$"
)


def run_git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True)


def extract_todos(path: pathlib.Path) -> list[dict[str, object]]:
    todos: list[dict[str, object]] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return todos

    for line_number, line in enumerate(lines, start=1):
        hash_position = line.find("#")
        if hash_position < 0:
            continue
        match = TODO_RE.search(line[hash_position:])
        if not match:
            continue
        author = (match.group("author") or "").strip()
        message = (match.group("text") or "").strip()
        if author:
            message = f"({author}) {message}".strip()
        if not message:
            message = f"({author})" if author else "TODO"
        todos.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "line": line_number,
                "message": message,
            }
        )
    return todos


def main() -> None:
    readme_text = README.read_text(encoding="utf-8")
    title_start = readme_text.index(TITLE)
    section_start = title_start + len(TITLE)
    next_heading = re.search(r"\n## ", readme_text[section_start:])
    if next_heading is None:
        raise RuntimeError("Could not find the end of the Complete TODO List section")
    section_end = section_start + next_heading.start()
    section = readme_text[section_start:section_end]

    records: list[dict[str, object]] = []
    for raw_line in section.splitlines():
        match = ITEM_RE.match(raw_line.strip())
        if match:
            records.append(
                {
                    "path": match.group("path"),
                    "line": int(match.group("line")),
                    "message": match.group("msg"),
                }
            )

    run_git("fetch", "origin", "main:refs/remotes/origin/main", "--depth=1")
    diff_output = run_git(
        "diff",
        "--name-only",
        "origin/main...HEAD",
        "--",
        ":(glob)**/*.py",
    )
    changed_files = [
        path
        for path in diff_output.splitlines()
        if path.endswith(".py") and not path.startswith(".github/")
    ]
    print(f"Changed Python files since main: {changed_files}")

    all_todos: dict[str, list[dict[str, object]]] = {}
    for py_file in ROOT.rglob("*.py"):
        relative = py_file.relative_to(ROOT).as_posix()
        if relative.startswith(".git/") or relative.startswith(".github/"):
            continue
        all_todos[relative] = extract_todos(py_file)
    print(
        "Scanned Python files: "
        f"{len(all_todos)}; TODO comments: {sum(len(items) for items in all_todos.values())}"
    )

    changed_set = set(changed_files)
    records = [record for record in records if record["path"] not in changed_set]
    for changed_file in changed_files:
        records.extend(all_todos.get(changed_file, []))

    records.sort(key=lambda record: (str(record["path"]), int(record["line"])))

    section_lines = section.splitlines(keepends=True)
    item_indexes = [
        index
        for index, line in enumerate(section_lines)
        if ITEM_RE.match(line.strip())
    ]
    if not item_indexes:
        raise RuntimeError("No existing TODO items found in README section")
    first_index = item_indexes[0]
    last_index = item_indexes[-1]
    new_items = [
        f"- [ ] **{record['path']}:{record['line']}** - {record['message']}\n"
        for record in records
    ]
    updated_section = "".join(
        section_lines[:first_index]
        + new_items
        + section_lines[last_index + 1 :]
    )
    updated_readme = readme_text[:section_start] + updated_section + readme_text[section_end:]

    if updated_readme == readme_text:
        print("README TODO section already up to date")
        return

    README.write_text(updated_readme, encoding="utf-8")
    print(f"Updated README TODO section with {len(records)} items")
    for record in records:
        if record["path"] in changed_set:
            print(
                f"{record['path']}:{record['line']} - {record['message']}"
            )


if __name__ == "__main__":
    main()
