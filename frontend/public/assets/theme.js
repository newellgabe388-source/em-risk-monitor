// Runs before the page is drawn, so a saved dark theme never flashes white. Its own file, because the page forbids inline code.
try { if (localStorage.getItem("theme") === "dark") document.documentElement.dataset.theme = "dark"; } catch { /* Storage may be disabled. */ }
