import sys
sys.dont_write_bytecode = True
from synthetic import run


if __name__ == '__main__':
    raise SystemExit(run(8))
