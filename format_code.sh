#!/bin/bash
# Format the backend. Black at line-length 88 is the single source of truth and
# must stay in sync with `make backend-format` (black .) and the CI formatter.
# (autopep8 was dropped: its aggressive rewrites fought black and produced churn.)

set -euo pipefail

# Specify the backend directory
BACKEND_DIR="services/backend"

# Run black (88 == make backend-format == CI)
black --line-length 88 "$BACKEND_DIR"

# Run docformatter (docstrings only; wrap to match black)
docformatter --in-place --recursive --wrap-summaries 88 --wrap-descriptions 88 "$BACKEND_DIR"

# Run custom wrap comments script
python tools/wrap_comments.py "$BACKEND_DIR" --width 88
