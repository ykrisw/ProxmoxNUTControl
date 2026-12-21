"""Build from a clean checkout. Run from repository root."""
import gzip
import hashlib
import io
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile

template = subprocess.check_output(['git', 'show', 'HEAD:templates/index.html']).decode()
VERSION = re.search(r"\{% set version = '(\d+\.\d+\.\d+)' %\}", template)[1]
NAME = 'ProxmoxNUTControl ' + VERSION
out = Path('dist')
out.mkdir(exist_ok=True)
file = out/(NAME+'.tar.gz')
check = out/(file.name+'.sha256')
def run(args, **kwargs):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs)
    log = result.stdout.decode(errors='replace')
    print(log,flush=True)
    if result.returncode:
        print('::error::'+str(args[0])+' '+str(args[-1])+' '+log[-1600:].replace('\n','%0A'))
        result.check_returncode()


# Same bytes across OS, checkout mtimes and line-ending settings.
if '--input' not in sys.argv:
    with file.open('wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as gz:
        with tarfile.open(mode='w', fileobj=gz, format=tarfile.GNU_FORMAT) as tar:
            for line in subprocess.check_output(['git','ls-tree','-r','HEAD']).decode().splitlines():
                info, name = line.split('\t')
                if name.startswith(('desktop/', '.', 'test_desktop')):
                    continue
                data = subprocess.check_output(['git','cat-file','blob',info.split()[2]])
                member = tarfile.TarInfo(NAME+'/'+name)
                member.mode = int(info[:6],8) & 0o777
                member.size = len(data)
                tar.addfile(member,io.BytesIO(data))
    check.write_bytes(f'{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n'.encode())
else:
    if check.read_bytes() != f'{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n'.encode():
        raise ValueError('Invalid payload')
if '--server' in sys.argv:
    sys.exit()

mac = sys.platform == 'darwin'
win = sys.platform == 'win32'
assert platform.machine().lower() in (('arm64',) if mac else ('x86_64','amd64'))
args = [sys.executable,'-m','PyInstaller','--clean','--noconfirm','--windowed','--name',NAME,
        '--add-data',str(file)+':.', '--add-data',str(check)+':.', '--add-data','desktop/remote.py:.',
        '--collect-all','paramiko','--recursive-copy-metadata','paramiko',
        '--add-data','LICENSE:.']
if win:
    args += ['--onefile']
if mac:
    args += ['--target-arch','arm64','--osx-bundle-identifier','pl.pnc.installer']
run(args+['desktop/gui.py'])
if mac:
    stage = Path('DMG')
    stage.mkdir()
    app = stage/(NAME+'.app')
    (out/app.name).rename(app)
    run(['codesign','--verify','--deep','--strict',app])
    run(['hdiutil','create','-volname',NAME,'-srcfolder',stage,'-format','UDZO',out/(NAME+'.dmg')])
    mount = Path('mounted').resolve()
    run(['hdiutil','attach',out/(NAME+'.dmg'),'-readonly','-nobrowse','-mountpoint',mount])
    try:
        binary = mount/app.name/'Contents/MacOS'/NAME
        run(['lipo',binary,'-verify_arch','arm64'])
        run([binary,'--smoke'],timeout=60)
    finally:
        run(['hdiutil','detach',mount])
elif win:
    run([out/(NAME+'.exe'),'--smoke'],timeout=90)
else:
    stage = out/NAME
    (stage/NAME).rename(stage/'AppRun')
    (stage/'pnc.desktop').write_text('[Desktop Entry]\nType=Application\nName='+NAME+'\nExec=AppRun\nIcon=pnc\nCategories=Utility;\n')
    (stage/'pnc.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96"><rect width="96" height="96" rx="20" fill="#61ead1"/><path fill="#052922" d="M54 8L22 54H45L39 88L75 39H51Z"/></svg>')
    image = out/(NAME+'.AppImage')
    run(['curl','-fsSL','--retry','3','https://github.com/VHSgunzo/uruntime/releases/download/v0.8.5/uruntime-appimage-squashfs-lite-x86_64','-o', image])
    runtime = image.read_bytes()
    assert hashlib.sha256(runtime).hexdigest() == '95fcae18298788ee08e8fc29c4e33ac85dcd2b01fb631dda33d60b8ab8e5b4a5'
    assert b'URUNTIME_EXTRACT=3' in runtime
    image.write_bytes(runtime.replace(b'URUNTIME_EXTRACT=3', b'URUNTIME_EXTRACT=1'))
    run(['mksquashfs',stage,'filesystem.sqfs','-noappend','-all-root','-no-progress','-comp','zstd'])
    with image.open('ab') as dst, open('filesystem.sqfs','rb') as src:
        shutil.copyfileobj(src,dst)
    image.chmod(0o755)
    run(['xvfb-run','-a',image,'--smoke'],timeout=60)
