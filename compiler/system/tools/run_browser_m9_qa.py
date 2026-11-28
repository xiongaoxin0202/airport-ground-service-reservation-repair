"""Same-lifecycle exclusive local server and real M9 browser verification."""
from pathlib import Path
import sys,threading,multiprocessing,subprocess,json,time,shutil
SYSTEM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SYSTEM))
import server
if __name__=='__main__':
    multiprocessing.freeze_support()
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8',errors='replace')
    http=server.LocalHTTPServer(('127.0.0.1',0),server.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    started=time.perf_counter()
    try:
        script='qa_catalog_m9_layout.js' if '--layout-only' in sys.argv else 'qa_browser_m9.js'
        r=subprocess.run(['node',str(SYSTEM/'web'/script),f'http://127.0.0.1:{http.server_address[1]}/'],capture_output=True,text=True,encoding='utf8',errors='replace',timeout=360)
        (SYSTEM.parent/'reports/browser_m9_execution.log').write_text(r.stdout+'\nSTDERR\n'+r.stderr,encoding='utf8')
        result=dict(passed=r.returncode==0,returncode=r.returncode,seconds=time.perf_counter()-started,mode='catalog layout recheck' if '--layout-only' in sys.argv else 'full browser verification')
        if r.returncode==0:shutil.copy2(SYSTEM/'web/qa_m9/browser_m9_validation.json',SYSTEM.parent/'reports/browser_m9_validation.json')
        (SYSTEM.parent/'reports/browser_m9_runner.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result));print((r.stdout+r.stderr)[-5500:])
        raise SystemExit(r.returncode)
    finally:
        for job in server.JOBS.values():
            if job['status'] in ('queued','running'):job['_cancel'].set()
        http.shutdown();http.server_close();thread.join(3)
