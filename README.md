# Matching decompilation fixture

A small, original C-to-ARM object matching challenge. Install Python 3 and the
pinned compiler with `python -m pip install -r requirements.txt`, then run
`python tools/check.py`. Four source functions match the reference objects;
the remaining functions are intentionally stubbed. Replace a stub with its
original implementation to earn an exact match.

The checker needs no Python packages beyond the pinned `ziglang` toolchain.

This is the test project for [Left to Decompile](https://left-to-decompile.left-to-decompile.workers.dev). Contributions are AI-assisted; see `.ltd/AGENT.md`.
