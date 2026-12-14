import os, shutil, glob, pefile, json
from pathlib import Path
env=Path('env'); out=Path('dist/Wall5Treet Player'); rt=out/'runtime'
shutil.rmtree('dist',ignore_errors=True); rt.mkdir(parents=True)
def cp(src,rel):
    d=rt/rel; d.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,d); return d
copied=[]
for f in ['python.exe','pythonw.exe']+[p.name for p in env.glob('*.dll')]: copied.append(cp(env/f,f))
shutil.copytree(env/'Lib',rt/'Lib',ignore=shutil.ignore_patterns('site-packages','test','tests','idlelib','tkinter','turtledemo','ensurepip','lib2to3','unittest','sqlite3','dbm','curses','msilib','xmlrpc','wsgiref','distutils','pydoc.py','doctest.py','_pydecimal.py','mailbox.py','config-*','__pycache__','pydoc_data','venv'),dirs_exist_ok=True)
for p in (env/'DLLs').glob('*'):
    if p.suffix.lower() in('.pyd','.dll') and not p.name.startswith(('_test','_tkinter','_ctypes_test','_sqlite3','sqlite3','_decimal','_msi','winsound')): copied.append(cp(p,'DLLs/'+p.name))
sp=env/'Lib/site-packages'
shutil.copytree(sp/'shiboken6',rt/'Lib/site-packages/shiboken6',ignore=shutil.ignore_patterns('__pycache__','*.pyi','*.lib'))
copied+=list((rt/'Lib/site-packages/shiboken6').rglob('*.pyd'))+list((rt/'Lib/site-packages/shiboken6').rglob('*.dll'))
P=sp/'PySide6'
for p in list(P.glob('*.py'))+list(P.glob('*.dll'))+[x for m in ('Core','Gui','Widgets','Multimedia','MultimediaWidgets','Network','OpenGL','OpenGLWidgets') for x in P.glob(f'Qt{m}.*pyd')]:
    d=cp(p,'Lib/site-packages/PySide6/'+p.name)
    if d.suffix!='.py': copied.append(d)
if (P/'support').is_dir(): shutil.copytree(P/'support',rt/'Lib/site-packages/PySide6/support',ignore=shutil.ignore_patterns('__pycache__'))
pl=env/'Library/lib/qt6/plugins'
for pat in ['platforms/qwindows.dll','styles/*.dll','imageformats/qico.dll','imageformats/qjpeg.dll','multimedia/ffmpegmediaplugin.dll','tls/*.dll','iconengines/*.dll']:
    for p in pl.glob(pat): copied.append(cp(p,'Library/lib/qt6/plugins/'+str(p.relative_to(pl))))
# pull in every DLL these depend on
index={p.name.lower():p for p in (env/'Library/bin').glob('*.dll')}
# The player only decodes. Replace encoder-only (and SVG rendering) libraries with tiny placeholders.
import subprocess
STUB=('libx264','libx265','svtav1enc','aom','rsvg')
want={}
for f in (env/'Library/bin').glob('av*.dll'):
    pe=pefile.PE(str(f))
    for e in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]):
        n=e.dll.decode()
        if n.lower().startswith(STUB):
            assert all(i.name for i in e.imports),n
            want.setdefault(n,set()).update(i.name.decode() for i in e.imports)
    pe.close()
Path('stubs').mkdir(exist_ok=True)
for n,syms in want.items():
    c=Path('stubs')/(n+'.c')
    c.write_text(''.join(f'__declspec(dllexport) long long {s}(void){{return 0;}}\n' for s in sorted(syms)))
    subprocess.run(['x86_64-w64-mingw32-gcc','-shared','-s','-fno-builtin','-o',str(Path('stubs')/n),str(c)],check=True)
    index[n.lower()]=Path('stubs')/n
print('stubbed:',sorted(want))
have={p.name.lower() for p in copied}; todo=list(copied); missing=set()
while todo:
    f=todo.pop(); pe=pefile.PE(str(f),fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
    for e in list(getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]))+list(getattr(pe,'DIRECTORY_ENTRY_DELAY_IMPORT',[])):
        n=e.dll.decode().lower()
        if n in have: continue
        if n in index: have.add(n); todo.append(cp(index[n],'Library/bin/'+index[n].name))
        else: missing.add(n)
    pe.close()
print('system/missing:',sorted(missing))
# the player's own exe hosts Python, so the generic python programs are not shipped
for f in ('python.exe','pythonw.exe'): (rt/f).unlink()
# licences of every bundled package
lic=out/'licenses'; lic.mkdir()
root=Path('root/pkgs')
rows=[]
shutil.copy2('LICENSE',lic/'GPL-3.0.txt')
for m in (env/'conda-meta').glob('*.json'):
    j=json.load(open(m)); rows.append(f"{j['name']} {j['version']}  ({j.get('license','?')})  {j.get('url','')}")
    for src in root.rglob(f"{j['name']}-{j['version']}-{j['build']}/info/licenses"):
        shutil.copytree(src,lic/j['name'],dirs_exist_ok=True)
(lic/'PACKAGES.txt').write_text("Wall5Treet Player is free software under the GPL-3.0. Source code: https://github.com/"+os.environ.get('REPO','')+"\nEncoder libraries (x264, x265, SVT-AV1, aom) and librsvg are replaced by empty placeholders, since a player does not use them.\nBundled packages (from conda-forge):\n\n"+"\n".join(sorted(rows))+"\n")
for f in ['build/wall5treet.pyc','build/effects.pyc','build/dsp.dll','app/icon.ico','LICENSE']: shutil.copy2(f,out)
