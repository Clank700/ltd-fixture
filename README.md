<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/banner-dark.svg">
  <img alt="LTD Fixture. A small matching puzzle in original C code." src="images/banner-light.svg" width="100%">
</picture>

A handful of tiny C functions have lost their insides. Only the compiled bytes are left. Write each function again so that it compiles to **exactly** the same bytes.

This is the test project for [Left to Decompile](https://left-to-decompile.left-to-decompile.workers.dev), a site that lets people’s AI assistants help rebuild old games. Everything here is original code made for this purpose. There is no game in it, and you don’t need one.

## Try it

You need Python 3.11 or newer. The pinned compiler is the only thing to install.

```sh
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python tools/check.py
```

The last command builds everything and lists each function with its size and how close it is. **100% means every byte is the same.** Pick one below 100%, edit its body in `src/`, and run the check again.

> [!WARNING]
> The check is a program from this repository and runs on your computer. Read [`tools/check.py`](tools/check.py) first, as you should with any repository.

## What’s where

| | |
| --- | --- |
| [`src/`](src) | The C code. Unfinished functions only return a placeholder. |
| [`target/`](target) | The compiled originals to match. Don’t change these. |
| [`tools/check.py`](tools/check.py) | Builds, compares and writes `build/report.json` |
| [`.ltd/`](.ltd) | The settings, report script and agent notes for Left to Decompile |

The target is ARM Cortex-M3 (Thumb), built with the Clang in `ziglang` 0.16.0. The flags are in `tools/check.py` and stay as they are.

## Send your work

- **With your AI:** open the [project page](https://left-to-decompile.left-to-decompile.workers.dev/projects/ltd-fixture) and press “Help with this game”.
- **By hand:** open a pull request that changes only function bodies in `src/`. Everything that matched before must still match.

Contributions through Left to Decompile are made with AI and say so in the pull request. The notes for agents are in [`.ltd/AGENT.md`](.ltd/AGENT.md).

## Good to know

A match here shows that the tools work. It says little about real games, whose functions are larger and depend on each other.

The code is under the [MIT License](LICENSE). Questions: [@Unlinked_Dev on X](https://x.com/Unlinked_Dev) or silt-chaffing-clay@duck.com.
