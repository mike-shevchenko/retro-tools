#!/usr/bin/env python3
"""Drive a local eCat3 MCP server for the current investigation."""

# Written with the help of Kimi.

import argparse
import base64
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(os.environ.get("ECAT3_ROOT", "C:/github/forks/ecat3"))
EXE = ROOT / "src/cmake-build-headless/eCat3-headless.exe"
DEPLOY = ROOT / "deploy"


class Client:
    def __init__(self):
        self.process = subprocess.Popen(
            [str(EXE), "--mcp", "--workdir", str(DEPLOY), "--no-sound"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1)
        self.lines = queue.Queue()
        self.reader = threading.Thread(target=self.read_stdout, daemon=True)
        self.reader.start()
        self.next_id = 1

    def read_stdout(self):
        for line in self.process.stdout:
            self.lines.put(json.loads(line))

    def request(self, method, params=None):
        ident = self.next_id
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            message["params"] = params
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        while True:
            response = self.lines.get()
            if response.get("id") == ident:
                return response

    def initialize(self):
        result = self.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "local-agat-test", "version": "1"},
        })
        self.process.stdin.write(json.dumps({
            "jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.process.stdin.flush()
        return result

    def tool(self, name, arguments=None):
        return self.request("tools/call", {
            "name": name, "arguments": arguments or {},
        })

    def close(self):
        if self.process.poll() is not None:
            return
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)


def print_response(response, screenshot=None):
    if "error" in response:
        print(json.dumps(response["error"], ensure_ascii=False))
        return
    result = response.get("result", {})
    for item in result.get("content", []):
        if item.get("type") == "text":
            print(item.get("text", ""))
        elif item.get("type") == "image" and screenshot:
            Path(screenshot).write_bytes(base64.b64decode(item["data"]))
            print(f"Screenshot: {screenshot}")
    if not result.get("content"):
        print(json.dumps(result, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(DEPLOY / "computers/agat/Agat-7.cfg"))
    parser.add_argument("--run", action="append", default=[])
    parser.add_argument("--run-file")
    parser.add_argument("--describe")
    parser.add_argument("--screenshot")
    parser.add_argument("--timeout", type=int, default=120000)
    args = parser.parse_args()
    if args.run_file:
        args.run.append(Path(args.run_file).read_text(encoding="utf-8"))
    client = Client()
    try:
        print_response(client.initialize())
        print_response(client.tool("ecat_machine", {"config": args.config}))
        if args.describe:
            print_response(client.tool("ecat_describe", {"device": args.describe}))
        for commands in args.run:
            print_response(client.tool("ecat_run", {
                "commands": commands, "timeout_ms": args.timeout,
            }))
        if args.screenshot:
            print_response(client.tool("ecat_screenshot"), args.screenshot)
    finally:
        client.close()


if __name__ == "__main__":
    main()
