# Windows desktop distribution

This recipe builds a standalone x64 NSIS installer. It includes the unmodified Daymark application files, the official CPython 3.14.11 x64 embeddable runtime and SQLite, the desktop launcher, and a per-user setup/uninstaller. It does not install a model, touch system Python, configure PATH, register an auto-start, contact a cloud service, or request elevation. See Windows-Guide.txt for user instructions.

Place this folder at packaging/windows in the Daymark project. With Python 3.10+ and NSIS 3.11+ available:

    python packaging/windows/build.py --source . --out dist

Supply --runtime PATH for an offline build, and --makensis PATH for an explicitly installed compiler. The runtime ZIP must match the SHA-256 digest published at https://www.python.org/downloads/release/python-31411/. NSIS needs the amd64-unicode stub and plugins. The app's isolated import path is the only change to the official embed distribution. The EXE is unsigned; authenticating the Python ZIP does not sign the installer.

Verify clean install, loopback and uninstallation in a disposable native Windows x64 account, with no pre-existing Daymark installation:

    powershell -File packaging/windows/smoke.ps1 -Setup dist/Daymark-Workbench-0.2.0-Windows-x64-Setup.exe

The script checks installer exit status, Start menu target/args, uninstall registration, real embedded interpreter/SQLite, Worksheet, local-only listener, uninstallation and data retention; it does not open a browser or use a cloud model. An interactive check should also confirm the optional Finish checkbox and Windows default browser. To independently inspect the published binary on Linux, run 7-Zip's test and extract it into a new directory, then:

    python packaging/windows/check_payload.py --extracted extracted --dist dist --source-zip Daymark-Workbench-0.2-Source.zip --runtime python-3.14.11-embed-amd64.zip

The extraction smoke runs the bundled *application files* with the host interpreter. It is not a substitute for a native Windows run. No inference model or external API is exercised.
