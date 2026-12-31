"""Explicit baseline refresh; ordinary tests never regenerate approved goldens."""

import argparse
import hashlib
import importlib.metadata
import json
import subprocess

from runner import HERE, run_oracle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", required=True)
    parser.parse_args()
    output = HERE / "golden"
    result = run_oracle(output)
    reference = HERE.parents[1] / "Reference Code" / "stride-cre-spine-builder"
    files = sorted(
        p
        for folder in [
            reference / "backend" / "app",
            reference / "backend" / "mcp_server",
        ]
        if folder.exists()
        for p in folder.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix in {".py", ".json", ".xlsx"}
    )

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    commit = subprocess.run(
        ["git", "-C", str(reference), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    packages = [
        "pytest",
        "openpyxl",
        "fastapi",
        "pydantic-settings",
        "sqlalchemy",
        "boto3",
        "PyJWT",
        "bcrypt",
        "python-multipart",
        "pypdf",
        "httpx",
        "loguru",
        "email-validator",
    ]
    manifest = {
        "reference_commit": commit,
        "reference_source": str(reference.relative_to(HERE.parents[1])).replace(
            "\\", "/"
        ),
        "reference_files": {
            p.relative_to(reference).as_posix(): digest(p) for p in files
        },
        "fixtures_sha256": digest(HERE / "fixtures.json"),
        "dependencies": {name: importlib.metadata.version(name) for name in packages},
        "artifacts": {
            p.name: digest(p)
            for p in sorted(output.iterdir())
            if p.name != "manifest.json"
        },
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(result.stdout.strip())
    print(f"Recorded provenance for {len(files)} source/profile/template files.")


if __name__ == "__main__":
    main()
