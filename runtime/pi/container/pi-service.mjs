/** Idle PID 1 for a long-lived AgBench Agent service container. */

const keepAlive = setInterval(() => {}, 2 ** 30);

function shutdown() {
	clearInterval(keepAlive);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
