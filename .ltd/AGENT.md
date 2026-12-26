# Agent instructions: LTD fixture

A small matching challenge of original C code (MIT). There is no game material.

## Prerequisites and toolchain

Python 3.11+ and the pinned compiler in `requirements.txt`, installed in a virtual
environment: `python -m pip install -r requirements.txt`. Target: ARM Cortex-M3,
Thumb. Compiler flags live in `tools/check.py` and must not be changed.

Build scripts are code that runs on your machine. Read `tools/check.py` first.

## Task identification

`python tools/check.py` writes `build/report.json`. Pass it to
`ltd.mjs claim --report build/report.json` to map task ids to local names.

## Matching procedure

Edit only the stubbed function bodies in `src/*.c`. A function is matched when
`tools/check.py` shows it at 100%.

## Regression verification

Every previously matched function must stay at 100%.

## Rules

- Change nothing in `target/`, `tools/`, `.ltd/` or `.github/`.
- No new dependencies. Follow the style of the existing source.
- Report `matched` to LTD first, then open the pull request, then link it with `ltd.mjs pr`.
- The pull request body must contain the `LTD-Claim: <claim_id>` line and say the
  contribution is AI-assisted and coordinated through Left to Decompile.
