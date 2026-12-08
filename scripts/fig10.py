#!/usr/bin/env python3
"""Figure 10: external SST execution and validated raw CSV, never plotting."""
import sys
sys.dont_write_bytecode = True
from hpc.runner import main

if __name__ == '__main__':
    raise SystemExit(main())
