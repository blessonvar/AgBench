"""Discover container scopes under test through Docker labels."""

from dataclasses import dataclass
import json
import subprocess
from typing import Any

from agbench_runner.resources.cgroup import CgroupReader
from agbench_runner.resources.network import NetworkReader


class DiscoveryError(RuntimeError):
    """Indicate a failed Docker discovery operation."""


@dataclass(frozen=True, slots=True)
class ContainerScope:
    """Store a sampleable container identity and cgroup reader."""

    container_id: str
    name: str
    image: str
    pid: int
    role: str
    labels: dict[str, str]
    cgroup: CgroupReader
    network_mode: str
    network: NetworkReader | None

    def metadata(self) -> dict[str, Any]:
        """Return persistable scope metadata."""

        return {
            "scope_id": self.container_id,
            "container_id": self.container_id,
            "container_name": self.name,
            "image": self.image,
            "pid": self.pid,
            "role": self.role,
            "labels": self.labels,
            "cgroup_path": str(self.cgroup.path),
            "network_mode": self.network_mode,
            "network_attribution": (
                "exclusive_namespace"
                if self.network is not None
                else "shared_namespace"
            ),
        }


def _docker(arguments: list[str]) -> str:
    try:
        result = subprocess.run(
            ["docker", *arguments],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as error:
        raise DiscoveryError("cannot execute Docker CLI") from error
    if result.returncode != 0:
        raise DiscoveryError(result.stderr.strip() or "Docker CLI failed")
    return result.stdout


def inspect_scope(container_id: str) -> ContainerScope | None:
    """Inspect a container and return only a running scope labeled `agbench.role`."""

    raw = _docker(["inspect", container_id])
    document = json.loads(raw)[0]
    state = document.get("State", {})
    labels = document.get("Config", {}).get("Labels") or {}
    role = labels.get("agbench.role")
    pid = int(state.get("Pid") or 0)
    network_mode = str(
        document.get("HostConfig", {}).get("NetworkMode") or "default"
    )
    if not role or not state.get("Running") or pid <= 0:
        return None
    return ContainerScope(
        container_id=document["Id"],
        name=document["Name"].lstrip("/"),
        image=document.get("Config", {}).get("Image", ""),
        pid=pid,
        role=role,
        labels=dict(labels),
        cgroup=CgroupReader.from_pid(pid),
        network_mode=network_mode,
        network=(
            None
            if network_mode == "host" or network_mode.startswith("container:")
            else NetworkReader.from_pid(pid)
        ),
    )


def list_scopes() -> tuple[ContainerScope, ...]:
    """Return all currently running containers labeled `agbench.role`."""

    identifiers = _docker(
        ["ps", "--quiet", "--filter", "label=agbench.role"]
    ).split()
    scopes = []
    for identifier in identifiers:
        scope = inspect_scope(identifier)
        if scope is not None:
            scopes.append(scope)
    return tuple(scopes)
