/* Damready call-down flowchart builder.
 *
 * The flowchart is a tree: each box is a contact, called by the box above
 * it, and siblings are called in order (1, 2, 3...). Drag a contact from the
 * palette onto a box to add it under that box, or onto a gap to place it
 * between boxes. Drag a box to move it, with everyone it calls. Keyboard
 * users can select a box and press the + on a contact, and reorder with the
 * arrow buttons.
 */
(function () {
  "use strict";

  const cfg = window.DAMREADY;
  const builder = document.getElementById("builder");
  const editable = builder.dataset.editable === "true";
  const contacts = JSON.parse(document.getElementById("contacts-data").textContent);
  const byId = new Map(contacts.map((c) => [c.id, c]));
  let tree = JSON.parse(document.getElementById("tree-data").textContent);
  let selected = null; // contact id of the selected box (null = observer)
  let dirty = false;
  let drag = null; // {type: "contact"|"node", id}

  const ACCENT = {
    emergency_911: "#c8102e", local_ema: "#c8102e", state_ema: "#c8102e", law_enforcement: "#c8102e",
    state_dam_safety: "#1f5fa8", nws: "#1f5fa8", engineer: "#1f5fa8",
    owner: "#13294b", operator: "#13294b", downstream: "#6b4e16", utility: "#6b4e16",
  };
  const accent = (c) => ACCENT[c.category] || "#64748b";

  const palette = document.getElementById("palette");
  const canvas = document.getElementById("tree-canvas");
  const stateEl = document.getElementById("save-state");
  const filter = document.getElementById("palette-filter");

  /* ---------- tree helpers ---------- */
  function find(id, list = tree, parent = null) {
    for (let i = 0; i < list.length; i++) {
      if (list[i].contact === id) return { node: list[i], list, index: i, parent };
      const hit = find(id, list[i].children || [], list[i]);
      if (hit) return hit;
    }
    return null;
  }
  function used() {
    const ids = new Set();
    (function walk(list) { list.forEach((n) => { ids.add(n.contact); walk(n.children || []); }); })(tree);
    return ids;
  }
  function contains(node, id) {
    return (node.children || []).some((c) => c.contact === id || contains(c, id));
  }
  function detach(id) {
    const hit = find(id);
    if (!hit) return null;
    hit.list.splice(hit.index, 1);
    return hit.node;
  }
  function childList(parentId) {
    if (parentId === null) return tree;
    const hit = find(parentId);
    hit.node.children = hit.node.children || [];
    return hit.node.children;
  }
  /* Insert `id` into the children of `parentId` at `index` (append if null). */
  function place(id, parentId, index) {
    if (parentId === id) return;
    let node = find(id)?.node;
    if (node && parentId !== null && (contains(node, parentId))) return; // no cycles
    let list = childList(parentId);
    if (node) {
      const hit = find(id);
      if (hit.list === list && index !== null && hit.index < index) index -= 1;
      detach(id);
    } else {
      node = { contact: id, note: "", children: [] };
    }
    list = childList(parentId);
    if (index === null || index > list.length) list.push(node);
    else list.splice(index, 0, node);
    changed();
  }
  function removeNode(id) {
    const hit = find(id);
    if (!hit) return;
    hit.list.splice(hit.index, 1, ...(hit.node.children || [])); // lift the people it called
    if (selected === id) selected = null;
    changed();
  }
  function move(id, delta) {
    const hit = find(id);
    const to = hit.index + delta;
    if (to < 0 || to >= hit.list.length) return;
    [hit.list[hit.index], hit.list[to]] = [hit.list[to], hit.list[hit.index]];
    changed();
  }

  /* ---------- rendering ---------- */
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") node.className = v;
      else if (k === "style") node.setAttribute("style", v);
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v);
    }
    children.flat().forEach((c) => node.append(c instanceof Node ? c : document.createTextNode(c ?? "")));
    return node;
  }

  function renderPalette() {
    const inTree = used();
    const q = (filter.value || "").toLowerCase();
    palette.replaceChildren();
    contacts
      .filter((c) => !q || [c.name, c.agency, c.title, c.category_label].join(" ").toLowerCase().includes(q))
      .forEach((c) => {
        const chip = el("div", {
          class: "chip" + (inTree.has(c.id) ? " used" : ""),
          style: `--accent:${accent(c)}`,
          draggable: editable ? "true" : null,
          title: inTree.has(c.id) ? "Already in this flowchart: drag to move" : "Drag into the flowchart",
          ondragstart: (e) => startDrag(e, "contact", c.id),
          ondragend: endDrag,
        },
          el("div", { style: "display:flex;justify-content:space-between;gap:.5rem;align-items:start" },
            el("div", {}, el("strong", {}, c.name), el("span", {}, [c.title, c.agency].filter(Boolean).join(", ") || c.category_label)),
            editable && !inTree.has(c.id)
              ? el("button", { class: "btn btn-sm", type: "button", "aria-label": `Add ${c.name} under the selected box`, onclick: () => place(c.id, selected, null) }, "+")
              : ""),
          el("span", { class: "phone", style: "font-size:.85rem;color:#0f172a" }, c.phone));
        palette.append(chip);
      });
    if (!contacts.length) palette.append(el("p", { class: "muted" }, "No contacts yet."));
  }

  function dropzone(parentId, index) {
    return el("div", {
      class: "dropzone",
      ondragover: (e) => { if (drag) { e.preventDefault(); e.currentTarget.classList.add("over"); } },
      ondragleave: (e) => e.currentTarget.classList.remove("over"),
      ondrop: (e) => { e.preventDefault(); e.currentTarget.classList.remove("over"); if (drag) place(drag.id, parentId, index); },
    }, drag ? "Drop here" : "");
  }

  function renderNodes(list, parentId) {
    const ul = el("ul", { class: parentId === null ? "tree" : "" });
    list.forEach((item, i) => {
      const c = byId.get(item.contact) || { name: "Unknown contact", phone: "", category: "other" };
      const isSel = selected === item.contact;
      const note = el("input", {
        class: "note", type: "text", value: item.note || "", maxlength: "200",
        placeholder: "Note, e.g. if no answer in 10 minutes call next",
        "aria-label": `Note for ${c.name}`, disabled: editable ? null : "disabled",
        oninput: (e) => { item.note = e.target.value; markDirty(); },
      });
      const box = el("div", {
        class: "node", style: `--accent:${accent(c)};${isSel ? "outline:3px solid #7cc4ff" : ""}`,
        draggable: editable ? "true" : null, tabindex: "0", role: "button", "aria-pressed": isSel ? "true" : "false",
        "aria-label": `${i + 1}. ${c.name}, ${c.phone}. Select to add people this contact calls.`,
        onclick: (e) => { if (e.target.closest("button,input")) return; selected = isSel ? null : item.contact; render(); },
        onkeydown: (e) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); selected = isSel ? null : item.contact; render(); } },
        ondragstart: (e) => { if (e.target.closest("input")) { e.preventDefault(); return; } startDrag(e, "node", item.contact); },
        ondragend: endDrag,
        ondragover: (e) => { if (drag && drag.id !== item.contact) { e.preventDefault(); e.currentTarget.classList.add("over"); } },
        ondragleave: (e) => e.currentTarget.classList.remove("over"),
        ondrop: (e) => { e.preventDefault(); e.stopPropagation(); e.currentTarget.classList.remove("over"); if (drag) place(drag.id, item.contact, null); },
      },
        el("span", { class: "order", "aria-hidden": "true" }, String(i + 1)),
        el("div", { class: "who" },
          el("strong", {}, c.name),
          el("span", {}, [c.title || c.category_label, c.agency].filter(Boolean).join(" · ")),
          el("div", { class: "phone", style: "font-size:.92rem" }, c.phone + (c.phone_alt ? `  ·  alt ${c.phone_alt}` : "")),
          note),
        editable ? el("div", { class: "tools" },
          el("button", { type: "button", title: "Call earlier", "aria-label": `Move ${c.name} earlier`, onclick: () => move(item.contact, -1) }, "↑"),
          el("button", { type: "button", title: "Call later", "aria-label": `Move ${c.name} later`, onclick: () => move(item.contact, 1) }, "↓"),
          el("button", { type: "button", title: "Remove", "aria-label": `Remove ${c.name}`, onclick: () => removeNode(item.contact) }, "✕")) : "");
      const li = el("li", {}, editable ? dropzone(parentId, i) : "", box);
      if ((item.children || []).length || (editable && drag)) {
        const sub = renderNodes(item.children || [], item.contact);
        li.append(sub);
      }
      ul.append(li);
    });
    if (editable) ul.append(el("li", {}, dropzone(parentId, null)));
    return ul;
  }

  function render() {
    renderPalette();
    const start = el("div", {
      class: "root-start", tabindex: "0", role: "button", "aria-pressed": selected === null ? "true" : "false",
      style: selected === null ? "outline:3px solid #7cc4ff" : "",
      onclick: () => { selected = null; render(); },
      ondragover: (e) => { if (drag) e.preventDefault(); },
      ondrop: (e) => { e.preventDefault(); if (drag) place(drag.id, null, null); },
    }, "⚠ Event detected by observer", el("span", { style: "font-weight:500;opacity:.9" }, "· " + cfg.levelName));
    canvas.replaceChildren(start, renderNodes(tree, null));
    if (!tree.length) {
      canvas.append(el("p", { class: "muted", style: "margin-top:1rem" },
        editable ? "Drag the first person to call (usually the dam owner or operator) here, or use “Start from template”." : "No contacts in this flowchart yet."));
    }
  }

  /* ---------- drag & drop ---------- */
  function startDrag(e, type, id) {
    if (!editable) return;
    drag = { type, id };
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", String(id));
    requestAnimationFrame(() => { builder.classList.add("dragging"); render(); });
  }
  function endDrag() {
    drag = null;
    builder.classList.remove("dragging");
    render();
  }

  /* ---------- saving ---------- */
  function markDirty() {
    dirty = true;
    if (stateEl) { stateEl.textContent = "Unsaved changes"; stateEl.className = "save-state dirty"; }
  }
  function changed() { markDirty(); render(); }

  async function refreshPreview() {
    const res = await fetch(cfg.svgUrl + "?t=" + Date.now(), { credentials: "same-origin" });
    if (res.ok) document.getElementById("preview").innerHTML = await res.text();
  }

  async function save() {
    const btn = document.getElementById("save-btn");
    btn.disabled = true;
    stateEl.textContent = "Saving…"; stateEl.className = "save-state";
    try {
      const res = await fetch(cfg.apiUrl, {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cfg.csrf },
        body: JSON.stringify({ tree }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not save.");
      tree = data.tree;
      dirty = false;
      stateEl.textContent = `Saved ${data.saved} box${data.saved === 1 ? "" : "es"}`;
      stateEl.className = "save-state saved";
      render();
      refreshPreview();
    } catch (err) {
      stateEl.textContent = err.message; stateEl.className = "save-state dirty";
    } finally {
      btn.disabled = false;
    }
  }

  if (editable) {
    document.getElementById("save-btn").addEventListener("click", save);
    window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save(); }
    });
  }
  filter.addEventListener("input", renderPalette);
  render();
  refreshPreview();
})();
