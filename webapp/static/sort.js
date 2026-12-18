// Click-to-sort for tables with class "sortable". Numeric columns sort by
// the cell's data-value if present, else its text.
document.querySelectorAll("table.sortable").forEach((table) => {
  const headers = table.querySelectorAll("th[data-sort]");
  headers.forEach((th) => {
    th.tabIndex = 0;
    const sort = () => {
      const idx = Array.from(th.parentNode.children).indexOf(th);
      const numeric = th.dataset.sort === "num";
      const dir = th.getAttribute("aria-sort") === "descending" ? 1 : -1;
      // Rank (#) and position default to ascending on first click.
      const next = th.getAttribute("aria-sort") ? -dir : (th.textContent.trim() === "#" || th.textContent.trim() === "Pos" || !numeric ? 1 : -1);
      const body = table.tBodies[0];
      const rows = Array.from(body.rows);
      const key = (row) => {
        const cell = row.cells[idx];
        const raw = cell.dataset.value ?? cell.textContent.trim();
        return numeric ? parseFloat(raw.replace(/[^0-9.+-]/g, "")) || 0 : raw.toLowerCase();
      };
      rows.sort((a, b) => (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0) * next);
      rows.forEach((r) => body.appendChild(r));
      headers.forEach((h) => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", next === 1 ? "ascending" : "descending");
    };
    th.addEventListener("click", sort);
    th.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sort(); } });
  });
});
