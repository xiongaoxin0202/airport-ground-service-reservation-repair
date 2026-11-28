"""Read-only HTTP diagnostics; temporary self-server closes after probing."""
from pathlib import Path
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request

SYSTEM=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SYSTEM))
import server as app

def probe(port,path):
    started=time.perf_counter()
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{port}{path}',timeout=4) as response:
            data=response.read()
            return {'port':port,'path':path,'status':response.status,'bytes':len(data),'seconds':time.perf_counter()-started}
    except Exception as exc:
        return {'port':port,'path':path,'error':str(exc),'seconds':time.perf_counter()-started}

def main():
    values={'proxy_keys':sorted(urllib.request.getproxies().keys()),'python':sys.executable,'existing_server':[],'self_server':[]}
    started=time.perf_counter()
    try:
        sock=socket.create_connection(('127.0.0.1',8766),timeout=3)
        values['existing_tcp_connect_seconds']=time.perf_counter()-started
        sock.close()
    except Exception as exc:values['existing_tcp_connect_error']=str(exc)
    for path in ['/','/api/status','/vendor/three.min.js']:
        values['existing_server'].append(probe(8766,path))
    try:
        instance=app.LocalHTTPServer(('127.0.0.1',8767),app.Handler)
        thread=threading.Thread(target=instance.serve_forever,daemon=True);thread.start()
        try:
            duplicate=app.LocalHTTPServer(('127.0.0.1',8767),app.Handler)
            duplicate.server_close()
            values['duplicate_bind_rejected']=False
        except OSError as exc:
            values['duplicate_bind_rejected']=True
            values['duplicate_bind_error']=str(exc)
        for path in ['/','/api/status','/assets/models/manifest.json','/assets/models/A320.glb']:
            values['self_server'].append(probe(8767,path))
        code="import urllib.request;opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));r=opener.open('http://127.0.0.1:8767/',timeout=3);print(r.status,len(r.read()))"
        child=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=7)
        values['child_probe']={'returncode':child.returncode,'stdout':child.stdout,'stderr':child.stderr}
        instance.shutdown();instance.server_close();thread.join(3)
    except Exception as exc:values['self_server_error']=str(exc)
    target=SYSTEM.parent/'reports/local_server_probe.json';target.write_text(json.dumps(values,indent=2),encoding='utf-8')
    print(json.dumps(values,indent=2))

if __name__=='__main__':main()
