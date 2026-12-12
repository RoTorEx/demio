"""Exercise the actual stdio service against an isolated, immutable registry."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def request(method, **params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def call(name, **args):
    return request("tools/call", name=name, arguments=args)


def content(response):
    assert not response["result"]["isError"]
    return json.loads(response["result"]["content"][0]["text"])


with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    registry = root / "config.toml"
    manifest = root / "private-path.json"
    binary = Path(sys.argv[1]).resolve()

    def send(*messages):
        wire = "".join((m if isinstance(m, str) else json.dumps(m)) + "\n" for m in messages)
        env = dict(os.environ, HOME=d, DEMIO_HOME=d, DEMIO_CONFIG=str(registry))
        result = subprocess.run([binary, "mcp"], input=wire, cwd=d, env=env,
                                text=True, capture_output=True, timeout=10, check=True)
        assert not result.stderr
        for sensitive in [d, "private-path", "PRIVATE_SENTINEL", "adapter.py"]:
            assert sensitive not in result.stdout
        return [json.loads(line) for line in result.stdout.splitlines()]

    init, catalog, empty = send(
        request("initialize", protocolVersion="2025-06-18", capabilities={},
                clientInfo={"name": "test", "version": "1"}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        request("tools/list"), call("demio_list"))
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert [t["name"] for t in catalog["result"]["tools"]] == ["demio_list", "demio_validate"]
    assert content(empty) == {"scenarios": [], "next_offset": None}
    assert not list(root.iterdir())

    (root / "adapter.py").write_text("open('ran', 'w').close()\n")
    manifest.write_text(json.dumps({
        "schema_version": 1, "id": "case00", "name": "Example", "workspace": ".",
        "adapter": [sys.executable, "adapter.py"],
        "steps": [{"id": "one", "title": "First", "role": "Presenter",
                   "say": "PRIVATE_SENTINEL", "timeout_seconds": 1}]
    }))
    registry.write_text("".join(
        f'[channels.case{i:02}]\nname="Example"\nmanifest={json.dumps(str(manifest))}\n'
        for i in range(26)))
    before = {p: p.read_bytes() for p in root.iterdir()}
    first, last, ok, wrong, missing = send(
        call("demio_list"), call("demio_list", offset=25),
        call("demio_validate", id="case00"), call("demio_validate", id="case01"),
        call("demio_validate", id="unknown"))
    assert len(content(first)["scenarios"]) == 25 and content(first)["next_offset"] == 25
    assert content(last) == {"scenarios": [{"id": "case25", "name": "Example"}], "next_offset": None}
    assert content(ok) == {"id": "case00", "steps": 1, "valid": True}
    assert all(r["result"]["isError"] for r in (wrong, missing))
    errors = send("{", "x" * 70000, call("demio_validate", id="../file"),
                  call("demio_validate", id="case00", path="file"),
                  call("demio_run"), call("demio_list", offset=-1), request("ping"))
    assert [r["error"]["code"] for r in errors[:-1]] == [-32700, -32600] + [-32602] * 4
    assert errors[-1]["result"] == {}
    assert {p: p.read_bytes() for p in root.iterdir()} == before
    manifest.unlink()
    assert send(call("demio_validate", id="case00"))[0]["result"]["isError"]
    registry.write_text(registry.read_text().replace("case00", "x" * 65))
    clean, invalid = send(call("demio_list"), call("demio_list", offset=25))
    assert content(clean)["next_offset"] == 25
    assert invalid["result"]["isError"]
    registry.write_text("PRIVATE_SENTINEL = ")
    assert send(call("demio_list"))[0]["result"]["isError"]
print("Demio MCP passed read-only stdio checks")
