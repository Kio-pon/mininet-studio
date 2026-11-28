# Mininet Studio

Design, run and inspect Mininet SDN topologies in a desktop app window.

Mininet Studio is a fork of [Mininet-GUI](https://github.com/latarc/mininet-gui) (LaTARC, BSD-3).
It keeps that project's live emulation, web shells, sniffer, traffic charts and flow editor.
It adds the design-side features that made [Mininet Editor](https://github.com/thomaash/me) good,
plus fixes for running next to ONOS.

## Run

```bash
mininet-studio                 # start the backend, open the app window
mininet-studio import topo.py  # load a Mininet script, a MiniEdit .mn file, or a .json
mininet-studio start           # backend only, UI at http://127.0.0.1:8000
mininet-studio stop            # stop the backend
mininet-studio logs            # follow backend logs
mininet-studio install         # app-grid entry + ~/.local/bin/mininet-studio
```

The backend runs in Docker with `--privileged --net=host` and drives the host's Open vSwitch.
The repo is bind-mounted, so code edits need a restart, not a rebuild.

First-time setup:

```bash
docker build -t mininet-studio .
cd mininet-gui-frontend && npm ci && npx vite build && cd ..
scripts/mininet-studio install
```

**`stop` and backend start both run `mn -c`.** That removes every Mininet OVS bridge on the
host, including ones from a `sudo python3 topology.py` session. Don't run both at once.

## What it adds over Mininet-GUI

| Feature | Notes |
|---|---|
| Python script import | `mininet-studio import` runs the script as you with Mininet swapped for a recorder. It handles `Mininet()` scripts and `mn --custom` Topo files. Nothing starts. |
| MiniEdit `.mn` import | File > Open topology. Keeps MiniEdit's positions, IPs, controllers, link bw/delay, OpenFlow version and host start commands. |
| Start/stop commands | Right-click a node > Startup commands. Run inside the node on network start and stop. Saved in the topology and in exported scripts. |
| Canvas notes | Drag "Note" from the palette. Double-click to edit. |
| Undo / redo | Edit menu, Ctrl+Z / Ctrl+Y. Covers every topology edit, including moves, deletes and imports. Works while the network is stopped. |
| Autosave | Every edit is written to `~/.local/share/mininet-studio/autosave.json` and restored on start. |
| Hosts with several links | Address the extra interfaces with start commands. |
| ONOS | Remote controller form has an ONOS preset (127.0.0.1:6653). Tools > Open ONOS GUI. |
| Desktop app | Own window, icon and dock entry through a Chromium-family browser in `--app` mode. |
| One origin | FastAPI serves the built UI. No second dev server, no baked backend URLs. |

## Fixes to upstream behaviour

- An empty `Mininet()` quietly created a default controller on 6653. With ONOS on that port, the backend could not start.
- A switch's OpenFlow version was only applied to switches added while the network ran. It is now passed as `protocols=` so every start applies it.
- Deleting a node left its links in the backend's link table. Script export and later edits then referenced a node that no longer existed.
- JSON and script export dropped link bandwidth, delay and loss.
- The API listened on `0.0.0.0` with CORS `*`. Any web page could open the per-node root shell websocket. It now binds `127.0.0.1` and refuses requests and websockets from non-local origins.
- `setupNetwork` re-bound graph events on every import, so handlers multiplied.

## Layout

```
mininet-gui-backend/mininet_gui_backend/
  api.py            FastAPI app, Mininet control, undo/autosave, origin guard
  script_import.py  Mininet script -> import JSON (run by `mininet-studio import`)
  export.py         Python script export
mininet-gui-frontend/src/components/NetworkGraph.vue   canvas, menus, modals
scripts/mininet-studio                                  launcher
```

## Licence

BSD 3-Clause, from Mininet-GUI. See LICENSE. Feature ideas from Mininet Editor (ISC); no code copied.
