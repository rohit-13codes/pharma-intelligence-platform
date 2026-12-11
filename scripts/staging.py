"""Operate the loopback PIAP Compose project without changing host security settings."""
import argparse
import os
from pathlib import Path
import platform
import secrets
import shutil
import ssl
import subprocess
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAMES = ("pg_admin_password", "database_owner_password", "database_runtime_password",
                "auth_signing_key", "mail_token_key")


def host_readiness():
    print(f"Host: {platform.platform()}")
    print(f"Workspace free space: {shutil.disk_usage(ROOT).free / 2**30:.1f} GiB")
    for name in ("docker", "wsl", "pg_isready", "python", "node", "git"):
        print(f"{name}: {'available' if shutil.which(name) else 'unavailable'}")
    if shutil.which("wsl"):
        result = subprocess.run(["wsl", "--list", "--quiet"], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False)
        print(f"WSL distribution query exit code: {result.returncode}")
    if shutil.which("pg_isready"):
        subprocess.run(["pg_isready", "-h", "127.0.0.1", "-p", "55432"], check=False)


def initialize(directory):
    path = (ROOT / directory).resolve()
    private = (ROOT / ".local").resolve()
    if path == private or not path.is_relative_to(private):
        raise SystemExit("Choose a new staging secret directory under .local.")
    path.mkdir(parents=True, mode=0o700)
    for name in SECRET_NAMES:
        with (path / name).open("x", encoding="ascii") as stream:
            stream.write(secrets.token_urlsafe(48))
        # On Linux the parent is private and Compose maps the mounted file into non-root services.
        if os.name != "nt":
            (path / name).chmod(0o444)
    print("Staging secrets created under the ignored .local directory.")


def compose(options):
    docker = shutil.which("docker")
    if not docker:
        raise SystemExit("Docker CLI is unavailable.")
    command = [docker, "compose", "--env-file", str(options.env_file), "-f", "deployment/compose.yaml"]
    subprocess.run([docker, "compose", "version"], check=True)
    subprocess.run([docker, "info", "--format", "{{.ServerVersion}}"], check=True)
    actions = {"check": ["config", "--quiet"], "start": ["up", "--build", "--detach", "--wait"],
               "stop": ["stop"]}
    subprocess.run(command + actions[options.action], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("host", "secrets", "check", "start", "stop", "health"))
    parser.add_argument("--env-file", type=Path, default=Path(".local/staging.env"))
    parser.add_argument("--secrets-directory", type=Path, default=Path(".local/staging-secrets"))
    parser.add_argument("--ca", type=Path)
    options = parser.parse_args()
    if options.action == "host":
        host_readiness()
    elif options.action == "secrets":
        initialize(options.secrets_directory)
    elif options.action == "health":
        if not options.ca:
            parser.error("Supply the staging CA certificate with --ca.")
        context = ssl.create_default_context(cafile=str(options.ca))
        with urlopen("https://localhost:8443/api/health", context=context, timeout=5) as response:
            print(response.read(1024).decode("utf-8"))
    else:
        compose(options)


if __name__ == "__main__":
    main()
