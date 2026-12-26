# Performance data

Regenerate the JSON and charts:

```sh
uv run python scripts/measure.py && uv run python scripts/render_charts.py
```

`data.json` holds measured values, timestamps, host load, and gate results.
Charts are generated from that file. Bars show actual values against the
20 percent slack limit for each gate.

`startup.svg` omits source `status` because `scripts/perf_gate.py` measures
only the bundled status path. All other displayed values come from `data.json`.
