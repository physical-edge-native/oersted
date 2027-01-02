#!/usr/bin/env bash
# Makes the small prediction model for the boards: data, training, split over six boards. No weights are stored in the repository; this makes
# the same bytes again. Needs: the packages of requirements.txt, Rust. About 5 minutes after the first build.
#     bash sim/small-model.sh OUT
# Written by an AI assistant (Claude Code), 2027-01-01.
set -euo pipefail
out=$(mkdir -p "$1" && cd "$1" && pwd)
cd "$(dirname "$0")/.."
PYTHON=${PYTHON:-python3}
"$PYTHON" sim/warn.py data "$out/pairs.npy" --small
cargo run --release --quiet --manifest-path sim/convert/Cargo.toml -- 8 "$out/model" --devices sim/devices-links.yaml --places-file sim/places-sides.txt \
  --elements-file "$out/pairs.txt" --data "$out/pairs.npy" --neighbors coupling --halo 1 --metric-threshold none --max-steps 3000
cd "$out" && sha256sum pairs.npy model/plan.json model/global.json model/parts/part-0000.weights.json
