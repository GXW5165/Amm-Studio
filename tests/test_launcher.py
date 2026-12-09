import os
from pathlib import Path
import shutil
import subprocess

import pytest


def test_posix_launcher(tmp_path):
    if os.name == "nt":
        git = shutil.which("git")
        shell = Path(git).resolve().parents[1] / "bin/sh.exe" if git else None
    else:
        shell = shutil.which("sh")
    if not shell or not Path(shell).is_file():
        pytest.skip("需要 POSIX shell 验证启动脚本")

    launcher = tmp_path / "start-lab.sh"
    shutil.copyfile(Path(__file__).resolve().parents[1] / launcher.name, launcher)
    interpreter = tmp_path / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.write_bytes(b'#!/bin/sh\nprintf "%s\\n" "$@"\n')
    interpreter.chmod(0o755)
    env = {**os.environ, "AMM_DATABASE_URL": "sqlite:///test.db", "AMM_PORT": "18765",
           "AMM_THREADS": "2", "AMM_TRUST_PROXY": "0", "AMM_HOST": "127.0.0.1"}

    def run():
        return subprocess.run([shell, launcher.as_posix()], env=env, capture_output=True,
                              text=True, encoding="utf-8")

    assert run().returncode != 0
    index = tmp_path / "frontend/dist/index.html"
    index.parent.mkdir(parents=True)
    index.touch()
    direct = run()
    assert direct.returncode == 0, direct.stderr
    assert direct.stdout.splitlines() == ["-m", "waitress", "--host=127.0.0.1", "--port=18765",
                                          "--threads=2", "--call", "src.api:create_app"]
    env["AMM_TRUST_PROXY"] = "1"
    proxied = run()
    assert proxied.returncode == 0
    assert "--trusted-proxy=127.0.0.1" in proxied.stdout.splitlines()
    assert "--trusted-proxy-headers=x-forwarded-for" in proxied.stdout.splitlines()
    env["AMM_PORT"] = "65536"
    assert run().returncode != 0
