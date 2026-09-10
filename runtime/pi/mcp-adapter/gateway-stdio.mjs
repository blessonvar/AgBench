#!/usr/bin/env node

import net from "node:net";


const [socketPath, token, nodeId] = process.argv.slice(2);

if (!socketPath || !token || !nodeId) {
	console.error(
		"usage: gateway-stdio.mjs <socket-path> <token> <node-id>",
	);
	process.exit(2);
}

const socket = net.createConnection(socketPath);

socket.once("connect", () => {
	socket.write(`${JSON.stringify({
		schema_version: 1,
		token,
		node: nodeId,
	})}\n`);
	process.stdin.pipe(socket);
	socket.pipe(process.stdout);
});

socket.on("error", (error) => {
	console.error(`AgBench MCP gateway connection failed: ${error.message}`);
	process.exitCode = 1;
});

socket.on("close", () => {
	if (!process.stdin.destroyed) {
		process.stdin.destroy();
	}
});
