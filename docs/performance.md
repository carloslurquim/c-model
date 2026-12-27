# Performance

Performance claims use measured local gates and synthetic estimates. No public
artifact includes host-specific details.

## Budgets

Budgets are unchanged: source `--version` 30 ms, `--help` 60 ms, ask pre-HTTP
350 ms, first token 500 ms, spawn 120 ms, source compile 5 ms, bundle version
30 ms, bundle status 120 ms, bundle directory 50 MB, and bundle zip 20 MB.
Timing gates allow the configured 20% slack where implemented. Run
`uv run python scripts/perf_gate.py` on an idle host; loaded results are not
acceptance evidence.

The `linux-reference` profile in `docs/perf/reference_profile.json` is
synthetic, not a real host. Public metrics contain no hostname, kernel,
distro, CPU model, actual core count, load average, or personal path.

## Build metrics

After `./scripts/build.sh`, CI runs:

```sh
uv run python scripts/collect_build_metrics.py
uv run python scripts/render_metrics_svg.py
```

This measures the six minimal source/bundle commands with `time.perf_counter`
and writes privacy-safe JSON plus `dist/metrics-<version>-<sha>.svg` and
`dist/metrics-latest.svg`. The stable chart in this repository is
`docs/perf/charts/build-metrics.svg`. CI uploads the blue SVG as `metrics-svg`;
releases attach it as `cml-metrics-<version>.svg`. No Ollama or network is required.

## Synthetic estimator

Use collected metrics with user-supplied targets. Every result is an
approximation, not a benchmark:

```sh
uv run python scripts/estimate_perf.py --cores 2
uv run python scripts/estimate_perf.py --cores 4 --cpu-factor 1.2
uv run python scripts/estimate_perf.py --cores 8 --disk-factor 0.8
uv run python scripts/estimate_perf.py --cores 16 --memory-factor 1.5 --json
```

CPU-bound time scales as `base * (8 / target cores) * target CPU factor /
memory factor`. I/O-bound time scales by target disk factor. Sizes do not
change. Text output prefixes estimates with `~`.

## Historical charts

These charts use the non-authoritative sample described in
[Performance data](perf/README.md). Values are shown against their limits.

![Startup](perf/charts/startup.svg)

*Startup and request-overhead probes.*

![Bundle](perf/charts/bundle.svg)

*Bundle composition by file group.*

![Gates](perf/charts/gates.svg)

*All historical gate measurements.*
