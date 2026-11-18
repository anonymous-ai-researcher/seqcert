#!/usr/bin/env bash
# One-time setup: builds ABC (pinned commit), the Rust e-graph tool, a Python
# venv, and downloads + unpacks the benchmarks. Safe to re-run (skips done steps).
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

ABC_COMMIT="0d3399a4d62f6fe56851206f480e7328ff2f3748"
BENCH_URL="https://github.com/Coloquinte/LogicBenchmarks/releases/download/v1.0.2/logic_benchmarks.zip"
BENCH_SHA="91012556d72d5f0cc66087b021530bf069f31b4d574a9fa0108283a5b5e7342a"
LIB_URL="https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/master/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib"
LIB_SHA="8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 2)}"

say() { printf '\n==> %s\n' "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "ERROR: '$1' not found. $2"; exit 1; }; }

say "checking prerequisites"
need git    "Install git."
need make   "Install build-essential (gcc, g++, make)."
need gcc    "Install build-essential (gcc, g++, make)."
need g++    "Install build-essential (gcc, g++, make)."
need python3 "Install Python >= 3.9."
need unzip  "Install unzip."
need curl   "Install curl."
python3 -c 'import sys; assert sys.version_info >= (3, 9), "Python >= 3.9 required"'
if ! command -v cargo >/dev/null 2>&1 && [ -x "$HOME/.cargo/bin/cargo" ]; then
  export PATH="$HOME/.cargo/bin:$PATH"
fi
if ! command -v cargo >/dev/null 2>&1; then
  say "installing Rust toolchain (rustup, user-local)"
  curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
  export PATH="$HOME/.cargo/bin:$PATH"
fi

say "ABC (commit ${ABC_COMMIT:0:10})"
mkdir -p third_party
if [ ! -x third_party/abc/abc ]; then
  if [ ! -d third_party/abc/.git ]; then
    git clone -q https://github.com/berkeley-abc/abc.git third_party/abc
  fi
  git -C third_party/abc checkout -q "$ABC_COMMIT"
  make -C third_party/abc -j"$JOBS" ABC_USE_NO_READLINE=1 abc > third_party/abc_build.log 2>&1 \
    || { echo "ABC build failed, see third_party/abc_build.log"; exit 1; }
fi
third_party/abc/abc -q "version" | head -1 || true

say "seqegg (Rust, egg 0.9.5)"
if [ ! -x seqegg/target/release/seqegg ]; then
  (cd seqegg && cargo build --release --locked -q)
fi

say "Python venv (ortools, matplotlib)"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q --upgrade pip >/dev/null
.venv/bin/pip install -q -r requirements.txt

say "benchmarks (ISCAS89 + ITC99 from Coloquinte/LogicBenchmarks v1.0.2)"
mkdir -p work/src
if [ ! -d work/src/blif ]; then
  curl -sSL -o work/src/logic_benchmarks.zip "$BENCH_URL"
  echo "${BENCH_SHA}  work/src/logic_benchmarks.zip" | sha256sum -c - >/dev/null \
    || { echo "benchmark archive checksum mismatch"; exit 1; }
  (cd work/src && unzip -q -o logic_benchmarks.zip && rm -f logic_benchmarks.zip)
fi
ls work/src/blif | grep -c -E '^(iscas89|iscas99)-' | xargs -I{} echo "  {} sequential benchmark files available"

say "NanGate 45 nm open cell library (standard-cell area and delay)"
if [ ! -f lib/NangateOpenCellLibrary_typical.lib ]; then
  curl -sSL -o lib/NangateOpenCellLibrary_typical.lib.tmp "$LIB_URL"
  if echo "${LIB_SHA}  lib/NangateOpenCellLibrary_typical.lib.tmp" | sha256sum -c - >/dev/null; then
    mv lib/NangateOpenCellLibrary_typical.lib.tmp lib/NangateOpenCellLibrary_typical.lib
  else
    # upstream file changed: keep going without library metrics, report it
    rm -f lib/NangateOpenCellLibrary_typical.lib.tmp
    echo "  WARNING: library checksum mismatch; standard-cell metrics (lib_area, lib_delay) disabled"
  fi
fi

say "drat-trim (DRAT proof checker for the SAT queries in certificates)"
DRAT_COMMIT="2e3b2dc0ecf938addbd779d42877b6ed69d9a985"
if [ "${SKIP_DRAT:-0}" = "1" ]; then
  echo "  skipped (SKIP_DRAT=1)"
elif [ ! -x third_party/drat-trim/drat-trim ]; then
  if [ ! -d third_party/drat-trim/.git ]; then
    git clone -q https://github.com/marijnheule/drat-trim third_party/drat-trim
  fi
  git -C third_party/drat-trim checkout -q "$DRAT_COMMIT"
  gcc -O2 -o third_party/drat-trim/drat-trim third_party/drat-trim/drat-trim.c
fi

say "IWLS 2005 OpenCores designs (optional, needs yosys)"
IWLS_COMMIT="10c3fb51d0810ce862659211862660dcc270a6af"
if command -v yosys >/dev/null 2>&1; then
  if [ ! -d work/src/hdl-benchmarks/.git ]; then
    GIT_LFS_SKIP_SMUDGE=1 git clone -q https://github.com/ispras/hdl-benchmarks work/src/hdl-benchmarks
  fi
  git -C work/src/hdl-benchmarks checkout -q "$IWLS_COMMIT"
  bash scripts/iwls_convert.sh work/src/hdl-benchmarks/iwls05/opencores/rtl work/src/aig third_party/abc/abc
else
  echo "  yosys not found: IWLS 2005 designs and the Yosys stage are skipped (sudo apt install yosys)"
fi

say "setup complete"
