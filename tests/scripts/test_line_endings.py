"""Every tracked file checks out with LF line endings, whatever the platform.

Git for Windows defaults to core.autocrlf=true. Git Bash tolerates the CRLF scripts
that produces, but other bash does not: against such a checkout, macOS bash exits 127
on the installer, and so would bash under WSL or a dev container. The installer also
copies starter/ as checked out, so a CRLF checkout records a CRLF upgrade baseline.
"""
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_every_tracked_file_checks_out_with_lf():
    files = subprocess.run(["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True,
                           check=True).stdout
    out = subprocess.run(["git", "check-attr", "-z", "--stdin", "eol"], cwd=REPO_ROOT,
                         input=files, capture_output=True, check=True).stdout.decode()
    fields = out.split("\0")[:-1]
    eol = {fields[i]: fields[i + 2] for i in range(0, len(fields), 3)}

    assert eol
    assert {path: value for path, value in eol.items() if value != "lf"} == {}
