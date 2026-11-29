"""Exercise the generated menu and sample file against macOS Terminal and Apple Events."""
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
    output = root / "sample files"
    output.mkdir()
    for variant in ("terminal-menu", "mac-file"):
        manifest = demo / "scenarios" / variant / "scenario.json"
        document = json.loads(manifest.read_text())
        if variant == "mac-file":
            document["parameters"]["directory"] = str(output)
            manifest.write_text(json.dumps(document))
        subprocess.run([binary, "register", manifest], env=environment, check=True, timeout=15)
        subprocess.run([binary, "run", document["id"], "--auto"], env=environment, check=True, timeout=90)
    samples = list(output.glob("demio-*.txt"))
    assert len(samples) == 1 and samples[0].read_text() == "Hello Demio :D\n"
