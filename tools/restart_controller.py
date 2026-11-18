"""Release the SDK before restarting only this project's identified renderer."""
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid
import psutil

ROOT=Path(__file__).resolve().parents[1]
def main():
    state=json.loads((ROOT/'state.json').read_text())
    process=psutil.Process(state['pid'])
    born=process.create_time(); command=process.cmdline()
    entry=ROOT/'runtime/controller.py'
    paths=[str(entry).lower().replace('\\','/')]
    if process.name().lower()!='pythonw.exe' or not any(a.lower().replace('\\','/') in paths for a in command):
        raise RuntimeError('Controller identity mismatch; no process stopped.')
    ident=uuid.uuid4().hex
    target=ROOT/'commands'/f'{ident}.json'
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps({'id':ident,'timestamp':time.time(),'action':'stop'})); tmp.replace(target)
    for _ in range(60):
        time.sleep(.1)
        state=json.loads((ROOT/'state.json').read_text())
        if ident in state.get('acknowledged',[]) and state['sdk_output']['phase']=='off': break
    else: raise RuntimeError('SDK release not acknowledged; no process stopped.')
    if process.create_time()!=born or process.cmdline()!=command:
        raise RuntimeError('Controller process changed; no process stopped.')
    process.terminate(); process.wait(5)
    (ROOT/'autostart-pause.json').unlink(missing_ok=True)
    pythonw=Path(sys.executable).with_name('pythonw.exe')
    subprocess.Popen([str(pythonw),str(entry),'--start','--background'],cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(80):
        time.sleep(.2)
        state=json.loads((ROOT/'state.json').read_text())
        if state['pid']!=process.pid and 0<=time.time()-state['timestamp']<3:
            print(json.dumps({'pid':state['pid'],'version':state['controller_version'],'sdk_released_before_restart':True}));return
    raise RuntimeError('No fresh controller heartbeat after restart.')
if __name__=='__main__': main()
