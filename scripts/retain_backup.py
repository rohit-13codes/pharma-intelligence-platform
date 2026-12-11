"""Seal verified backups with age and exchange them through a provisioned storage directory."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

MEMBERS = {"database.dump", "database.json", "audit.json"}


def run_age(arguments, source, target):
    subprocess.run([os.environ.get("PIAP_AGE", "age"), *arguments],
                   stdin=source, stdout=target, check=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_backup(archive, manifest):
    evidence = json.loads(manifest.read_text(encoding="utf-8"))
    if digest(archive) != evidence["archive_sha256"]:
        raise ValueError("Archive checksum mismatch")


def publish(options):
    archive = options.archive.resolve()
    manifest = archive.with_suffix(".json")
    inspect_backup(archive, manifest)
    if not options.destination.is_dir():
        raise ValueError("The provisioned storage directory must already exist")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = options.destination / f"piap-{stamp}.tar.age"
    with tempfile.TemporaryFile() as package, tempfile.TemporaryFile() as encrypted:
        with tarfile.open(fileobj=package, mode="w") as bundle:
            bundle.add(archive, arcname="database.dump")
            bundle.add(manifest, arcname="database.json")
            if options.audit:
                bundle.add(options.audit, arcname="audit.json")
        package.seek(0)
        run_age(["--encrypt", "--recipients-file", str(options.recipients)], package, encrypted)
        encrypted.seek(0)
        with output.open("xb") as final:
            shutil.copyfileobj(encrypted, final)
    print(f"Published encrypted bundle {output.name} sha256={digest(output)}")


def receive(options):
    if options.destination.exists():
        raise ValueError("Choose a new private recovery directory")
    with options.bundle.open("rb") as ciphertext, tempfile.TemporaryFile() as decrypted:
        if options.sha256 and digest(options.bundle) != options.sha256.lower():
            raise ValueError("Encrypted bundle checksum mismatch")
        run_age(["--decrypt", "--identity", str(options.identity)], ciphertext, decrypted)
        decrypted.seek(0)
        with tarfile.open(fileobj=decrypted, mode="r") as bundle:
            members = bundle.getmembers()
            names = {member.name for member in members}
            if (len(names) != len(members) or names - MEMBERS or
                    not {"database.dump", "database.json"} <= names or
                    not all(member.isfile() for member in members)):
                raise ValueError("Unexpected backup bundle members")
            options.destination.mkdir(mode=0o700)
            for member in members:
                with bundle.extractfile(member) as source, (options.destination / member.name).open("xb") as output:
                    shutil.copyfileobj(source, output)
    inspect_backup(options.destination / "database.dump", options.destination / "database.json")
    print("Bundle decrypted and database archive checksum verified.")


def retention(options):
    backups = sorted(options.destination.glob("piap-*.tar.age"), reverse=True)
    for backup in backups[options.keep:]:
        print(f"Retention candidate: {backup.name}")
    print(f"Keeping {min(len(backups), options.keep)} of {len(backups)} bundles in the retention plan.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    publish_args = actions.add_parser("publish")
    publish_args.add_argument("archive", type=Path)
    publish_args.add_argument("destination", type=Path)
    publish_args.add_argument("--recipients", type=Path, required=True)
    publish_args.add_argument("--audit", type=Path)
    publish_args.add_argument("--status-file", type=Path)
    recovery = actions.add_parser("receive")
    recovery.add_argument("bundle", type=Path)
    recovery.add_argument("destination", type=Path)
    recovery.add_argument("--identity", type=Path, required=True)
    recovery.add_argument("--sha256")
    retention_args = actions.add_parser("retention-plan")
    retention_args.add_argument("destination", type=Path)
    retention_args.add_argument("--keep", type=int, default=14)
    options = parser.parse_args()
    if options.action == "retention-plan" and options.keep < 1:
        parser.error("--keep must be positive")
    state = "failed"
    try:
        {"publish": publish, "receive": receive, "retention-plan": retention}[options.action](options)
        state = "ok"
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"Backup operation failed: {type(error).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        status = getattr(options, "status_file", None)
        if status:
            with tempfile.NamedTemporaryFile(dir=status.parent, delete=False, mode="w", encoding="utf-8") as stream:
                json.dump({"state": state, "updated_at": datetime.now(timezone.utc).isoformat()}, stream)
            os.replace(stream.name, status)


if __name__ == "__main__":
    main()
