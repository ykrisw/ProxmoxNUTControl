# ProxmoxNUTControl 1.0.5

## Budowanie / Build

Wymagania dotyczą wyłącznie komputera budującego. Użytkownik uruchamia jeden plik. W prywatnym repozytorium workflow desktop.yml buduje jeden pakiet, sprawdza go i przekazuje te same bajty trzem systemom. Kod serwera pochodzi z Git HEAD. Uruchom w katalogu głównym czystego checkoutu.

Build dependencies are for maintainers only. The workflow produces one shared server archive from Git HEAD. Build from the root of a clean checkout using Python 3.12.10 with Tk.

```sh
python -m pip install -r desktop/requirements.txt
python desktop/build.py --server
PYTHONPATH=desktop python -m unittest discover -v desktop/tests
python desktop/build.py --input
```

- Windows x64, PowerShell. Run the desktop tests on the Linux runner. For local PowerShell builds skip the POSIX test command. Windows builds use PyInstaller onefile.
- macOS ARM64. PyInstaller builds an ad hoc signed .app. hdiutil creates and mounts a read-only DMG for smoke testing. Apple Developer ID and notarization require separate credentials.
- Linux x64. Use squashfs-tools, curl, Xvfb and xauth. The build verifies the SHA-256 of uruntime v0.8.5, selects automatic extraction and packs AppDir as SquashFS. The Mint check verifies the ISO checksum against the Mint signing key and runs the packaged application in the extracted filesystem without /dev/fuse.
- Server tests run separately from a non-root account with requirements.txt installed. Use `python -m unittest -v`. See TEST-REPORT.md for NUT integration coverage.

Workflow desktop.yml uses read-only checkouts. The staging job can only attach files to a pre-existing unpublished draft matching v1.0.5 on the requested branch. Publishing is manual. Build artifacts are retained for 14 days. OS toolchains, signing metadata and timestamps can affect binary hashes. Verify the actual distributed binaries.

Projekt MIT, Krzysztof Wojciechowski. Biblioteki zachowują własne licencje. Third-party components include Python/Tk, Paramiko (LGPL), cryptography, PyNaCl, bcrypt, PyInstaller and uruntime. See desktop/requirements.txt, upstream licenses and bundled package metadata.
