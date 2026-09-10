"""Generate Agent-visible runtime configuration for the Pi MCP extension."""

from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import tempfile

from agbench_runner.agent import AgentConfig
from agbench_runner.workload import Workload


class RuntimeConfigError(ValueError):
    """Indicate that runtime MCP configuration cannot be generated safely."""


@dataclass(frozen=True, slots=True)
class RuntimeMcpGateway:
    """Represent a per-attempt MCP gateway accessible to the Agent."""

    socket: str
    token: str

    def to_document(self) -> dict[str, object]:
        """Convert to a JSON-compatible gateway document."""

        return {
            "transport": "unix",
            "socket": self.socket,
            "token": self.token,
        }


@dataclass(frozen=True, slots=True)
class RuntimeMcpNode:
    """Represent an Agent-visible MCP node identity and purpose."""

    id: str
    description: str

    def to_document(self) -> dict[str, object]:
        """Convert to a node document without Docker authority."""

        return {
            "id": self.id,
            "description": self.description,
        }


@dataclass(frozen=True, slots=True)
class RuntimeMcpConfig:
    """Represent the complete runtime configuration for the Pi MCP extension."""

    tools: tuple[str, ...]
    gateway: RuntimeMcpGateway
    nodes: tuple[RuntimeMcpNode, ...]

    def to_document(self) -> dict[str, object]:
        """Convert to a schema version 2 configuration document."""

        return {
            "schema_version": 2,
            "tools": list(self.tools),
            "gateway": self.gateway.to_document(),
            "nodes": [node.to_document() for node in self.nodes],
        }


def create_runtime_mcp_config(
    workload: Workload,
    agent: AgentConfig,
    socket_path: str,
    token: str,
) -> RuntimeMcpConfig:
    """Create runtime configuration without exposing Docker containers or commands.

    Args:
        workload: Workload validated by `load_workload()`.
        agent: Agent declaration providing the exact MCP tool inventory.
        socket_path: Absolute Unix socket path visible inside the Agent container.
        token: Nonempty gateway capability for the current attempt.

    Returns:
        A schema version 2 configuration preserving architecture tool and task node
        order.

    Raises:
        RuntimeConfigError: The gateway endpoint or capability is invalid.
    """

    if (
        not isinstance(socket_path, str)
        or not socket_path
        or not PurePosixPath(socket_path).is_absolute()
    ):
        raise RuntimeConfigError(
            "MCP gateway socket must be an absolute POSIX path",
        )
    if not isinstance(token, str) or not token.strip():
        raise RuntimeConfigError(
            "MCP gateway token must be a non-empty string",
        )

    return RuntimeMcpConfig(
        tools=agent.mcp.tools,
        gateway=RuntimeMcpGateway(
            socket=socket_path,
            token=token,
        ),
        nodes=tuple(
            RuntimeMcpNode(
                id=node.id,
                description=node.description,
            )
            for node in workload.environments
        ),
    )


def write_runtime_mcp_config(
    config: RuntimeMcpConfig,
    output_path: str | Path,
) -> Path:
    """Atomically write runtime MCP configuration JSON.

    Args:
        config: Runtime MCP configuration to write.
        output_path: Target path for `mcp-nodes.json`.

    Returns:
        The absolute path of the written file.

    Raises:
        RuntimeConfigError: The parent directory is absent or the file is unwritable.
    """

    resolved_output_path = Path(output_path).resolve()
    parent = resolved_output_path.parent

    if not parent.is_dir():
        raise RuntimeConfigError(
            "runtime config parent directory "
            f"does not exist: {parent}",
        )

    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=parent,
            prefix=f".{resolved_output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(
                config.to_document(),
                temporary_file,
                indent=2,
                ensure_ascii=False,
            )
            temporary_file.write("\n")

        temporary_path.replace(resolved_output_path)
    except OSError as error:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

        raise RuntimeConfigError(
            "cannot write runtime MCP "
            f"configuration: {resolved_output_path}",
        ) from error

    return resolved_output_path
