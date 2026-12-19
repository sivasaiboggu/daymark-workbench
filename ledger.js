(function (root) {
  "use strict";

  // A printed walkthrough with an intentional checkpoint. This never drives the workbench.
  const doc = root.document;
  if (!doc) return;
  const form = doc.querySelector(".guide-stop");
  const stages = Array.from(form.querySelectorAll("input[name='guide-stop']"));
  const controls = doc.querySelector(".ledger-controls");
  const play = doc.getElementById("ledger-play");
  const reset = doc.getElementById("ledger-reset");
  const label = doc.getElementById("ledger-button-label");
  const icon = doc.getElementById("ledger-icon");
  const status = doc.getElementById("ledger-status");
  const motion = root.matchMedia("(prefers-reduced-motion: reduce)");
  const motionToggle = doc.getElementById("motion-toggle");
  const names = ["Schedule", "Review", "Worker", "Result"];
  let index = Math.max(0, stages.findIndex(stage => stage.checked));
  let timer;
  let version = 0;

  function stop() {
    version += 1;
    if (timer !== undefined) root.clearTimeout(timer);
    timer = undefined;
  }

  function update(stage, announcement) {
    index = stage;
    stages[index].checked = true;
    form.dataset.stage = names[index].toLowerCase();
    form.dataset.play = String(timer !== undefined);
    label.textContent = timer !== undefined ? "Pause" :
      ["Play walkthrough", "Show approved run", "Continue to result", "Play again"][index];
    icon.textContent = timer !== undefined ? "Ⅱ" : "▷";
    if (announcement !== undefined) status.textContent = announcement;
  }

  function select(stage, announcement) {
    stop();
    update(stage, announcement);
  }

  function advance(from, to, message, duration) {
    if (motion.matches || doc.body.dataset.motion === "off") {
      if (from === 2) select(from, "Worker illustration selected.");
      else select(to, message);
      return;
    }
    const ticket = version;
    timer = root.setTimeout(() => {
      if (version === ticket) select(to, message);
    }, duration);
    update(from, "Playing the example.");
  }

  form.addEventListener("change", event => {
    const stage = stages.indexOf(event.target);
    if (stage >= 0) select(stage, "");
  });

  play.addEventListener("click", () => {
    if (timer !== undefined) {
      select(index, "Walkthrough paused.");
    } else if (index === 1) {
      // A dedicated click is needed at the approval checkpoint.
      advance(2, 3, "Example result ready.", 1600);
    } else if (index === 2) {
      select(3, "Example result ready.");
    } else {
      advance(0, 1, "Waiting for your decision. Choose Show approved run to continue.", 1200);
    }
  });

  reset.addEventListener("click", () => select(0, "Walkthrough reset."));
  const syncMotion = () => {
    if (timer !== undefined && (motion.matches || doc.body.dataset.motion === "off")) {
      select(index, "Walkthrough paused.");
    }
  };
  motion.addEventListener?.("change", syncMotion);
  motionToggle.addEventListener("click", syncMotion);
  doc.addEventListener("visibilitychange", () => {
    if (doc.hidden && timer !== undefined) select(index, "Walkthrough paused.");
  });
  update(index);
  controls.hidden = false;
})(window);
