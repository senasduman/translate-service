(() => {
  const status = document.createElement("p");
  status.className = "visually-hidden";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  document.body.append(status);

  const resetTimers = new WeakMap();

  for (const panel of document.querySelectorAll("[data-copy]")) {
    const bar = panel.querySelector(".cli-term__bar, .masthead-install-bar");
    if (!bar) continue;

    const button = document.createElement("button");
    button.type = "button";
    button.className = "term-copy";
    button.textContent = "copy";
    button.setAttribute("aria-label", "Copy commands");
    bar.append(button);

    button.addEventListener("click", async () => {
      const commands = panel.getAttribute("data-copy") || "";
      try {
        if (
          !navigator.clipboard ||
          typeof navigator.clipboard.writeText !== "function"
        ) {
          throw new Error("clipboard unavailable");
        }
        await navigator.clipboard.writeText(commands);
        button.textContent = "copied";
        button.dataset.state = "copied";
        status.textContent = "Commands copied to the clipboard.";
      } catch {
        button.textContent = "failed";
        button.dataset.state = "failed";
        status.textContent = "Copy failed. Select the command text manually.";
      }

      const previous = resetTimers.get(button);
      if (previous) clearTimeout(previous);
      resetTimers.set(
        button,
        setTimeout(() => {
          button.textContent = "copy";
          delete button.dataset.state;
        }, 1800),
      );
    });
  }
})();
