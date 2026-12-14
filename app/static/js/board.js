// Drag a deal card to another column to change its stage.
// The card moves at once; if the server refuses, it goes back.
(() => {
  const board = document.querySelector(".board");
  if (!board) return;
  const csrf = document.querySelector("#csrf [name=csrfmiddlewaretoken]")?.value;
  let dragged = null;
  let justDragged = false;

  const placeholder = () => Object.assign(document.createElement("div"), { className: "drop", textContent: "No deals" });

  function refreshColumn(column) {
    const cards = column.querySelectorAll(".deal-card").length;
    column.querySelector("[data-count]").textContent = cards;
    const empty = column.querySelector(".drop, .welcome");
    if (cards && empty) empty.remove();
    if (!cards && !empty) column.append(placeholder());
  }

  async function refreshStats() {
    try {
      const html = await (await fetch(location.href, { headers: { Accept: "text/html" } })).text();
      const fresh = new DOMParser().parseFromString(html, "text/html").querySelector(".stats");
      if (fresh) document.querySelector(".stats").replaceWith(fresh);
    } catch { /* stats catch up on the next page load */ }
  }

  board.addEventListener("dragstart", (e) => {
    dragged = e.target.closest(".deal-card");
    if (!dragged) return;
    e.dataTransfer.effectAllowed = "move";
    dragged.classList.add("dragging");
  });

  board.addEventListener("dragend", () => {
    dragged?.classList.remove("dragging");
    board.querySelectorAll(".drag-over").forEach((c) => c.classList.remove("drag-over"));
    justDragged = true;
    setTimeout(() => (justDragged = false), 50);
  });

  // A drag ends with a click on some browsers; don't open the deal then.
  board.addEventListener("click", (e) => { if (justDragged) e.preventDefault(); }, true);

  board.addEventListener("dragover", (e) => {
    const column = e.target.closest(".column");
    if (!dragged || !column) return;
    e.preventDefault();
    board.querySelectorAll(".drag-over").forEach((c) => c !== column && c.classList.remove("drag-over"));
    column.classList.add("drag-over");
  });

  board.addEventListener("drop", async (e) => {
    const column = e.target.closest(".column");
    if (!dragged || !column) return;
    e.preventDefault();
    column.classList.remove("drag-over");
    const from = dragged.closest(".column");
    if (from === column) return;

    const stage = column.dataset.stage;
    let reason = "";
    if (stage === "lost") {
      reason = prompt("Why was this deal lost? (optional)");
      if (reason === null) return;
    }

    const card = dragged;
    const hint = column.querySelector(".column-hint");
    hint.after(card);
    refreshColumn(from);
    refreshColumn(column);
    card.querySelector(".deal-age").textContent = "now";

    const body = new FormData();
    body.append("stage", stage);
    body.append("lost_reason", reason);
    body.append("csrfmiddlewaretoken", csrf);
    try {
      const res = await fetch(card.dataset.moveUrl, { method: "POST", body, headers: { Accept: "application/json" } });
      if (!res.ok) throw new Error(res.status);
      refreshStats();
    } catch {
      from.querySelector(".column-hint").after(card);
      refreshColumn(from);
      refreshColumn(column);
      alert("Could not move the deal. Please try again.");
    }
  });
})();
