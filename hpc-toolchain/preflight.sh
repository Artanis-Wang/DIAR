#!/usr/bin/env bash
# Preflight check for building the DIAR HPC stack (customized SST 11.0.0 +
# Ember + BookSim elements) and for running/plotting the experiments.
# Exit 0 = all required items present. Prints what is missing and how to fix it.
set -u
ok=0; bad=0; warn=0
pass(){ printf '  [ok]   %s\n' "$1"; ok=$((ok+1)); }
fail(){ printf '  [FAIL] %s\n' "$1"; bad=$((bad+1)); }
note(){ printf '  [warn] %s\n' "$1"; warn=$((warn+1)); }
have(){ command -v "$1" >/dev/null 2>&1; }
ver_ge(){ [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -1)" = "$2" ]; }

echo "== Compilers =="
if have g++; then
  v=$(g++ -dumpfullversion 2>/dev/null || g++ -dumpversion)
  if ver_ge "$v" 7.0; then pass "g++ $v (C++14 required; tested with GCC 11-12)"; else fail "g++ $v too old (need >= 7)"; fi
else fail "g++ not found (install gcc/g++)"; fi
have gcc && pass "gcc $(gcc -dumpfullversion 2>/dev/null || gcc -dumpversion)" || fail "gcc not found"
have make && pass "make" || fail "make not found"

echo "== MPI (SST core requires an MPI compiler wrapper) =="
if have mpicxx; then
  pass "mpicxx: $(mpicxx --showme:version 2>/dev/null | head -1 || mpicxx --version | head -1)"
  mpirun --version 2>/dev/null | head -1 | grep -qi 'open mpi' && pass "OpenMPI detected (tested: 4.0.5)" || note "non-OpenMPI MPI; stack was tested with OpenMPI 4.0.5"
else fail "mpicxx not found (install OpenMPI 4.x, e.g. apt install libopenmpi-dev openmpi-bin, or build 4.0.5 from source)"; fi

echo "== Autotools / parsers (sst-elements autogen.sh; BookSim parser is pre-generated) =="
for t in autoconf automake libtoolize; do have $t && pass "$t $($t --version | head -1 | grep -oE '[0-9]+(\.[0-9]+)+' | head -1)" || fail "$t not found"; done
have flex  && pass "flex (optional: lex.yy.c is pre-generated)"  || note "flex missing (fine unless you regenerate the parser)"
have bison && pass "bison (optional: y.tab.c is pre-generated)" || note "bison missing (fine unless you regenerate the parser)"

echo "== Python for SST (3.6-3.10 with headers; SST 11.0.0 embeds the interpreter) =="
if have python3; then
  pv=$(python3 -c 'import sys;print("%d.%d.%d"%sys.version_info[:3])')
  pyok=1
  if ! ver_ge "$pv" 3.6; then fail "python3 $pv too old (need >= 3.6)"; pyok=0
  elif ver_ge "$pv" 3.11; then fail "python3 $pv too new: SST 11.0.0 does not compile against Python >= 3.11 (PyFrameObject became opaque). Use Python 3.6-3.10 for the SST build, e.g. a conda/venv with python=3.10, and pass its python3-config via --python-config"; pyok=0
  else pass "python3 $pv (SST 11.0.0 supports 3.6-3.10; tested with 3.10)"; fi
  PYCFG=$(command -v python3-config || command -v "python3.${pv#3.}-config" 2>/dev/null | head -1)
  if [ -n "${PYCFG:-}" ] && [ -x "$PYCFG" ]; then
    inc=$($PYCFG --includes 2>/dev/null | grep -oE -- '-I[^ ]+' | head -1 | cut -c3-)
    if [ -n "$inc" ] && [ -f "$inc/Python.h" ]; then
      if [ "$pyok" = 1 ]; then pass "python3-config -> $PYCFG (Python.h found)"; export DIAR_PYTHON_CONFIG="$PYCFG"
      else note "python3-config -> $PYCFG has headers but belongs to the unsupported version above; point --python-config at a 3.6-3.10 install"; fi
    else fail "python3-config found but Python.h missing (install python3-dev / python3-devel)"; fi
  else fail "python3-config not found (install python3-dev; pass --with-python=/path/to/python3-config to configure)"; fi
else fail "python3 not found"; fi

echo "== Python modules =="
python3 -c 'import sys' 2>/dev/null && pass "runners (scripts/): standard library only"
for m in matplotlib numpy pypdfium2 pypdf PIL; do
  pkg=$m; [ "$m" = PIL ] && pkg=pillow
  if python3 -c "import $m" 2>/dev/null; then pass "plotting: $m $(python3 -c "import $m;print(getattr($m,'__version__',''))" 2>/dev/null)"
  else note "plotting: $m missing (only needed for plotting/*; pip install $pkg)"; fi
done

echo "== Resources =="
nproc_v=$(nproc 2>/dev/null || echo 1); [ "$nproc_v" -ge 4 ] && pass "$nproc_v CPU cores" || note "$nproc_v cores: builds and HPC runs will be slow"
mem_gb=$(awk '/MemAvailable/{printf "%d",$2/1048576}' /proc/meminfo 2>/dev/null || echo 0)
[ "$mem_gb" -ge 10 ] && pass "${mem_gb} GB RAM available (budget ~10 GB per concurrent mixed-background HPC case)" || fail "${mem_gb} GB RAM available: too little for mixed-background HPC runs (~10 GB per concurrent case)"
disk_gb=$(df -BG --output=avail "${TMPDIR:-/tmp}" 2>/dev/null | tail -1 | tr -dc 0-9); disk_gb=${disk_gb:-0}
[ "$disk_gb" -ge 10 ] && pass "${disk_gb} GB free in ${TMPDIR:-/tmp} (build needs ~3 GB, full HPC matrix output ~20 GB)" || note "${disk_gb} GB free in ${TMPDIR:-/tmp}: build needs ~3 GB"

echo
echo "Summary: $ok ok, $warn warnings, $bad failures"
[ $bad -eq 0 ] && echo "Ready: run ./build-all.sh --prefix <dir>" || echo "Fix the FAIL items above before running build-all.sh"
exit $bad
