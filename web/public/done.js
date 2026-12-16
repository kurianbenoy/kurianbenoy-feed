// Cross off posts from people you follow. What you cross off is kept in this browser's
// localStorage, keyed by the post's URL; nothing is sent anywhere.
(() => {
  const KEY = "kfeed:done";
  const load = () => {
    try {
      return new Set(JSON.parse(localStorage.getItem(KEY) || "[]"));
    } catch {
      return new Set();
    }
  };
  const save = (s) => {
    try {
      localStorage.setItem(KEY, JSON.stringify([...s]));
    } catch {}
  };
  const done = load();

  for (const list of document.querySelectorAll("[data-crossable]")) {
    const items = [...list.querySelectorAll("li[data-url]")];
    const status = document.createElement("p");
    status.className = "note crossed";
    status.setAttribute("aria-live", "polite");
    const showAll = document.createElement("button");
    showAll.type = "button";
    showAll.className = "linkish";
    list.after(status);

    let showing = false;
    let lastUrl = null;

    const render = () => {
      let hidden = 0;
      for (const li of items) {
        const isDone = done.has(li.dataset.url);
        li.classList.toggle("is-done", isDone);
        li.hidden = isDone && !showing;
        if (isDone) hidden++;
        const b = li.querySelector("button.cross");
        b.textContent = isDone ? "Undo" : "Done";
        b.setAttribute("aria-pressed", String(isDone));
      }
      status.replaceChildren();
      if (hidden === items.length && !showing) {
        status.append("All caught up. ");
      }
      if (hidden) {
        status.append(`${hidden} crossed off. `);
        if (lastUrl && done.has(lastUrl) && !showing) {
          const undo = document.createElement("button");
          undo.type = "button";
          undo.className = "linkish";
          undo.textContent = "Undo";
          undo.onclick = () => {
            done.delete(lastUrl);
            save(done);
            lastUrl = null;
            render();
          };
          status.append(undo, " · ");
        }
        showAll.textContent = showing ? "Hide them" : "Show them";
        status.append(showAll);
      }
    };

    showAll.onclick = () => {
      showing = !showing;
      render();
    };

    for (const li of items) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "cross";
      b.title = "Cross this off: it stays hidden in this browser";
      b.onclick = () => {
        const url = li.dataset.url;
        if (done.has(url)) {
          done.delete(url);
        } else {
          done.add(url);
          lastUrl = url;
        }
        save(done);
        render();
      };
      li.prepend(b);
    }

    // forget posts that have left the page, so the list does not grow for ever
    if (list.closest("[data-home]")) {
      const onPage = new Set(items.map((li) => li.dataset.url));
      for (const u of [...done]) if (!onPage.has(u)) done.delete(u);
      save(done);
    }
    render();
  }

  // another tab crossed something off
  addEventListener("storage", (e) => {
    if (e.key === KEY) location.reload();
  });
})();
