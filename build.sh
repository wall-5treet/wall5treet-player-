#!/usr/bin/env bash
# Builds "Wall5Treet Player Setup.exe" on Ubuntu Linux. Usage: ./build.sh 1.2 [owner/repository]
# Needs: gcc-mingw-w64-x86-64 binutils-mingw-w64-x86-64 nsis python3-venv curl bzip2
set -euo pipefail
cd "$(dirname "$0")"
VERSION="${1:?give a version number, for example 1.2}"
REPO="${2:-}"
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)*$ ]] || { echo "Version must look like 1.2"; exit 1; }
rm -rf build env dist stubs; mkdir -p build mm
if [ ! -x mm/bin/micromamba ]; then
  curl -fsSL https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-0.tar.bz2 | tar -xj -C mm bin/micromamba
fi
MAMBA_ROOT_PREFIX="$PWD/root" mm/bin/micromamba create -y -p "$PWD/env" --platform win-64 -f win-64.lock
python3 -m venv build/venv && build/venv/bin/pip install -q pefile
sed -e "s|^VERSION = \"[^\"]*\"|VERSION = \"$VERSION\"|" -e "s|^REPO = \"[^\"]*\"|REPO = \"$REPO\"|" app/wall5treet.py > build/wall5treet.py
printf '1 ICON "app/icon.ico"\n' > build/icon.rc
cat >> build/icon.rc <<VER
1 VERSIONINFO
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904b0"
    BEGIN
      VALUE "CompanyName", "Wall5Treet Corporations"
      VALUE "FileDescription", "Wall5Treet Player"
      VALUE "LegalCopyright", "(c) 2026 Kayiira Tonny. GPL-3.0"
      VALUE "ProductName", "Wall5Treet Player"
      VALUE "ProductVersion", "$VERSION"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
VER
x86_64-w64-mingw32-gcc -shared -O3 -s -o build/dsp.dll app/dsp.c -lm
# ship compiled bytecode instead of readable source; it must be made by the same Python version as the player uses
MAMBA_ROOT_PREFIX="$PWD/root" mm/bin/micromamba create -y -q -p "$PWD/build/py312" -c conda-forge --override-channels python=3.12
cp app/effects.py build/effects.py
build/py312/bin/python -c "
import py_compile
for n in ('wall5treet', 'effects'):
    py_compile.compile(f'build/{n}.py', cfile=f'build/{n}.pyc', dfile=f'{n}.py', optimize=2, doraise=True,
                       invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
"
x86_64-w64-mingw32-windres build/icon.rc build/icon.o
x86_64-w64-mingw32-gcc -O2 -s -municode -mwindows launcher.c build/icon.o -o build/launcher.exe -lshell32
REPO="$REPO" build/venv/bin/python assemble.py
cp build/launcher.exe "dist/Wall5Treet Player/Wall5Treet Player.exe"
makensis -V2 -DVERSION="$VERSION" installer.nsi
ls -l "Wall5Treet Player Setup.exe"
