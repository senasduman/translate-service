# Warm-Cache Benchmark Report

This report records measured warm-cache behavior for the translation use case.
It is an in-process reference, not a hosted performance claim.

## 1. Summary

| Metric | 2026-10-27 run | 2026-10-22 run |
| --- | --- | --- |
| Iterations | 200 | 200 |
| Cache hits | 200 | 200 |
| Provider calls | 1 | 1 |
| Mean | 0.773 ms | not recorded |
| p50 | 0.772 ms | 0.783 ms |
| p95 | 0.878 ms | 1.269 ms |
| p99 | 1.066 ms | 1.654 ms |
| Minimum | 0.654 ms | not recorded |
| Maximum | 1.084 ms | not recorded |

Both runs used the same command and enforced the same invariants: every measured
request must hit the cache, and the provider must be called exactly once (during
the warm-up request).

## 2. Environment

| Item | Value |
| --- | --- |
| Date | 2026-10-27 |
| OS | Windows 11 Home |
| CPU | Intel Core i5-10300H @ 2.50 GHz |
| RAM | 15.9 GB |
| Python | 3.12.13 (AMD64) |
| Redis | `fakeredis` in-process |
| Provider | In-process counting fake |

The 2026-10-22 run used the same development machine class and command but did
not record the full hardware details. Treat cross-run differences as normal
variance, not as an optimization result.

## 3. Command

```powershell
uv run python scripts/benchmark_warm_cache.py --iterations 200
```

The script fails instead of reporting a number when:

- the first request unexpectedly hits the cache;
- any measured request misses the cache;
- the provider is called more than once.

## 4. What is measured

The timed section covers one application-level `TranslateText.execute` call on a
warm cache:

1. per-user request token-bucket consumption through the Redis limiter adapter;
2. HMAC-SHA256 cache-key derivation;
3. AES-GCM decryption and authentication of the cached value;
4. result construction with the cached translation and metadata;
5. a no-op metadata event recorder.

It does **not** include HTTP parsing, JSON serialization, TLS, Upstash network
latency, PostgreSQL usage persistence, Gemini inference, Render cold start, or
browser rendering.

## 5. Interpretation

- Warm cache hits are sub-millisecond in this controlled in-process setup.
- The number is useful for detecting regressions in the cache, limiter, or
  application path. It is not an end-to-end latency figure.
- A hosted deployment adds network round trips to Upstash and Neon, plus the
  Render free-tier cold start after inactivity.
- Real provider latency and cold-start latency must be measured separately on a
  live deployment and recorded in [the runbook](runbook.md).

## 6. Reproduction checklist

1. Use the locked environment: `uv sync --locked --dev --extra cli`.
2. Run the command above.
3. Confirm `cache_hits == iterations` and `provider_calls == 1`.
4. Record the machine, Python version, date, and all reported percentiles.
5. Re-run after changes to the cache, limiter, lock, or translation use case.

## 7. Limitations

- `fakeredis` executes Lua and Redis commands in the same process, so it does not
  model network or serialization cost.
- The benchmark uses one fixed source text and one warm key. It does not measure
  cache-key diversity, memory pressure, or eviction.
- The provider fake returns immediately, so no inference or quota behavior is
  exercised.
- The limiter is configured with very high limits so that rate-limit denial does
  not dominate the measurement; the token-bucket Lua path still runs.
- Render's free instance is much slower than this development machine. Do not
  present these numbers as hosted throughput.
