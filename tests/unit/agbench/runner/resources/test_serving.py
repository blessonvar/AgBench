"""Validate llama.cpp Prometheus serving metrics normalization."""

import pytest

from agbench_runner.resources.serving import (
    ServingMetricsError,
    ServingMetricsReader,
    parse_prometheus_metrics,
)


def test_parses_known_llamacpp_metrics() -> None:
    values = parse_prometheus_metrics(
        "# HELP fixture\n"
        "llamacpp:prompt_tokens_total 100\n"
        "llamacpp:prompt_tokens_cached_total 300\n"
        "llamacpp:tokens_predicted_total 25\n"
        "llamacpp:requests_processing 2\n"
        'llamacpp:spec_decode_num_accepted_tokens_per_pos_total{position="0"} 8\n'
    )

    assert values == {
        "uncached_prompt_tokens_total": 100.0,
        "cached_prompt_tokens_total": 300.0,
        "predicted_tokens_total": 25.0,
        "requests_processing": 2.0,
    }


def test_rejects_non_loopback_metrics_endpoint() -> None:
    with pytest.raises(ServingMetricsError, match="loopback"):
        ServingMetricsReader("http://example.com/metrics")
