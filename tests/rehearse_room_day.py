#!/usr/bin/env python3
"""tools/room_day.py on a PC: fake boards that run dyne's firmware code with the demo's task in it. Linux and macOS.

  (in dyne/node-esp32/host_run)  DYNE_APP_DIR="<oersted>/device;<oersted>/device/firmware" cargo build --target-dir target/room
  (in dyne)                      cargo build --release -p dyne-split --bins
  python tests/rehearse_room_day.py <dyne's folder>
Written by an AI assistant (Claude Code), 2027-01-02.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

R = os.path.abspath(sys.argv[1])
sys.path.insert(0, R + '/scripts')
import dyne_mqtt_lite  # noqa: E402
from hwday_fake_boards import Board  # noqa: E402

b=dyne_mqtt_lite.Broker("127.0.0.1",0); port=b.start()
exe=R+'/node-esp32/host_run/target/room/debug/board'
class RoomBoard(Board):
    room=None
    def on_ctl(self,d):
        if d.get('cmd')=='room':
            self.room={**(self.room or {}),**d}
            self.pub(f'node/{self.nid}/room/ack',{'ok':True},qos=1); return
        super().on_ctl(d)
Board.work=tempfile.mkdtemp()
frames=Board.work+'/frames.csv'
open(frames,'w').write(''.join("F,%d,%d,64,31,%s%s0\n"%(k*66,k,"".join("%d,"%(800+(i%8)*200+k*10) for i in range(64)),"5,"*64) for k in range(30)))
# the environment of each run carries the board's settings: the command is made in run_bsp
def command(file,path,p):
    return ['env',f'DYNE_HOST_FRAMES={frames}','DYNE_HOST_CTL='+json.dumps(by[file].room),exe,file,path,p]
Board.command=staticmethod(command)
ns=argparse.Namespace(broker="127.0.0.1",port=port,die={},seed=1)
bs=[RoomBoard(n,ns,dyne_mqtt_lite) for n in (11,12,13)]
class M(dict):
    def __getitem__(s,f): return next(x for x in bs if getattr(x,'file',None)==f)
by=M()
T=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'room_day.py')
for what,nodes in (('sensor','11'),('radio','11,12,13')):
    out=tempfile.mkdtemp()+'/o'
    r=subprocess.run([sys.executable,T,what,'--dyne',R,'--broker','127.0.0.1','--mqtt-port',str(port),'--nodes',nodes,'--pc-ip','127.0.0.1','--seconds','8','--rehearsal','--out',out,'--http-port','0','--pc-port','0'],capture_output=True,text=True)
    print(r.stdout[-1500:],r.stderr[-2500:])
    if os.path.exists(out+'/results.md'): print(open(out+'/results.md').read())
os._exit(0)
