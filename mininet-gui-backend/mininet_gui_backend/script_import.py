"""
Turn a Mininet Python script (or a `mn --custom` Topo file) into Mininet Studio
import JSON without building a network. Mininet is swapped for a recorder, the
script runs as __main__, and whatever it added is printed as JSON.

    python3 -m mininet_gui_backend.script_import topo.py > topo.json

The script's own code still runs, so only import scripts you trust.
"""
import functools
import json
import runpy
import sys

import mininet.clean
import mininet.cli
import mininet.net
import mininet.util
from mininet.node import RemoteController, UserSwitch, OVSBridge, OVSSwitch
from mininet.util import ipAdd, netParse

LINK_OPTS = ("bw", "delay", "jitter", "loss", "max_queue_size", "use_htb")


def _cls_name(cls):
    if isinstance(cls, functools.partial):
        cls = cls.func
    return getattr(cls, "__name__", "") or ""


def _cls_kwargs(cls):
    return dict(cls.keywords) if isinstance(cls, functools.partial) else {}


class Stub:
    """Stands in for a node. Every method the script calls is a no-op."""

    def __init__(self, name, kind, cls=None, params=None):
        self.name, self.kind, self.cls, self.params = name, kind, cls, params or {}
        self.controllers = None

    def start(self, controllers=None, *args, **kwargs):
        if self.kind == "sw" and controllers:
            self.controllers = [str(c) for c in controllers]

    def __getattr__(self, attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        return lambda *args, **kwargs: ""

    def __str__(self):
        return self.name


class Recorder:
    def __init__(self, topo=None, controller="default", **kwargs):
        self.nodes, self.links = {}, []
        self.default_controller = controller
        self.default_switch = kwargs.get("switch")
        self.ip_base, self.prefix_len = netParse(kwargs.get("ipBase", "10.0.0.0/8"))
        self.next_ip = 1
        if topo is not None:
            self._load_topo(topo)

    # recorded API
    def addHost(self, name, cls=None, **params):
        if "ip" not in params:
            params["ip"] = ipAdd(self.next_ip, prefixLen=self.prefix_len, ipBaseNum=self.ip_base) + f"/{self.prefix_len}"
        self.next_ip += 1
        kind = "router" if "router" in _cls_name(cls).lower() else "host"
        return self._add(Stub(name, kind, cls, params))

    def addSwitch(self, name, cls=None, **params):
        return self._add(Stub(name, "sw", cls or self.default_switch, params))

    def addController(self, name="c0", controller=None, **params):
        if not isinstance(name, str):  # addController(existing_controller_object)
            name = getattr(name, "name", "c0")
        params = {**_cls_kwargs(controller), **params}
        return self._add(Stub(name, "controller", controller, params))

    def addNAT(self, name="nat0", **params):
        return self._add(Stub(name, "nat", None, params))

    def addLink(self, node1, node2, *args, **params):
        self.links.append({
            "src": str(node1),
            "dst": str(node2),
            "options": {k: params[k] for k in LINK_OPTS if params.get(k) is not None} or None,
        })

    def get(self, *names):
        found = [self.nodes[n] for n in names]
        return found[0] if len(found) == 1 else found

    __getitem__ = get

    @property
    def hosts(self):
        return [n for n in self.nodes.values() if n.kind in ("host", "router", "nat")]

    @property
    def switches(self):
        return [n for n in self.nodes.values() if n.kind == "sw"]

    @property
    def controllers(self):
        return [n for n in self.nodes.values() if n.kind == "controller"]

    def __getattr__(self, attr):  # start(), stop(), pingAll(), build() ...
        if attr.startswith("__"):
            raise AttributeError(attr)
        return lambda *args, **kwargs: None

    def _add(self, stub):
        self.nodes[stub.name] = stub
        return stub

    def _load_topo(self, topo):
        for name in topo.switches():
            info = dict(topo.nodeInfo(name))
            self.addSwitch(name, info.pop("cls", None), **info)
        for name in topo.hosts():
            info = dict(topo.nodeInfo(name))
            self.addHost(name, info.pop("cls", None), **info)
        for src, dst, info in topo.links(withInfo=True):
            self.addLink(src, dst, **{k: v for k, v in info.items() if k in LINK_OPTS})

    # output
    def to_import(self):
        if not self.controllers and self.default_controller:
            ctl = self.default_controller
            self.addController("c0", None if ctl == "default" else ctl)
        out = {"controllers": [], "switches": [], "hosts": [], "routers": [], "nats": [], "links": self.links}
        first_ctl = self.controllers[0].name if self.controllers else None
        for n in self.nodes.values():
            base = {"id": n.name, "name": n.name, "label": n.name, "x": 0, "y": 0}
            p = n.params
            if n.kind == "controller":
                remote = _cls_name(n.cls) == RemoteController.__name__ or "ip" in p
                out["controllers"].append({
                    **base, "type": "controller",
                    "controller_type": "remote" if remote else "default",
                    "remote": remote,
                    "ip": p.get("ip", "127.0.0.1") if remote else None,
                    "port": int(p.get("port", 6653)) if remote else p.get("port"),
                })
            elif n.kind == "sw":
                name = _cls_name(n.cls)
                switch_type = {UserSwitch.__name__: "user", OVSBridge.__name__: "ovsbridge", OVSSwitch.__name__: "ovs"}.get(name, "ovskernel")
                protocols = p.get("protocols")
                out["switches"].append({
                    **base, "type": "sw", "ports": 4,
                    "controller": (n.controllers or [first_ctl])[0],
                    "switch_type": switch_type,
                    "of_version": protocols.split(",")[0] if protocols else None,
                })
            else:
                ip = p.get("ip")
                if ip and "/" not in ip:
                    ip += "/8"
                mac = (p.get("mac") or "").replace(":", "").upper() or f"{len(out['hosts']) + 1:012X}"
                bucket = {"host": "hosts", "router": "routers", "nat": "nats"}[n.kind]
                out[bucket].append({**base, "type": n.kind, "ip": ip, "mac": mac})
        layout(out)
        return out


def layout(data):
    """Controllers on top, switches in the middle, end hosts under their switch."""
    row = lambda items, y, gap: [it.update(x=(i - (len(items) - 1) / 2) * gap, y=y) for i, it in enumerate(items)]
    row(data["controllers"], -260, 220)
    row(data["switches"], 0, 260)
    pos = {s["id"]: s for s in data["switches"]}
    children = {}
    loose = []
    for node in data["hosts"] + data["routers"] + data["nats"]:
        peer = next((l["dst"] if l["src"] == node["id"] else l["src"]
                     for l in data["links"] if node["id"] in (l["src"], l["dst"]) and
                     (l["dst"] if l["src"] == node["id"] else l["src"]) in pos), None)
        (children.setdefault(peer, []) if peer else loose).append(node)
    for sw_id, kids in children.items():
        for i, node in enumerate(kids):
            node.update(x=pos[sw_id]["x"] + (i - (len(kids) - 1) / 2) * 85, y=200)
    row(loose, 400, 120)


def main(path):
    recorders = []

    def make(*args, **kwargs):
        rec = Recorder(*args, **kwargs)
        recorders.append(rec)
        return rec

    mininet.net.Mininet = make
    mininet.cli.CLI = lambda *a, **k: None
    mininet.clean.cleanup = lambda *a, **k: None
    mininet.util.dumpNodeConnections = lambda *a, **k: None
    sys.argv = [path]
    try:
        ns = runpy.run_path(path, run_name="__main__")
    except SystemExit:
        ns = {}
    if not recorders:
        topos = ns.get("topos") or {}
        if not topos:
            raise SystemExit("no Mininet() call and no `topos` dict found in script")
        make(topo=next(iter(topos.values()))())
    return recorders[-1].to_import()


if __name__ == "__main__":
    real_stdout = sys.stdout
    sys.stdout = sys.stderr  # the script's own prints must not corrupt the JSON
    data = main(sys.argv[1])
    json.dump(data, real_stdout)
