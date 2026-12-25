<p align="center">
  <img src="frontend/public/logo.png" alt="OSmosis logo" width="180" />
</p>

# OSmosis

**Install any OS on any device.** CLI and web UI.

OSmosis is an open-source firmware flasher. It installs LineageOS, /e/OS, GrapheneOS and other custom ROMs on Android phones and tablets (Samsung through Heimdall, Pixel, Xiaomi and others through fastboot and adb), and also covers Raspberry Pi and other boards, routers and electric scooters. AI agents can drive it through a local [MCP server](#ai-agents-mcp).

OSmosis gives you real ownership of your hardware. Your device, your choice of operating system. Whether you're installing a privacy OS on a phone, reviving an old tablet, or escaping a locked-down ecosystem — OSmosis handles the flashing, you make the choices.

## Quick start

```bash
git clone https://github.com/thdelmas/OSmosis.git ~/OSmosis || true \
  && cd ~/OSmosis \
  && git pull --recurse-submodules \
  && make install \
  && make serve
```

Plug in your device via USB. OSmosis detects it and walks you through the rest.

> **Requirements:** Python 3.10+, Node.js, a USB data cable. Linux recommended, macOS works, Windows via WSL2. See [detailed requirements](#requirements) below.

## What can I flash?

OSmosis supports **phones, tablets, SBCs, scooters, routers, microcontrollers**, and more. Here are the most common:

| Device | What you can install | Status |
|--------|---------------------|--------|
| Samsung Galaxy | LineageOS, /e/OS, CalyxOS, LETHE (Note II only, research release) | **Supported** |
| Google Pixel | GrapheneOS, CalyxOS, LineageOS | **Supported** |
| OnePlus / Xiaomi / Fairphone / Motorola / Sony / Nothing | LineageOS, /e/OS | **Supported** |
| PinePhone / Librem 5 | PostmarketOS, Mobian, UBports | **Supported** |
| Raspberry Pi & SBCs | Ubuntu, DietPi, Home Assistant | **Supported** |
| Electric scooters (Ninebot, Xiaomi) | Custom firmware via BLE/ST-Link | **Supported** |
| Routers | OpenWrt, DD-WRT | **Supported** |

**Supported** means OSmosis has a flashing workflow for that family. It does not mean every model has been tested. Installs verified on real hardware so far:

| Device | Installed |
|--------|-----------|
| Samsung Galaxy Tab S 10.5 LTE (SM-T805) | /e/OS |
| Samsung Galaxy Note II (GT-N7100) | Replicant 6.0 |

If you flash another device, [open an issue](https://github.com/thdelmas/OSmosis/issues) with the model, the OS and the result, whether it worked or not.

See the **[full device catalog](docs/devices/SUPPORTED.md)** for 200+ device types including laptops, game consoles, e-readers, cameras, lab equipment, and more.

## Looking for LETHE?

**[LETHE](https://github.com/thdelmas/lethe)** is a privacy-focused Android overlay built on LineageOS, from the same author.

LETHE v1.0 is a research release, and most of its privacy features do not work yet: do not rely on it for protection. The published build is for the Samsung Galaxy Note II (t0lte). See the [LETHE README](https://github.com/thdelmas/lethe#readme) for what works today.

[![Discord](https://img.shields.io/badge/Discord-LETHE%20community-5865F2?logo=discord&logoColor=white)](https://discord.gg/s6gJBsHqgf)

## Community

[![Discord](https://img.shields.io/badge/Discord-Join%20us-5865F2?logo=discord&logoColor=white)](https://discord.gg/vWqxwvRpJe)

## Usage

### Web UI (recommended)

```bash
make serve
# Opens http://localhost:5000
```

The web UI detects your device, shows compatible OS options, and guides you through flashing with real-time progress and physical button instructions.

### CLI

```bash
./osmosis.sh            # interactive menu
./osmosis.sh --dry-run  # preview commands without executing
./osmosis.sh --help     # show help
```

### AI agents (MCP)

OSmosis can be driven by an AI agent through a local [MCP](https://modelcontextprotocol.io) server. It needs Python 3.11+. Agents should read [AGENTS.md](AGENTS.md) first.

```bash
make mcp                      # once: installs the server
FLASK_DEBUG=0 make serve      # OSmosis must be running
```

Opening this repository in Claude Code picks the server up from `.mcp.json`. To use it from any folder, run this here:

```bash
claude mcp add --scope user osmosis -e PYTHONPATH="$PWD" -- "$PWD/.venv/bin/python" -m osmosis_mcp
```

The agent can detect devices, find and download ROMs, run checks, back up and reboot. Flashing, and cancelling a task, always asks **you** first, in a prompt showing the device, the file and its SHA256. If your client does not support MCP elicitation, those tools do not run. Bootloader unlocking, scooters, routers and boards are not exposed: use the web UI.

`FLASK_DEBUG=0` matters here: by default the app restarts when its source files change, which would kill a flash in progress.

## Features

- **Auto-detect** connected devices via USB
- **Pre-flight checks** — battery level, backup status, storage space
- **Guided flashing** — step-by-step with physical button instructions and countdown timers
- **Backup & restore** — partition backups before flashing
- **ROM downloads** — built-in firmware registry with SHA256 verification
- **Scooter support** — BLE scan, firmware flash, ST-Link recovery
- **OS Builder** — build custom Debian, Arch, Fedora, NixOS, or Alpine images
- **IPFS distribution** — decentralized firmware hosting and pinning

## Requirements

```bash
# Core
sudo apt install -y heimdall-flash adb unzip wget

# Optional
sudo apt install -y lz4 curl python3 python3-venv

# Scooter flashing (BLE)
pip install --user bleak

# Scooter flashing (ST-Link)
sudo apt install -y stlink-tools
```

## Data directories

| Path | Contents |
|------|----------|
| `~/.osmosis/logs/` | Session logs |
| `~/.osmosis/backups/` | Partition backups |
| `~/Osmosis-downloads/` | Downloaded ROMs and firmware |

## Project structure

| Path | What it does |
|------|-------------|
| `osmosis.sh` | CLI wizard |
| `osmosis-web.sh` | Web UI launcher |
| `web/` | Flask backend |
| `osmosis_mcp/` | Local MCP server for AI agents |
| `frontend/` | Vue 3 frontend |
| `profiles/` | Device profiles (YAML) |
| `docs/` | Device docs, guides, research |

## Support the project

OSmosis is free, open source, and not monetized. If it's useful to you, consider supporting the work:

- 💛 [**theophile.world/sponsor**](https://theophile.world/sponsor) — tip jar or recurring support.
- ⭐ Star the repo and share it with someone who'd benefit.
- 🐛 [Open an issue](https://github.com/thdelmas/OSmosis/issues) or [join the Discord](https://discord.gg/vWqxwvRpJe).

## License

OSmosis is free software under the [GNU Affero General Public License v3.0](LICENSE) (SPDX: `AGPL-3.0-only`). You can read, run, change and redistribute it; anyone who distributes a modified version, or runs one as a service for others, must publish their changes under the same terms. Copyright holder: Théophile Delmas Leguery.

Some parts keep their own terms, including the Linux kernel patches in `patches/` (GPL-2.0-only): see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The operating systems and tools OSmosis downloads or runs have their own licenses.

## Credits

OSmosis wraps and integrates upstream tools — the real work happens in the communities we depend on. See [CREDITS.md](docs/CREDITS.md) for the full list, including:

- [Heimdall](https://github.com/Benjamin-Dobell/Heimdall), [fastboot/adb](https://developer.android.com/tools), [Magisk](https://github.com/topjohnwu/Magisk)
- [LineageOS](https://lineageos.org/), [GrapheneOS](https://grapheneos.org/), [CalyxOS](https://calyxos.org/), [/e/OS](https://e.foundation/), [PostmarketOS](https://postmarketos.org/)
- [ScooterHacking](https://scooterhacking.org/) community
- [Flask](https://palletsprojects.com/p/flask/), [Vue 3](https://vuejs.org/), [Vite](https://vite.dev/)

Read the **[Manifesto](docs/project/MANIFESTO.md)** — the principles behind OSmosis — and the **[Design](docs/project/DESIGN.md)** doc for how it's put together.

> We support Windows only so you can escape from it.
