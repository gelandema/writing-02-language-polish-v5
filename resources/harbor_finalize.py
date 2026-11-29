#!/usr/bin/env python3
"""Path-normalizing CLI wrapper for the unmodified official harbor_case.py."""

import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import harbor_case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    # The official programmatic function uses case_path.parent. Its direct CLI
    # passes a string; Path objects preserve the official contract logic.
    return harbor_case.finalize(Path(args.case), Path(args.task), Path(args.output_dir))


if __name__ == "__main__":
    raise SystemExit(main())
