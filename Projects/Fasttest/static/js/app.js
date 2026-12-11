(function () {
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => [...document.querySelectorAll(sel)];
  const JSON_HEADERS = { "Content-Type": "application/json" };
  const ICON = { passed: "✓", xpass: "✓", failed: "✗", error: "✗", skipped: "–", xfail: "–" };

  // ---------- Runner page ----------
  function initRunner() {
    const statusEl = $("#status");
    if (!statusEl) return; // only the Runner page has these

    const outputEl = $("#output");
    const placeholder = outputEl.textContent;
    const liveEl = $("#live");
    const progressEl = $("#progress");
    const stopBtn = $("#stop");
    const runBtn = $("#run-selected");
    const reportLink = $("#report-link");
    const countEl = $("#count");
    let timer = null;
    let lastRun = "";
    let offset = 0;
    let running = false;

    function options() {
      return {
        browser: $("#opt-browser").value,
        headed: $("#opt-headed").checked,
        base_url: $("#opt-base-url").value,
        marker: $("#opt-marker").value,
        keyword: $("#opt-keyword").value,
      };
    }

    // A fully selected file runs as the file; a partly selected one runs its picked tests.
    function selectedTargets() {
      const targets = [];
      $$(".test-file").forEach((file) => {
        const boxes = [...file.querySelectorAll(".pick-test")];
        const picked = boxes.filter((b) => b.checked);
        if (picked.length && picked.length === boxes.length) targets.push(file.dataset.file);
        else picked.forEach((b) => targets.push(b.value));
      });
      return targets;
    }

    function syncFile(file) {
      const boxes = [...file.querySelectorAll(".pick-test")];
      const n = boxes.filter((b) => b.checked).length;
      const fileBox = file.querySelector(".pick-file");
      fileBox.checked = n > 0 && n === boxes.length;
      fileBox.indeterminate = n > 0 && n < boxes.length;
    }

    function updateCount() {
      const n = $$(".pick-test:checked").length;
      countEl.textContent = n ? `${n} selected` : "";
      runBtn.disabled = running || n === 0;
    }

    function render(s) {
      running = s.status === "running";
      statusEl.textContent = s.status;
      statusEl.className = "badge " + s.status;

      if (s.reset) outputEl.textContent = s.run_id ? "" : placeholder;
      if (s.output) {
        outputEl.textContent += s.output;
        outputEl.scrollTop = outputEl.scrollHeight;
      }
      lastRun = s.run_id || "";
      offset = s.next;

      liveEl.replaceChildren(
        ...s.tests.map((t) => {
          const li = document.createElement("li");
          li.className = t.status;
          li.textContent = `${ICON[t.status] || "•"} ${t.name}  ${t.status}`;
          return li;
        })
      );
      progressEl.hidden = !s.run_id;
      progressEl.max = s.total || Math.max(s.tests.length, 1);
      progressEl.value = s.tests.length;

      $$("button.run").forEach((b) => (b.disabled = running));
      stopBtn.disabled = !running;
      reportLink.hidden = running || !s.report;
      if (!reportLink.hidden) reportLink.href = `/report/${s.run_id}/`;
      updateCount();

      if (running && !timer) timer = setInterval(refresh, 1000);
      if (!running && timer) { clearInterval(timer); timer = null; }
    }

    async function refresh() {
      try {
        const res = await fetch(`/api/status?since=${offset}&run=${encodeURIComponent(lastRun)}`);
        render(await res.json());
      } catch {
        statusEl.textContent = "connection lost, retrying";
        statusEl.className = "badge failed";
        if (!timer) timer = setInterval(refresh, 2000);
      }
    }

    async function start(targets) {
      if (!targets.length) return;
      const res = await fetch("/api/run", {
        method: "POST",
        headers: JSON_HEADERS,
        body: JSON.stringify({ targets, options: options() }),
      });
      if (!res.ok) return alert((await res.json()).error);
      refresh();
    }

    // selection
    $$(".pick-file").forEach((box) =>
      box.addEventListener("change", () => {
        const file = box.closest(".test-file");
        file.querySelectorAll(".pick-test").forEach((t) => {
          if (!t.closest("[data-test]").hidden) t.checked = box.checked;
        });
        syncFile(file);
        updateCount();
      })
    );
    $$(".pick-test").forEach((box) =>
      box.addEventListener("change", () => {
        syncFile(box.closest(".test-file"));
        updateCount();
      })
    );
    $("#select-all").addEventListener("change", (e) => {
      $$(".test-file:not([hidden]) .pick-test").forEach((b) => {
        if (!b.closest("[data-test]").hidden) b.checked = e.target.checked;
      });
      $$(".test-file").forEach(syncFile);
      updateCount();
    });

    // search
    $("#search").addEventListener("input", (e) => {
      const q = e.target.value.trim().toLowerCase();
      $$(".test-file").forEach((file) => {
        const fileHit = file.dataset.file.toLowerCase().includes(q);
        let any = fileHit;
        file.querySelectorAll("[data-test]").forEach((row) => {
          const hit = fileHit || row.dataset.test.toLowerCase().includes(q);
          row.hidden = !hit;
          any = any || hit;
        });
        file.hidden = !any;
      });
    });

    // expand / collapse a file
    $$(".toggle").forEach((btn) =>
      btn.addEventListener("click", () => {
        const body = btn.closest(".test-file").querySelector(".tests");
        body.hidden = !body.hidden;
        btn.setAttribute("aria-expanded", String(!body.hidden));
        btn.textContent = body.hidden ? "▸" : "▾";
      })
    );

    // actions
    $$("button.run").forEach((b) => b.addEventListener("click", () => start([b.dataset.target])));
    runBtn.addEventListener("click", () => start(selectedTargets()));
    stopBtn.addEventListener("click", async () => {
      const res = await fetch("/api/stop", { method: "POST" });
      if (!res.ok) alert((await res.json()).error);
      refresh();
    });
    $("#refresh-tests").addEventListener("click", async () => {
      await fetch("/api/discover", { method: "POST" });
      location.reload();
    });

    refresh();
  }

  // ---------- Re-run / Run all / Delete buttons (Dashboard and History) ----------
  document.addEventListener("click", async (e) => {
    const rerun = e.target.closest("[data-rerun]");
    if (rerun) {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: JSON_HEADERS,
        body: JSON.stringify({ targets: JSON.parse(rerun.dataset.targets) }),
      });
      if (!res.ok) return alert((await res.json()).error);
      location.href = "/runner";
      return;
    }
    const del = e.target.closest("[data-delete]");
    if (del) {
      if (!confirm(`Delete run ${del.dataset.delete} and all its files?`)) return;
      const res = await fetch(`/api/runs/${del.dataset.delete}`, { method: "DELETE" });
      if (!res.ok) return alert((await res.json()).error);
      location.reload();
    }
  });

  // ---------- Dashboard trend bars ----------
  $$(".bar[data-pct]").forEach((bar) => {
    bar.style.height = bar.dataset.pct + "%";
  });

  initRunner();
})();