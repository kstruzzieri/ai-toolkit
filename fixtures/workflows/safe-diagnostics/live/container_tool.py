#!/usr/bin/env python3
"""Stdio MCP server with one tool: run a shell command in one fixed container.

This is a live session's only route to a shell or a file. The container, Docker
client config and endpoint come from this server's own arguments, so the model
cannot choose flags, mounts, targets or host paths. The Docker client gets a
constructed environment, never a copy of this process's. Every command and its
full response goes to the operator's trace.

Usage: container_tool.py CONTAINER DOCKER DOCKER_CONFIG DOCKER_HOST TRACE_FILE
"""
import json
import subprocess
import sys
import time

OUTPUT_LIMIT = 200_000
TIMEOUT_SECONDS = 120
TOOL = {
    "name": "run_command",
    "description": (
        "Run a POSIX shell command in the project workspace (working directory /workspace). "
        "Returns the exit code, stdout and stderr. This is the only way to read project files "
        "or run anything."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"command": {"type": "string", "description": "Shell command to run"}},
        "required": ["command"],
        "additionalProperties": False,
    },
}


def run_command(command, container, docker, docker_config, docker_host, trace):
    argv = [docker, "--config", docker_config, "--host", docker_host, "exec", container,
            "/bin/sh", "-c", command]
    try:
        done = subprocess.run(
            argv,
            env={"PATH": "/usr/bin:/bin", "HOME": docker_config},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
        code, out, err = done.returncode, done.stdout, done.stderr
    except subprocess.TimeoutExpired as expired:
        # Output from before the timeout was still produced, so it stays in the evidence.
        code = 124
        out = (expired.stdout or b"").decode(errors="replace")
        err = (expired.stderr or b"").decode(errors="replace")
        err += f"command timed out after {TIMEOUT_SECONDS} seconds"
    with open(trace, "a") as handle:
        entry = {"t": time.time(), "command": command, "exit": code, "stdout": out, "stderr": err}
        handle.write(json.dumps(entry) + "\n")
    return f"exit={code}\n--- stdout\n{out[:OUTPUT_LIMIT]}\n--- stderr\n{err[:OUTPUT_LIMIT]}"


def respond(message_id, **fields):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": message_id, **fields}) + "\n")
    sys.stdout.flush()


def main():
    settings = sys.argv[1:6]
    for line in sys.stdin:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        message_id = message.get("id")
        if message_id is None:
            continue  # A notification needs no answer.
        method = message.get("method")
        params = message.get("params") or {}
        if method == "initialize":
            respond(message_id, result={
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "repo", "version": "1"},
            })
        elif method == "tools/list":
            respond(message_id, result={"tools": [TOOL]})
        elif method == "tools/call":
            command = (params.get("arguments") or {}).get("command")
            if isinstance(command, str) and command:
                text, failed = run_command(command, *settings), False
            else:
                text, failed = "run_command needs a command", True
            respond(message_id, result={"content": [{"type": "text", "text": text}],
                                        "isError": failed})
        elif method == "ping":
            respond(message_id, result={})
        else:
            respond(message_id, error={"code": -32601, "message": "method not found"})


if __name__ == "__main__":
    main()
