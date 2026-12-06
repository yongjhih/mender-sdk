(() => {
  const root = document.documentElement;

  // Theme toggle
  const themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (next === "dark") {
        root.setAttribute("data-theme", "dark");
      } else {
        root.removeAttribute("data-theme");
      }
      localStorage.setItem("mender-sdk-theme", next);
    });
  }

  // Mobile sidebar drawer
  const menuBtn = document.getElementById("menu-toggle");
  const sidebar = document.getElementById("sidebar");
  if (menuBtn && sidebar) {
    const closeMenu = () => {
      sidebar.classList.remove("is-open");
      menuBtn.setAttribute("aria-expanded", "false");
    };
    menuBtn.addEventListener("click", () => {
      const open = sidebar.classList.toggle("is-open");
      menuBtn.setAttribute("aria-expanded", String(open));
    });
    sidebar.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", closeMenu);
    });
  }

  // Tabs (Sync / Async / CLI / Docker)
  document.querySelectorAll("[data-tabs]").forEach((container) => {
    const triggers = Array.from(container.querySelectorAll('[role="tab"]'));
    const panels = Array.from(container.querySelectorAll('[role="tabpanel"]'));

    const activate = (target) => {
      triggers.forEach((btn) => {
        const active = btn === target;
        btn.classList.toggle("is-active", active);
        btn.setAttribute("aria-selected", String(active));
      });
      const panelId = target.getAttribute("aria-controls");
      panels.forEach((panel) => {
        panel.hidden = panel.id !== panelId;
      });
    };

    triggers.forEach((btn) => {
      btn.addEventListener("click", () => activate(btn));
    });
  });

  // Copy buttons
  document.querySelectorAll(".copy-btn").forEach((btn) => {
    let resetTimer = null;
    btn.dataset.label = btn.textContent;
    btn.addEventListener("click", async () => {
      const targetId = btn.getAttribute("data-copy-target");
      const text = targetId
        ? document.getElementById(targetId)?.textContent ?? ""
        : btn.getAttribute("data-copy") ?? "";
      if (resetTimer) clearTimeout(resetTimer);
      try {
        await navigator.clipboard.writeText(text.trim());
        btn.textContent = "Copied";
        resetTimer = setTimeout(() => {
          btn.textContent = btn.dataset.label ?? "Copy";
          resetTimer = null;
        }, 1400);
      } catch {
        btn.textContent = "Select to copy";
      }
    });
  });

  // Endpoint filter + `/` keyboard shortcut
  const filterInput = document.getElementById("api-filter");
  const apiTable = document.getElementById("api-table");
  const filterStatus = document.getElementById("filter-status");
  const apiEmpty = document.getElementById("api-empty");

  if (filterInput && apiTable && filterStatus && apiEmpty) {
    const rows = Array.from(apiTable.querySelectorAll("tbody tr"));
    const applyFilter = () => {
      const q = filterInput.value.trim().toLowerCase();
      let visible = 0;
      rows.forEach((row) => {
        const hay = `${row.textContent} ${row.dataset.search ?? ""}`.toLowerCase();
        const match = !q || hay.includes(q);
        row.hidden = !match;
        if (match) visible += 1;
      });
      filterStatus.textContent = q
        ? `${visible} of ${rows.length} methods`
        : `Showing all ${rows.length} methods`;
      apiTable.parentElement.hidden = visible === 0;
      apiEmpty.hidden = visible !== 0;
    };

    filterInput.addEventListener("input", () => {
      applyFilter();
      if (filterInput.value.trim()) {
        document.getElementById("api-reference")?.scrollIntoView({ behavior: "smooth" });
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "/" && document.activeElement !== filterInput) {
        const tag = document.activeElement?.tagName;
        if (tag !== "INPUT" && tag !== "TEXTAREA") {
          event.preventDefault();
          filterInput.focus();
        }
      } else if (event.key === "Escape" && document.activeElement === filterInput) {
        filterInput.value = "";
        applyFilter();
        filterInput.blur();
      }
    });
  }

  // Active TOC highlight on scroll
  const tocLinks = Array.from(document.querySelectorAll(".toc-link"));
  const sections = tocLinks
    .map((link) => document.querySelector(link.getAttribute("href")))
    .filter(Boolean);

  if ("IntersectionObserver" in window && sections.length) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const id = `#${entry.target.id}`;
            tocLinks.forEach((link) => {
              link.classList.toggle("is-active", link.getAttribute("href") === id);
            });
          }
        });
      },
      { rootMargin: "-20% 0px -70% 0px" }
    );
    sections.forEach((sec) => observer.observe(sec));
  }
})();
