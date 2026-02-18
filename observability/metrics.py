"""Prometheus metrics for CloudWise AI."""

from prometheus_client import Counter, Histogram, Info

# Application info
app_info = Info("cloudwise", "CloudWise AI application info")
app_info.info({"version": "0.1.0"})

# Request metrics
request_count = Counter(
    "cloudwise_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"],
)

request_latency = Histogram(
    "cloudwise_request_duration_seconds",
    "Request latency in seconds",
    ["method", "endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

# Analysis metrics
analysis_count = Counter(
    "cloudwise_analyses_total",
    "Total analyses run",
    ["status"],
)

analysis_duration = Histogram(
    "cloudwise_analysis_duration_seconds",
    "Analysis duration in seconds",
    buckets=[1.0, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0],
)

# Agent metrics
agent_execution_count = Counter(
    "cloudwise_agent_executions_total",
    "Total agent executions",
    ["agent_name", "status"],
)

agent_execution_duration = Histogram(
    "cloudwise_agent_duration_seconds",
    "Agent execution duration in seconds",
    ["agent_name"],
)

agent_tokens_used = Counter(
    "cloudwise_agent_tokens_total",
    "Total LLM tokens used",
    ["agent_name"],
)

# Auth metrics
auth_attempts = Counter(
    "cloudwise_auth_attempts_total",
    "Authentication attempts",
    ["result"],  # success, failure, locked
)
