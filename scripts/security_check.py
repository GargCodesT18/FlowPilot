"""Run the installed Codex Security MCP with ai-backend in the child PATH only."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = (
    Path.home() / ".codex/plugins/cache/openai-curated-remote/codex-security/0.1.34"
)
SCOPE = "src/flowpilot"


def call(name: str, arguments: dict) -> dict:
    prefix = Path(sys.prefix)
    node = shutil.which("node")
    if prefix.name != "ai-backend" or sys.version_info[:2] != (3, 11) or not node:
        raise RuntimeError("Use ai-backend Python 3.11 and installed Node")
    # Do not inherit service credentials. Keep the local workbench in ignored storage.
    home = ROOT / ".local/security"
    home.mkdir(parents=True, exist_ok=True)
    env = {
        k: os.environ[k]
        for k in (
            "SystemRoot",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "COMSPEC",
            "PATHEXT",
            "LOCALAPPDATA",
        )
        if k in os.environ
    }
    env.update(
        PATH=os.pathsep.join(
            [
                str(prefix),
                str(prefix / "Scripts"),
                str(prefix / "Library/bin"),
                os.environ["PATH"],
            ]
        ),
        CODEX_HOME=str(home),
        CODEX_SQLITE_HOME=str(home),
        CODEX_MCP_NODE_PATH=node,
    )
    messages: list[dict] = [
        {
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "flowpilot", "version": "1"},
            },
        },
        {"method": "notifications/initialized"},
        {
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    ]
    with subprocess.Popen(
        [node, str(PLUGIN / "mcp/server.mjs"), "--stdio"],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf8",
    ) as server:
        assert server.stdin and server.stdout
        for message in messages:
            server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            server.stdin.flush()
            if "id" not in message:
                continue
            for line in server.stdout:
                reply = json.loads(line)
                if reply.get("id") == message["id"]:
                    break
            else:
                raise RuntimeError("Scanner closed the connection")
        server.stdin.close()
        return reply["result"]


if __name__ == "__main__":
    result = call(
        "inspect_codex_security_setup",
        {"mode": "standard", "scope": SCOPE, "targetPath": str(ROOT)},
    )
    if result.get("isError"):
        raise SystemExit("Scanner setup failed")
    print("Codex Security setup passed for", SCOPE)
