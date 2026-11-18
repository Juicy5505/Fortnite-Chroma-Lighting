"""Restart only this project's verified controller window; never the game/Razer."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/'state.json'
U=C.windll.user32; K=C.windll.kernel32
U.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)]
U.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,C.c_int]
U.PostMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
K.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD]; K.OpenProcess.restype=W.HANDLE
K.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)]
K.CloseHandle.argtypes=[W.HANDLE]
K.WaitForSingleObject.argtypes=[W.HANDLE,W.DWORD]
old=json.loads(STATE.read_text()) if STATE.exists() else {}
pid=old.get('pid')
if pid:
    handle=K.OpenProcess(0x101000,False,pid)
    if handle:
        try:
            name=C.create_unicode_buffer(32768); size=W.DWORD(len(name))
            assert K.QueryFullProcessImageNameW(handle,0,name,C.byref(size))
            allowed={Path(os.environ['LOCALAPPDATA'])/'Python/pythoncore-3.14-64/pythonw.exe',ROOT.parent/'.venv/Scripts/pythonw.exe'}
            assert Path(name.value).resolve() in {p.resolve() for p in allowed},name.value
        except BaseException:
            K.CloseHandle(handle)
            raise
        windows=[]
        @C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
        def visit(hwnd,_):
            owner=W.DWORD(); U.GetWindowThreadProcessId(hwnd,C.byref(owner))
            title=C.create_unicode_buffer(512); U.GetWindowTextW(hwnd,title,512)
            if owner.value==pid and title.value=='Fortnite Chroma — Custom Lighting': windows.append(hwnd)
            return True
        U.EnumWindows(visit,0)
        assert len(windows)==1, 'Expected exactly one owned controller window'
        U.PostMessageW(windows[0],0x10,0,0)
        for _ in range(100):
            if not STATE.exists():break
            time.sleep(.1)
        else:raise RuntimeError('Controller did not close gracefully')
        try:
            assert K.WaitForSingleObject(handle,10000)==0,'Controller process is still exiting'
        finally:K.CloseHandle(handle)
log=(ROOT/'controller.log').open('w')
child=subprocess.Popen([str(ROOT.parent/'.venv/Scripts/pythonw.exe'),str(ROOT/'runtime/controller.py'),'--start','--background'],cwd=ROOT,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
for _ in range(150):
    time.sleep(.1)
    try:
        state=json.loads(STATE.read_text())
        if state['pid']!=pid and time.time()-state['timestamp']<3:
            print(json.dumps({'renderer_pid':state['pid'],'launcher_pid':child.pid,'version':state.get('controller_version'),'observer':state['observer']}))
            break
    except (FileNotFoundError,json.JSONDecodeError):pass
else:raise RuntimeError('No fresh heartbeat after restart')
