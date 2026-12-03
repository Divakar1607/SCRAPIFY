document.addEventListener("DOMContentLoaded", () => {
  // 1. Current Date in Topbar
  const dateEl = document.getElementById("current-date");
  if (dateEl) {
    dateEl.textContent = new Date().toLocaleDateString(undefined, {
      weekday: "short",
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  }

  // 2. Intro Video Mute Toggle
  const introVideo = document.getElementById("scrapify-intro-video");
  const muteBtn = document.getElementById("toggle-mute-btn");
  if (introVideo && muteBtn) {
    muteBtn.addEventListener("click", () => {
      introVideo.muted = !introVideo.muted;
      muteBtn.textContent = introVideo.muted ? "🔊 Unmute" : "🔇 Mute";
    });
  }

  // 3. Mouse-responsive 3D Floating Browser
  const browser3d = document.getElementById("hero-3d-browser");
  if (browser3d && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    document.addEventListener("mousemove", (e) => {
      const x = (window.innerWidth / 2 - e.clientX) / 45;
      const y = (window.innerHeight / 2 - e.clientY) / 45;
      browser3d.style.transform = `rotateY(${-8 + x}deg) rotateX(${5 + y}deg)`;
    });
  }

  // 4. Subtle Purple & Orange Particle Background
  const canvas = document.getElementById("bg-particles");
  if (canvas && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const ctx = canvas.getContext("2d");
    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = window.innerHeight);
    window.addEventListener("resize", () => {
      w = canvas.width = window.innerWidth;
      h = canvas.height = window.innerHeight;
    });

    const particles = Array.from({ length: 36 }, (_, i) => ({
      x: Math.random() * w,
      y: Math.random() * h,
      r: Math.random() * 2.2 + 0.8,
      vx: (Math.random() - 0.5) * 0.35,
      vy: (Math.random() - 0.5) * 0.35,
      color: i % 2 === 0 ? "rgba(168, 85, 247, 0.55)" : "rgba(249, 115, 22, 0.45)",
    }));

    function drawParticles() {
      ctx.clearRect(0, 0, w, h);
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > w) p.vx *= -1;
        if (p.y < 0 || p.y > h) p.vy *= -1;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.fill();
      }
      requestAnimationFrame(drawParticles);
    }
    drawParticles();
  }

  // 5. Demo Mode Toggle on Dashboard
  const demoToggle = document.getElementById("demo-mode-toggle");
  const urlInput = document.getElementById("scrape-url");
  if (demoToggle && urlInput) {
    demoToggle.addEventListener("change", () => {
      if (demoToggle.checked) {
        urlInput.value = "https://demo.scrapify.local/tech-headlines";
        urlInput.readOnly = true;
      } else {
        urlInput.value = "";
        urlInput.readOnly = false;
      }
    });
  }

  // 6. Main Scraping Form
  const scrapeForm = document.getElementById("scrape-form");
  if (scrapeForm) {
    scrapeForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("start-scrape-btn");
      const statusMsg = document.getElementById("scrape-status-msg");
      const progressBox = document.getElementById("live-progress-box");
      const stagesList = document.getElementById("stages-list");
      const metricsEl = document.getElementById("live-metrics");
      const actionsEl = document.getElementById("live-result-actions");

      btn.disabled = true;
      statusMsg.textContent = "Running scraping pipeline...";
      progressBox.style.display = "block";
      stagesList.innerHTML = '<div class="stage-pill">Validating URL...</div>';
      actionsEl.innerHTML = "";

      try {
        const res = await fetch("/api/scrape", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            url: urlInput.value,
            extraction_type: document.getElementById("extraction-type").value,
            max_results: document.getElementById("max-results").value,
            output_format: document.getElementById("output-format").value,
            css_selector: document.getElementById("css-selector").value,
            demo_mode: demoToggle ? demoToggle.checked : false,
          }),
        });
        const data = await res.json();
        stagesList.innerHTML = (data.stages || [])
          .map(
            (s) =>
              `<div class="stage-pill ${s.status === "done" ? "done" : ""}"><strong>${s.stage}</strong><br/><span style="color:var(--text-secondary)">${s.detail}</span></div>`
          )
          .join("");

        if (!res.ok || !data.ok) {
          statusMsg.textContent = data.error || "Scraping failed.";
          statusMsg.style.color = "#FCA5A5";
          metricsEl.textContent = "";
        } else {
          const t = data.task;
          statusMsg.textContent = `Completed! Extracted ${t.total_records} items.`;
          statusMsg.style.color = "#86EFAC";
          metricsEl.textContent = `HTTP ${t.http_status} • ${t.elapsed_ms} ms • ${t.total_records} records`;
          actionsEl.innerHTML = `
            <a href="/results/${t.task_id}" class="btn btn-primary btn-sm">View Results</a>
            <a href="/export/${t.task_id}/${t.output_format}" class="btn btn-secondary btn-sm">Download ${t.output_format.toUpperCase()}</a>
          `;
        }
      } catch (err) {
        statusMsg.textContent = "Network error while contacting SCRAPIFY backend.";
        statusMsg.style.color = "#FCA5A5";
      } finally {
        btn.disabled = false;
      }
    });
  }

  // 7. HTML Inspector Form
  const inspectorForm = document.getElementById("inspector-form");
  if (inspectorForm) {
    inspectorForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("inspect-error");
      const resultsBox = document.getElementById("inspector-results");
      errEl.textContent = "";

      try {
        const res = await fetch("/api/inspect", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            url: document.getElementById("inspect-url").value,
            css_selector: document.getElementById("inspect-selector").value,
            demo_mode: document.getElementById("inspect-demo-toggle").checked,
          }),
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          errEl.textContent = data.error || "Inspection failed.";
          return;
        }
        const ins = data.inspection;
        resultsBox.style.display = "grid";
        document.getElementById("inspect-counts").innerHTML = `
          <span class="badge badge-demo">Headings: ${ins.counts.headings}</span>
          <span class="badge badge-demo">Paragraphs: ${ins.counts.paragraphs}</span>
          <span class="badge badge-demo">Links: ${ins.counts.links}</span>
          <span class="badge badge-demo">Images: ${ins.counts.images}</span>
        `;
        document.getElementById("inspect-html-preview").textContent = ins.html_preview;

        const previewEl = document.getElementById("inspect-extracted-preview");
        const items = ins.custom_matches.length ? ins.custom_matches : ins.headings;
        previewEl.innerHTML = items
          .map(
            (m) =>
              `<div class="stage-pill done"><strong>&lt;${m.tag}&gt;</strong> ${m.text}</div>`
          )
          .join("") || '<div style="color:var(--text-secondary)">No matching elements found.</div>';
      } catch {
        errEl.textContent = "Failed to inspect URL.";
      }
    });
  }

  // 8. Search & Filters
  const headlineSearch = document.getElementById("headline-search");
  const headlineSource = document.getElementById("headline-source-filter");
  function filterHeadlines() {
    const q = (headlineSearch?.value || "").toLowerCase();
    const src = headlineSource?.value || "";
    document.querySelectorAll(".headline-card").forEach((card) => {
      const matchQ = card.dataset.title.includes(q);
      const matchSrc = !src || card.dataset.source === src;
      card.style.display = matchQ && matchSrc ? "flex" : "none";
    });
  }
  headlineSearch?.addEventListener("input", filterHeadlines);
  headlineSource?.addEventListener("change", filterHeadlines);

  const quoteSearch = document.getElementById("quote-search");
  const quoteCat = document.getElementById("quote-category-filter");
  function filterQuotes() {
    const q = (quoteSearch?.value || "").toLowerCase();
    const cat = (quoteCat?.value || "").toLowerCase();
    document.querySelectorAll(".quote-card").forEach((card) => {
      const matchQ = card.dataset.text.includes(q);
      const matchCat = !cat || card.dataset.categories.includes(cat);
      card.style.display = matchQ && matchCat ? "flex" : "none";
    });
  }
  quoteSearch?.addEventListener("input", filterQuotes);
  quoteCat?.addEventListener("change", filterQuotes);

  const historySearch = document.getElementById("history-search");
  historySearch?.addEventListener("input", () => {
    const q = historySearch.value.toLowerCase();
    document.querySelectorAll("#history-table tbody tr").forEach((row) => {
      row.style.display = row.dataset.domain.includes(q) ? "" : "none";
    });
  });

  // 9. Copy, Save & Delete Actions
  document.querySelectorAll(".copy-text-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(btn.dataset.copy || "");
      const orig = btn.textContent;
      btn.textContent = "✓ Copied";
      setTimeout(() => (btn.textContent = orig), 1200);
    });
  });

  document.querySelectorAll(".save-item-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await fetch("/api/save-item", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          type: btn.dataset.type,
          title: btn.dataset.title,
          author: btn.dataset.author || "",
          source: btn.dataset.source || "",
          url: btn.dataset.url || "",
        }),
      });
      if (res.ok) {
        btn.textContent = "✓ Saved";
        btn.disabled = true;
      }
    });
  });

  document.querySelectorAll(".delete-saved-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await fetch(`/api/delete-item/${btn.dataset.id}`, { method: "DELETE" });
      if (res.ok) btn.closest("article")?.remove();
    });
  });

  document.querySelectorAll(".delete-history-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await fetch(`/api/history/${btn.dataset.id}`, { method: "DELETE" });
      if (res.ok) btn.closest("tr")?.remove();
    });
  });
});
