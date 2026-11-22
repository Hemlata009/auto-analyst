# aa_engine

The data engine of Auto Analyst: load a messy CSV/Excel file, profile it, clean it, run business
checks, tidy it, and report every change. Seven use-case packs (sales, marketing, churn, hr,
finance, survey, ops) plus a generic one.

## Install

```
cd engine
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"      # Windows; use .venv/bin/python on Linux/Mac
```

## Run the tests

```
.venv/Scripts/python -m pytest -W error
```

## Example

Run from the `engine/` folder. It builds the sample files in a temporary folder, never in the repo.

```python
import sys, tempfile
from datetime import date
from pathlib import Path
sys.path.insert(0, "tests")
from fixtures.make_samples import make_samples
from aa_engine import inspect_file, load_table, profile_table, detect_pack, load_pack, default_config, run_pipeline

path = make_samples(Path(tempfile.mkdtemp()))["sales"]
info = inspect_file(path)
df, _ = load_table(path, header_row=info.header_row)
profile = profile_table(df)
pack_id, score = detect_pack(profile)
config = default_config(profile, load_pack(pack_id), df, info)
result = run_pipeline([path], config, date(2026, 11, 23))
print(pack_id, result.rows_in, "->", result.rows_out)
for stage, changes in result.changes.items():
    for c in changes: print(stage, "|", c.text)
```

The sample generator lives in the tests folder, which is why the example adds it with the `sys.path` line.

Settings can be saved and reused with `save_settings`, `load_settings` and `check_settings`.
