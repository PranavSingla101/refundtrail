"""Evaluation code: the oracle, datasets, metrics and runners (not part of the agent package)."""

import os

# No usage data leaves the Mac, even when a module is run without `make`.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
