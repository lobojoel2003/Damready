/* Search the National Inventory of Dams and claim a dam. */
(function () {
  "use strict";
  const q = document.getElementById("q");
  const state = document.getElementById("state");
  const body = document.querySelector("#results tbody");
  const claim = document.getElementById("claim");
  let timer = null;
  let seq = 0;

  function cell(text, cls) {
    const td = document.createElement("td");
    if (cls) td.className = cls;
    td.textContent = text ?? "—";
    return td;
  }
  function message(text) {
    body.replaceChildren();
    const tr = document.createElement("tr");
    const td = cell(text, "muted");
    td.colSpan = 7;
    tr.append(td);
    body.append(tr);
  }

  async function search() {
    const term = q.value.trim();
    const st = state.value.trim().toUpperCase();
    if (term.length < 2 && !st) { message("Type at least two letters to search."); return; }
    const mine = ++seq;
    const url = `${window.DAMREADY.searchUrl}?q=${encodeURIComponent(term)}&state=${encodeURIComponent(st)}`;
    const res = await fetch(url, { credentials: "same-origin" });
    if (mine !== seq) return;
    if (!res.ok) { message("Search failed. Try again."); return; }
    const { results } = await res.json();
    if (!results.length) { message("No matching dams. Check the spelling, clear the state, or enter the dam by hand."); return; }
    body.replaceChildren();
    results.forEach((r) => {
      const tr = document.createElement("tr");
      const name = document.createElement("td");
      const strong = document.createElement("strong");
      strong.textContent = r.name || "Unnamed dam";
      name.append(strong);
      if (r.river) { const s = document.createElement("div"); s.className = "muted"; s.textContent = r.river; name.append(s); }
      tr.append(name, cell(r.nid_id, "nowrap"), cell([r.city, r.county && r.county + " County", r.state].filter(Boolean).join(", ")));
      const hz = cell(""); const badge = document.createElement("span");
      badge.className = `badge hazard-${r.hazard_code}`; badge.textContent = r.hazard; hz.append(badge);
      tr.append(hz, cell(r.height_ft ? `${Math.round(r.height_ft)} ft` : "—"), cell(r.eap_prepared || "—"));
      const act = cell("");
      const btn = document.createElement("button");
      btn.className = "btn btn-sm btn-primary"; btn.type = "button"; btn.textContent = "This is my dam";
      btn.addEventListener("click", () => { claim.nid_id.value = r.nid_id; claim.submit(); });
      act.append(btn); tr.append(act);
      body.append(tr);
    });
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(search, 220); }
  q.addEventListener("input", schedule);
  state.addEventListener("input", schedule);
  if (q.value || state.value) schedule();
})();
