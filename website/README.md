# Daymark Workbench landing page

Serve `dist/` as a static directory. The product walkthrough is an interactive, deterministic sample made for the site. It does not run a Daymark workspace, call a model, or connect to an account. The public source link points to the Daymark Workbench repository.

Run `node --test tests/site.test.cjs` from this directory. No dependency install or build is required.

## Windows release

Keep both Download controls unavailable until the exact verified Windows EXE is publicly downloadable without login. Then set `dist/release.js` to the direct release asset URL under `github.com/sivasaiboggu/daymark-workbench/releases/download/` (or a separately approved installer on this same HTTPS host under `downloads/`), with the verified platform/signing note. Product links never run an installer automatically.

## Animation dependency

The checked-in browser distribution only: [Motion](https://github.com/motiondivision/motion) 12.23.26, downloaded as the official npm release without running scripts. The MIT notice is in `dist/vendor/MOTION-LICENSE.md`. Bundle SHA-256: `58ad8252f2a96b06d7a08c89bf1c7750c75b72b3502a4b536fe6b4605b90a01e`. The package archive is not published with the site. Motion is used for the app-window entrance, demo changes and feature reveals. All effects are skipped when reduced motion is preferred; the UI also works if the library is unavailable.

## V4: Follow the thread

The Daymark technical plate is original local SVG artwork. Its route draw and four port accents are illustrative, not an automatic approval simulation. To see a user-controlled result, use the separate interactive workbench. Replay is optional; Pause Motion cancels in-flight and pending effects, and the OS preference prevents them from starting. The deck and all worked examples remain available without the library.
