(function () {
  // ---------- Runner page ----------
  function initRunner() {
    const statusEl = document.getElementById("status");
    const outputEl = document.getElementById("output");
    if (!statusEl) return; // only the Runner page has these

    const stopBtn = document.getElementById("stop");
    const reportLink = document.getElementById("report-link");
    let timer = null;

    function render(s) {
      statusEl.textContent = s.status;
      statusEl.className = "badge " + s.status;
      if (s.run_id) outputEl.textContent = s.output || "Starting...";
      outputEl.scrollTop = outputEl.scrollHeight;
      const running = s.status === "running";
      document.querySelectorAll("button.run, #run-selected").forEach((b) => (b.disabled = running));
      stopBtn.disabled = !running;
      reportLink.hidden = running || !s.report;
      if (!reportLink.hidden) reportLink.href = `/report/${s.run_id}/`;
      if (running && !timer) timer = setInterval(refresh, 1000);
      if (!running && timer) { clearInterval(timer); timer = null; }
    }

    async function refresh() {
      render(await (await fetch("/api/status")).json());
    }

    async function start(targets) {
      if (!targets.length) return alert("Pick at least one test file.");
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ targets }),
      });
      if (!res.ok) return alert((await res.json()).error);
      refresh();
    }

    document.querySelectorAll("button.run").forEach((b) =>
      b.addEventListener("click", () => start([b.dataset.target]))
    );
    document.getElementById("run-selected").addEventListener("click", () =>
      start([...document.querySelectorAll(".pick:checked")].map((c) => c.value))
    );
    stopBtn.addEventListener("click", async () => {
      const res = await fetch("/api/stop", { method: "POST" });
      if (!res.ok) alert((await res.json()).error);
      refresh();
    });

    refresh();
  }

  // ---------- Re-run / Run all / Delete buttons (Dashboard and History) ----------
  document.addEventListener("click", async (e) => {
    const rerun = e.target.closest("[data-rerun]");
    if (rerun) {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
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
  document.querySelectorAll(".bar[data-pct]").forEach((bar) => {
    bar.style.height = bar.dataset.pct + "%";
  });
  initRunner();
})();