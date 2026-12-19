# Daymark Workbench landing page

Serve `dist/` as a static directory. The product walkthrough is an interactive, deterministic sample made for the site. It does not run a Daymark workspace, call a model, or connect to an account. The public source link points to the Daymark Workbench repository.

Run `node --test tests/site.test.cjs` from this directory. No dependency install or build is required.

## Windows release

Keep both Download controls unavailable until the exact verified Windows EXE is publicly downloadable without login. Then set `dist/release.js` to the direct release asset URL under `github.com/sivasaiboggu/daymark-workbench/releases/download/` (or a separately approved installer on this same HTTPS host under `downloads/`), with the verified platform/signing note. Product links never run an installer automatically.

## Animation dependency

The checked-in browser distribution only: [Motion](https://github.com/motiondivision/motion) 12.23.26, downloaded as the official npm release without running scripts. The MIT notice is in `dist/vendor/MOTION-LICENSE.md`. Bundle SHA-256: `58ad8252f2a96b06d7a08c89bf1c7750c75b72b3502a4b536fe6b4605b90a01e`. The package archive is not published with the site. Motion is used for the app-window entrance, demo changes and feature reveals. All effects are skipped when reduced motion is preferred; the UI also works if the library is unavailable.

## V4: Follow the thread

The Daymark technical plate is original local SVG artwork. Its route draw and four port accents are illustrative, not an automatic approval simulation. To see a user-controlled result, use the separate interactive workbench. Replay is optional; Pause Motion cancels in-flight and pending effects, and the OS preference prevents them from starting. The deck and all worked examples remain available without the library.

## Field guide: the map drawer

The three-stop hero walks through a private-editor sorting job using three invented labels. **Review** is a cropped capture of the real workbench. **Worker** is an original explanatory drawing. **Result** shows the expected output, with a downloadable sample; it is not a screenshot of a completed job. If the display cannot start, no result is written. A printed foldout below the interactive workbench retains the earlier job-route illustration. Visitors choose each step with the pointer or the arrow keys; browsing the guide never grants approval, starts a model or provisions a VM. The guide even works without JavaScript.

To repeat the example, submit the three lines `Tide chart`, `Field map`, `Compass card` under **Tasks → Private editor · sort lines** on a configured private Linux worker. Approve the exact input, open the resulting task and download the document. It should contain the same three lines in reverse order for this input, starting with `Compass card`. No credentials or live account were used.

For optional browser coverage, install Python Playwright and its Chromium. Run `python tests/field_guide_browser.py` from this directory, or pass `--browser /path/to/chromium`. It serves the site on loopback and blocks off-origin requests. `--captures DIRECTORY` saves the desktop and mobile previews.

## Dispatch Ledger redesign

Three directions considered: a dense control room (too close to a desktop control app), a pale paper cabinet (too close to the prior Daymark), and a printed Dispatch Ledger (chosen). The ledger puts a schedule, a decision, the worker and a result in one visual thread. [Rakazo](https://rakazo.com/) made the case for showing the work early; [FreeDive](https://larrywg.github.io/freedive/) suggested letting the reader inspect states without playing a video. [Siteinspire](https://www.siteinspire.com/), [Codrops](https://tympanus.net/codrops/) and [Lapa Ninja](https://www.lapa.ninja/) informed editorial composition and how quickly the page should get to the work. No reference assets, code or layouts were copied.

The scripted walkthrough never runs a Daymark task. In the app, a schedule puts a reminder in Review while Daymark is running. It does not create or approve the editor job automatically. Review is an actual workbench screenshot; Schedule, Worker and the downloadable sample are clearly labeled illustrations. The animation waits at Review until the visitor chooses **Show approved run**; they can pause, reset or choose a stop at any time. Reduced motion replaces timed progress with discrete presses. The four native radio inputs keep arrow-key and no-JavaScript inspection intact.

### Pre-release design critique, highest impact first

1. The old top half read like a generic warm software site. The dispatch masthead gives Daymark a recognizable editorial identity.
2. The headline described work in abstract terms. The new headline states the meaningful distinction: the operator decides.
3. Static tabs hid why the work began. The first stop now shows a routine and the approval gate; playback visibly waits at that gate.
4. Scheduling must never imply execution. The routine asks for review and the operator separately stages a job.
5. Graphics must prove something. The approval is a true product capture, and the result has an inspectable text file.
6. The main first action needed to be usable now. It opens the sandbox; setup opens the public repo. No public EXE is fabricated.
7. Dense desktop widgets need space on mobile. The guide stacks, state targets remain touch-sized, and decision copy stays out of the image.
8. Timing must never control access. Direct state selection, keyboard, pause, reset and reduced motion work without waiting for transitions.
9. Lower blocks need a reason to exist. They now explain roles, repeatable routines, model choice and how to start from source in that order.
10. Visual polish must not add third-party requests. Graphics are local HTML/CSS, a local WebP and the existing SVG; no remote fonts, trackers, extra library or network calls.

### Editing the landing styles

Edit `dist/styles.css` (base) or `dist/ledger.css` (Dispatch Ledger), then run
`node website/sync-layout.cjs` from the repository root. Both layers ship in
the HTML together, so a stale or missing stylesheet cannot split the layout.
The static test checks that the inline copy matches the source styles.
