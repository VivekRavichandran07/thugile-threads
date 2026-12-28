import io, subprocess, tarfile, tempfile
from pathlib import Path
root = Path(__file__).resolve().parents[1]
archive = subprocess.check_output(['git','archive','HEAD'], cwd=root)
with tempfile.TemporaryDirectory(prefix='thugile-deploy-') as folder:
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        for member in source.getmembers():
            path = Path(member.name)
            if not member.isfile() or path.name.startswith('.env') or '.db' in path.name or '.sqlite' in path.name: continue
            target = Path(folder)/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.extractfile(member).read())
    subprocess.run(['railway','up',folder,'--path-as-root','--detach','--project','d5993a4b-742d-4740-a8d0-22a0883d59f9',
        '--environment','e7f24d83-a104-42f4-8454-aa7d14981214','--service','ef365bd2-f843-4af4-88b2-1edc9deabf4c',
        '--message','Replace Festive Wear with Soft Silk'], cwd=root, check=True)
