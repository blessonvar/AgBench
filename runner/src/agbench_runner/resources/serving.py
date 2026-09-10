"""Read Prometheus LLM serving metrics from trusted loopback endpoints."""

from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.request import urlopen


LLAMACPP_METRICS = {
    "llamacpp:prompt_tokens_total": "uncached_prompt_tokens_total",
    "llamacpp:prompt_tokens_cached_total": "cached_prompt_tokens_total",
    "llamacpp:prompt_seconds_total": "prompt_seconds_total",
    "llamacpp:tokens_predicted_total": "predicted_tokens_total",
    "llamacpp:tokens_predicted_seconds_total": "predicted_seconds_total",
    "llamacpp:requests_processing": "requests_processing",
    "llamacpp:requests_deferred": "requests_deferred",
    "llamacpp:n_busy_slots_per_decode": "busy_slots_per_decode",
    "llamacpp:spec_decode_num_draft_tokens_total": "draft_tokens_total",
    "llamacpp:spec_decode_num_accepted_tokens_total": "accepted_draft_tokens_total",
}


class ServingMetricsError(RuntimeError):
    """Indicate invalid serving endpoint configuration or response."""


def parse_prometheus_metrics(text: str) -> dict[str, float]:
    """Parse unlabeled scalar Prometheus metrics from llama.cpp.

    Args:
        text: Prometheus text exposition document.

    Returns:
        A mapping from normalized metric names to numeric values.
    """

    values: dict[str, float] = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 2 or "{" in fields[0]:
            continue
        normalized = LLAMACPP_METRICS.get(fields[0])
        if normalized is None:
            continue
        try:
            values[normalized] = float(fields[1])
        except ValueError as error:
            raise ServingMetricsError(
                f"invalid Prometheus value for {fields[0]}"
            ) from error
    return values


@dataclass(frozen=True, slots=True)
class ServingMetricsReader:
    """Read LLM service metrics from a trusted loopback URL."""

    url: str
    timeout: float = 10.0

    def __post_init__(self) -> None:
        parsed = urlparse(self.url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or not parsed.path
        ):
            raise ServingMetricsError(
                "serving metrics URL must be an HTTP loopback endpoint"
            )
        if self.timeout <= 0:
            raise ServingMetricsError("serving metrics timeout must be positive")

    def sample(self) -> dict[str, float]:
        """Read and parse one serving metrics snapshot."""

        try:
            with urlopen(self.url, timeout=self.timeout) as response:
                text = response.read().decode("utf-8")
        except OSError as error:
            raise ServingMetricsError(
                f"cannot read serving metrics: {self.url}: {error}"
            ) from error
        values = parse_prometheus_metrics(text)
        if not values:
            raise ServingMetricsError("serving metrics response has no known metrics")
        return values
