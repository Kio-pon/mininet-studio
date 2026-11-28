"""python3 test_script_import.py  (needs only the mininet package, no root)"""
import json
import subprocess
import sys
import tempfile

SCRIPT = '''
from functools import partial
from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch
from mininet.topo import Topo
from mininet.cli import CLI

class T(Topo):
    def build(self):
        s1 = self.addSwitch("s1", protocols="OpenFlow13")
        for i in (1, 2):
            self.addLink(self.addHost(f"h{i}"), s1, bw=10, delay="2ms")

net = Mininet(topo=T(), switch=OVSSwitch, controller=partial(RemoteController, ip="10.1.1.1", port=6633))
net.start()
print("scripts may print freely")
CLI(net)
net.stop()
'''

with tempfile.NamedTemporaryFile("w", suffix=".py") as fh:
    fh.write(SCRIPT)
    fh.flush()
    out = subprocess.run([sys.executable, "-m", "mininet_gui_backend.script_import", fh.name],
                         capture_output=True, text=True, check=True).stdout
data = json.loads(out)
ctl, = data["controllers"]
assert (ctl["remote"], ctl["ip"], ctl["port"]) == (True, "10.1.1.1", 6633), ctl
sw, = data["switches"]
assert (sw["switch_type"], sw["of_version"], sw["controller"]) == ("ovs", "OpenFlow13", "c0"), sw
assert [h["ip"] for h in data["hosts"]] == ["10.0.0.1/8", "10.0.0.2/8"], data["hosts"]
assert data["links"][0] == {"src": "h1", "dst": "s1", "options": {"bw": 10, "delay": "2ms"}}, data["links"]
print("script_import ok")
