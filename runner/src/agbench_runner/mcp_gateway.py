"""Forward Agent MCP connections through the host to workload containers."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets

from agbench_runner.agent import AgentConfig, MCP_MOUNT_PATH
from agbench_runner.workload import Workload


CONTAINER_NAME_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*$"
)
DEFAULT_HANDSHAKE_TIMEOUT = 10.0
DEFAULT_SHUTDOWN_TIMEOUT = 5.0
MAX_HANDSHAKE_BYTES = 16 * 1024


class McpGatewayError(RuntimeError):
    """Indicate an MCP gateway configuration or lifecycle failure."""


@dataclass(frozen=True, slots=True)
class McpGatewayRoute:
    """Store a host-trusted node execution target."""

    node_id: str
    container: str
    command: tuple[str, ...]
    workspace: str
    environment: tuple[tuple[str, str], ...]


def create_mcp_gateway_routes(
    workload: Workload,
    agent: AgentConfig,
    containers: Mapping[str, str],
) -> tuple[McpGatewayRoute, ...]:
    """Bind workload nodes to host-controlled Docker targets.

    Args:
        workload: Validated workload declaration.
        agent: Validated architecture declaration providing the MCP bundle command.
        containers: Complete mapping from node IDs to running container names.

    Returns:
        Trusted routes in workload node order.

    Raises:
        McpGatewayError: The mapping is incomplete or contains unknown or invalid
            containers.
    """

    expected = {node.id for node in workload.environments}
    actual = set(containers)
    missing = expected - actual
    unknown = actual - expected

    if missing:
        raise McpGatewayError(
            "missing containers for nodes: "
            + ", ".join(sorted(missing)),
        )
    if unknown:
        raise McpGatewayError(
            "unknown container nodes: "
            + ", ".join(sorted(unknown)),
        )

    routes: list[McpGatewayRoute] = []
    used_containers: set[str] = set()

    for node in workload.environments:
        container = containers[node.id]
        if (
            not isinstance(container, str)
            or not CONTAINER_NAME_PATTERN.fullmatch(container)
        ):
            raise McpGatewayError(
                f"invalid container name for node {node.id}: {container}",
            )
        if container in used_containers:
            raise McpGatewayError(
                "each node must use a distinct container",
            )
        used_containers.add(container)
        routes.append(
            McpGatewayRoute(
                node_id=node.id,
                container=container,
                command=(
                    str(PurePosixPath(MCP_MOUNT_PATH) / agent.mcp.command[0]),
                    *agent.mcp.command[1:],
                ),
                workspace=node.workspace,
                environment=(
                    ("AGBENCH_WORKSPACE_ROOT", node.workspace),
                    ("PI_OFFLINE", "1"),
                ),
            )
        )

    return tuple(routes)


class McpGateway:
    """Manage a per-attempt Unix socket gateway for MCP byte streams.

    The Agent submits only a capability and node ID. The gateway uses host-trusted
    routes to start `docker exec` and transparently forward MCP stdio bytes.
    """

    def __init__(
        self,
        socket_path: str | Path,
        routes: tuple[McpGatewayRoute, ...],
        *,
        token: str | None = None,
        handshake_timeout: float = DEFAULT_HANDSHAKE_TIMEOUT,
        shutdown_timeout: float = DEFAULT_SHUTDOWN_TIMEOUT,
    ) -> None:
        resolved = Path(socket_path).resolve()
        if not resolved.parent.is_dir():
            raise McpGatewayError(
                f"gateway socket parent does not exist: {resolved.parent}",
            )
        if not routes:
            raise McpGatewayError("gateway requires at least one route")
        route_mapping = {route.node_id: route for route in routes}
        if len(route_mapping) != len(routes):
            raise McpGatewayError("gateway route node IDs must be unique")
        selected_token = token if token is not None else secrets.token_urlsafe(32)
        if not isinstance(selected_token, str) or not selected_token.strip():
            raise McpGatewayError("gateway token must be a non-empty string")
        if handshake_timeout <= 0 or shutdown_timeout <= 0:
            raise McpGatewayError("gateway timeouts must be positive")

        self._socket_path = resolved
        self._routes = route_mapping
        self._token = selected_token
        self._handshake_timeout = handshake_timeout
        self._shutdown_timeout = shutdown_timeout
        self._server: asyncio.AbstractServer | None = None
        self._connections: set[asyncio.Task[None]] = set()

    @property
    def socket_path(self) -> Path:
        """Return the Unix socket path on the host filesystem."""

        return self._socket_path

    @property
    def token(self) -> str:
        """Return the gateway capability token for the current attempt."""

        return self._token

    async def __aenter__(self) -> "McpGateway":
        """Start the gateway and create its Unix socket."""

        if self._server is not None:
            raise McpGatewayError("gateway is already running")
        if os.path.lexists(self._socket_path):
            raise McpGatewayError(
                f"gateway socket already exists: {self._socket_path}",
            )
        try:
            self._server = await asyncio.start_unix_server(
                self._accept,
                path=self._socket_path,
                limit=MAX_HANDSHAKE_BYTES,
            )
            self._socket_path.chmod(0o666)
        except OSError as error:
            self._server = None
            raise McpGatewayError(
                f"cannot start MCP gateway: {self._socket_path}",
            ) from error
        return self

    async def __aexit__(self, *args: object) -> None:
        """Revoke the capability and stop all active routes."""

        server = self._server
        self._server = None
        if server is not None:
            server.close()
            await server.wait_closed()

        tasks = tuple(self._connections)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        try:
            self._socket_path.unlink(missing_ok=True)
        except OSError as error:
            raise McpGatewayError(
                f"cannot remove MCP gateway socket: {self._socket_path}",
            ) from error

    def _accept(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        task = asyncio.create_task(self._serve_connection(reader, writer))
        self._connections.add(task)
        task.add_done_callback(self._connections.discard)

    async def _serve_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        process: asyncio.subprocess.Process | None = None
        try:
            route = await self._read_handshake(reader)
            environment_arguments = [
                argument
                for name, value in route.environment
                for argument in ("--env", f"{name}={value}")
            ]
            process = await asyncio.create_subprocess_exec(
                "docker",
                "exec",
                "--interactive",
                "--workdir",
                route.workspace,
                *environment_arguments,
                route.container,
                *route.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            if (
                process.stdin is None
                or process.stdout is None
                or process.stderr is None
            ):
                raise McpGatewayError("docker exec pipes are unavailable")

            input_task = asyncio.create_task(
                self._copy_to_process(reader, process.stdin)
            )
            output_task = asyncio.create_task(
                self._copy_to_socket(process.stdout, writer)
            )
            stderr_task = asyncio.create_task(process.stderr.read())

            await process.wait()
            await output_task
            if not input_task.done():
                input_task.cancel()
            await asyncio.gather(input_task, stderr_task, return_exceptions=True)
        except (McpGatewayError, asyncio.TimeoutError, json.JSONDecodeError):
            pass
        except asyncio.CancelledError:
            raise
        finally:
            if process is not None and process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(
                        process.wait(), timeout=self._shutdown_timeout
                    )
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()
            writer.close()
            await writer.wait_closed()

    async def _read_handshake(
        self,
        reader: asyncio.StreamReader,
    ) -> McpGatewayRoute:
        line = await asyncio.wait_for(
            reader.readline(), timeout=self._handshake_timeout
        )
        if not line or len(line) > MAX_HANDSHAKE_BYTES or not line.endswith(b"\n"):
            raise McpGatewayError("invalid gateway handshake framing")
        value = json.loads(line)
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise McpGatewayError("invalid gateway handshake")
        token = value.get("token")
        node_id = value.get("node")
        if not isinstance(token, str) or not hmac.compare_digest(token, self._token):
            raise McpGatewayError("invalid gateway capability")
        if not isinstance(node_id, str) or node_id not in self._routes:
            raise McpGatewayError("unknown gateway node")
        return self._routes[node_id]

    @staticmethod
    async def _copy_to_process(
        reader: asyncio.StreamReader,
        target: asyncio.StreamWriter,
    ) -> None:
        try:
            while chunk := await reader.read(64 * 1024):
                target.write(chunk)
                await target.drain()
        finally:
            target.close()
            await target.wait_closed()

    @staticmethod
    async def _copy_to_socket(
        source: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        while chunk := await source.read(64 * 1024):
            writer.write(chunk)
            await writer.drain()
