"""Fail if a token pattern is committed. Reports file and pattern name, never the value.

    python scripts/check_secrets.py                 # all tracked files
    python scripts/check_secrets.py --staged        # lines about to be committed (pre-commit hook)
    python scripts/check_secrets.py --range A..B    # lines added by any commit in the range (CI, pull requests)
"""

import re
import subprocess
import sys

PATTERNS = {
    "Pinterest access token": re.compile(r"pina_[A-Za-z0-9_\-]{20,}"),
    "Pinterest refresh token": re.compile(r"pinr_[A-Za-z0-9._\-]{20,}"),
    "Pinterest credential assigned a literal": re.compile(
        r"PINTEREST_(?:APP_SECRET|ACCESS_TOKEN|REFRESH_TOKEN)[\"']?[ \t]*[:=][ \t]*[\"']?[A-Za-z0-9]{24,}"),
    "GitHub token": re.compile(r"github_pat_[A-Za-z0-9_]{40,}|ghp_[A-Za-z0-9]{36}"),
}
FORBIDDEN_FILE = re.compile(r"(^|/)pinterest_token[^/]*\.json$")


def scan_text(text):
    return [name for name, rx in PATTERNS.items() if rx.search(text)]


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def scan_files():
    findings = []
    for path in git("ls-files", "-z").split("\0"):
        if not path:
            continue
        if FORBIDDEN_FILE.search(path):
            findings.append(f"{path}: token state file")
        try:
            with open(path, "rb") as handle:
                lines = handle.read().decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        findings += [f"{path}:{n}: {name}" for n, line in enumerate(lines, 1) for name in scan_text(line)]
    return findings


def scan_patch(patch):
    findings, path = [], "?"
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
            if FORBIDDEN_FILE.search(path):
                findings.append(f"{path}: token state file")
        elif line.startswith("+"):
            findings += [f"{path}: {name}" for name in scan_text(line[1:])]
    return findings


def main(argv):
    if argv[:1] == ["--staged"]:
        findings = scan_patch(git("diff", "--cached", "--unified=0"))
    elif argv[:1] == ["--range"]:
        findings = scan_patch(git("log", "-p", "--unified=0", "--format=commit %h", argv[1]))
    else:
        findings = scan_files()
    for finding in findings:
        print(finding)
    if findings:
        print(f"{len(findings)} possible secret(s). Remove them; if one was pushed, revoke it.")
        return 1
    print("No token patterns found.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
