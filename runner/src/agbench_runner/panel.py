"""Build panel task images independently of Agent execution and verification."""

from dataclasses import replace
from pathlib import Path

from .docker import build_environment_images
from .experiment import create_queue
from .workload import load_workload


def build_panel(root: Path, selection: str, *, dry_run: bool = False) -> int:
    """Validate the full panel, then build deduplicated images sequentially, stopping on failure.

    Args:
        root: AgBench project root.
        selection: Absolute panel manifest path or a path relative to root.
        dry_run: Display the build plan without calling Docker.
    Returns:
        Number of unique images in the build plan.
    Raises:
        ValueError: The same image name has different build inputs.
        ExperimentError, WorkloadError: The panel or a task is invalid.
        DockerError: An image build fails.
    """
    queue = create_queue(root / selection, root, seed=0)
    seen = {}
    plan = []
    for entry in sorted(queue, key=lambda item: item.task_path):
        task = load_workload(root / entry.task_path)
        nodes = []
        for node in task.environments:
            identity = (node.build.context, node.build.dockerfile)
            if node.image in seen:
                if seen[node.image] != identity:
                    raise ValueError(f'conflicting build inputs for image: {node.image}')
                continue
            seen[node.image] = identity
            nodes.append(node)
        if nodes:
            plan.append(replace(task, environments=tuple(nodes)))
    count = 0
    for task in plan:
        for node in task.environments:
            count += 1
            print(f'[{count}/{len(seen)}] {node.image}: {node.build.dockerfile}', flush=True)
        if not dry_run:
            build_environment_images(task)
    return len(seen)
