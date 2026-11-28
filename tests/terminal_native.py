"""Exercise the generated Terminal menu against macOS Terminal and Apple Events."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


binary = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix="demio-terminal-smoke-") as directory:
    root = Path(directory)
    demo = root / "example"
    environment = {
        **os.environ,
        "DEMIO_HOME": str(root / "product"),
        "DEMIO_CONFIG": str(root / "config.toml"),
        "DEMIO_RUNTIME_DIR": str(root / "runtime"),
    }
    subprocess.run([binary, "init", demo], env=environment, check=True, timeout=15)
    manifest = demo / "scenarios/terminal-menu/scenario.json"
    scenario = json.loads(manifest.read_text())["id"]
    subprocess.run([binary, "register", manifest], env=environment, check=True, timeout=15)
    subprocess.run(
        [binary, "run", scenario, "--auto"], env=environment, check=True, timeout=60
    )
