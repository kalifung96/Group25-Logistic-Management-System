"""Run service and HTTP checks with an isolated database and automatic free port."""
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
E=ROOT/'evidence';E.mkdir(exist_ok=True)
unit=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=ROOT,capture_output=True,text=True)
(E/'v3-service-tests.txt').write_text(unit.stdout+unit.stderr)
print(unit.stdout+unit.stderr)
if unit.returncode:sys.exit(unit.returncode)
with tempfile.TemporaryDirectory(prefix='group25-verify-') as td:
    with (E/'v3-server-log.txt').open('w') as err:
        proc=subprocess.Popen([sys.executable,'-u','app.py','--port','0','--db',str(Path(td)/'isolated.db')],cwd=ROOT,stdout=subprocess.PIPE,stderr=err,text=True)
        try:
            line=proc.stdout.readline().strip()
            if ' running at ' not in line:raise RuntimeError('Test server did not start; see evidence/v3-server-log.txt')
            url=line.split(' running at ',1)[1]
            smoke=subprocess.run([sys.executable,'tests/http_smoke.py','--base-url',url],cwd=ROOT,capture_output=True,text=True)
            (E/'v3-http-tests.txt').write_text(smoke.stdout+smoke.stderr)
            print(smoke.stdout+smoke.stderr)
            if smoke.returncode:sys.exit(smoke.returncode)
        finally:
            proc.terminate();proc.wait(timeout=10)
print('All checks passed. Your demonstration database was not changed.')
