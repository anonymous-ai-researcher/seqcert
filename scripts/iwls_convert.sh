#!/usr/bin/env bash
# Convert the IWLS 2005 OpenCores RTL designs to AIGER with Yosys.
# Registers start at 0 (reset becomes an ordinary input, async resets are made
# synchronous); designs that Yosys or ABC cannot process are skipped.
# usage: scripts/iwls_convert.sh <rtl_dir> <out_dir> <abc_binary>
set -u
RTL="$1"; OUT="$2"; ABC="$3"; mkdir -p "$OUT" "$OUT/log"
for d in "$RTL"/*/; do
  name=$(basename "$d")
  f=$(ls "$d"/*.files 2>/dev/null | head -1)
  [ -n "$f" ] || continue
  top=$(basename "$f" .files)
  files=$(sed 's/\r//' "$f" | grep -v '^\s*$' | sed "s|^|$d/|" | tr '\n' ' ')
  dst="$OUT/iwls05-$name.aig"
  [ -s "$dst" ] && continue
  timeout 1800 yosys -q -l "$OUT/log/$name.log" -p "read_verilog -I$d $files; hierarchy -check -top $top; proc; flatten; opt; memory; opt; async2sync; synth -top $top -run coarse; techmap; opt; async2sync; dffunmap; dfflegalize -cell \$_DFF_P_ 01; setundef -zero -undriven; setundef -zero -init; aigmap; opt_clean; write_aiger -zinit $dst.tmp" >/dev/null 2>&1
  if [ -s "$dst.tmp" ] && "$ABC" -q "read_aiger $dst.tmp; print_stats" 2>&1 | grep -q "lat ="; then
    mv "$dst.tmp" "$dst"; echo "  iwls05-$name"
  else
    rm -f "$dst.tmp"; echo "  iwls05-$name skipped (Yosys or ABC cannot process it)"
  fi
done
