// Cross off posts from people you follow. What you cross off is kept in this browser's
// localStorage, keyed by the post's URL, and on the server, /api/done, so it follows you to every
// browser. If the server cannot be reached, this browser's copy is used.
(() => {
  const KEY = "kfeed:done";
  const renders = [];
  const replaceWith = (urls) => {
    done.clear();
    for (const u of urls) done.add(u);
    save(done);
    for (const r of renders) r();
  };
  const api = (init) =>
    fetch("/api/done", { ...init, headers: { "content-type": "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => j && Array.isArray(j.urls) && replaceWith(j.urls))
      .catch(() => {});
  const sync = (url, isDone) => api({ method: "POST", body: JSON.stringify({ url, done: isDone }) });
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
            sync(lastUrl, false);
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
      b.title = "Cross this off: it stays hidden";
      b.onclick = () => {
        const url = li.dataset.url;
        if (done.has(url)) {
          done.delete(url);
        } else {
          done.add(url);
          lastUrl = url;
        }
        save(done);
        sync(url, done.has(url));
        render();
      };
      li.prepend(b);
    }

    // forget posts that have left the page, so this browser's copy does not grow for ever
    // (the server forgets them after 90 days)
    if (list.closest("[data-home]")) {
      const onPage = new Set(items.map((li) => li.dataset.url));
      for (const u of [...done]) if (!onPage.has(u)) done.delete(u);
      save(done);
    }
    renders.push(render);
    render();
  }

  // what the server holds wins over this browser's copy
  if (renders.length) api({ method: "GET" });

  // another tab crossed something off: redraw from its copy. Never reload or write back here:
  // every page load writes this key, so two open tabs would keep reloading each other.
  addEventListener("storage", (e) => {
    if (e.key !== KEY) return;
    done.clear();
    for (const u of load()) done.add(u);
    for (const r of renders) r();
  });
})();
