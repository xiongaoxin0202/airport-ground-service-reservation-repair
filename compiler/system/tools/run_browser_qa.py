"""Run the local browser QA and its exclusive HTTP server in one tool lifecycle."""
from pathlib import Path
import json
import multiprocessing
import subprocess
import sys
import threading
import time

SYSTEM=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SYSTEM))
import server as app

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    instance=app.LocalHTTPServer(('127.0.0.1',8767),app.Handler)
    thread=threading.Thread(target=instance.serve_forever,daemon=True);thread.start()
    print('Exclusive M8 QA server ready: http://127.0.0.1:8767/',flush=True)
    started=time.perf_counter()
    try:
        child=subprocess.run(['node',str(SYSTEM/'web/qa_browser.js'),'http://127.0.0.1:8767/'],
                             capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=300)
        log=child.stdout+'\nSTDERR\n'+child.stderr
        (SYSTEM.parent/'reports/browser_qa_execution.log').write_text(log,encoding='utf-8')
        report={'returncode':child.returncode,'wall_seconds':time.perf_counter()-started,
                'server':'exclusive localhost 8767 in same Python process lifecycle',
                'browser_report':'system/web/qa/browser_report.json',
                'log':'reports/browser_qa_execution.log'}
        (SYSTEM.parent/'reports/browser_qa_runner.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report),flush=True)
        print(log[-6000:],flush=True)
        return child.returncode
    finally:
        for job in app.JOBS.values():
            if job['status'] in ('queued','running'):job['_cancel'].set()
        instance.shutdown();instance.server_close();thread.join(3)

if __name__=='__main__':
    multiprocessing.freeze_support()
    raise SystemExit(main())
