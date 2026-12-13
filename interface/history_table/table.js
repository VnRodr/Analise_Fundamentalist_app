const make = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};

export default function render({parentElement, data, setStateValue}) {
  const root = parentElement.querySelector(".history-grid");
  const signature = JSON.stringify(data);
  if (root.signature === signature) return;
  const collapsed = root.collapsed ??= new Set();
  const oldScroller = root.querySelector(".scroller");
  const top = oldScroller?.scrollTop ?? 0;
  const left = oldScroller?.scrollLeft ?? 0;
  root.signature = signature;

  const scroller = make("div", undefined, "scroller");
  scroller.setAttribute("role", "region");
  scroller.setAttribute("aria-label", "Histórico de indicadores com rolagem");
  scroller.tabIndex = 0;
  const table = make("table");
  table.setAttribute("aria-label", "Histórico de indicadores");
  const thead = table.createTHead().insertRow();
  const help = make("p", "Atual usa o registro fiscal mais recente de cada indicador. Se a data for diferente da base do ativo, ela aparece junto ao valor. Cada ano usa o último registro fiscal daquele ano.", "help");
  help.hidden = true;
  ["Indicador", ...data.columns].forEach((name, i) => {
    const th = make("th", name);
    th.scope = "col";
    if (data.annual && i === 1) {
      th.className = "current";
      const info = make("button", "ⓘ", "info");
      info.title = help.textContent;
      info.setAttribute("aria-label", "Como ler a coluna Atual");
      info.setAttribute("aria-expanded", "false");
      info.onclick = () => {
        help.hidden = !help.hidden;
        info.setAttribute("aria-expanded", String(!help.hidden));
      };
      th.append(info);
    }
    thead.append(th);
  });

  for (const group of data.groups) {
    const body = table.createTBody();
    const header = make("th");
    header.scope = "rowgroup";
    header.colSpan = 1 + data.columns.length;
    const toggle = make("button", group.name, "group-toggle");
    toggle.setAttribute("aria-label", group.name);
    const expand = (open) => {
      body.classList.toggle("collapsed", !open);
      toggle.setAttribute("aria-expanded", String(open));
      if (open) collapsed.delete(group.name);
      else collapsed.add(group.name);
    };
    expand(!collapsed.has(group.name));
    toggle.onclick = () => expand(collapsed.has(group.name));
    header.append(toggle);
    body.insertRow().append(header);
    for (const item of group.rows) {
      const row = body.insertRow();
      row.className = "metric";
      row.dataset.code = item.code;
      const label = make("th");
      label.scope = "row";
      const select = make("button", item.label, "metric-button");
      select.title = "Ver evolução de " + item.label;
      select.setAttribute("aria-label", select.title);
      if (item.subtitle) select.append(make("small", item.subtitle));
      label.append(select);
      row.append(label);
      item.cells.forEach((cell, i) => {
        const td = row.insertCell();
        if (data.annual && i === 0) td.classList.add("current");
        if (cell.missing) td.classList.add("missing");
        td.append(make("span", cell.text));
        if (cell.tip) {
          td.title = cell.tip;
          td.setAttribute("aria-label", cell.tip);
        }
        if (cell.direction) {
          const signs = {up: "▲", down: "▼", flat: "→"};
          const arrow = make("span", signs[cell.direction], "arrow " + cell.direction);
          arrow.setAttribute("aria-hidden", "true");
          td.append(arrow);
        }
        if (cell.date) td.append(make("small", cell.date));
      });
    }
  }
  function markSelected(code) {
    root.selectedCode = code;
    for (const row of table.querySelectorAll(".metric")) {
      const active = row.dataset.code === code;
      row.classList.toggle("selected", active);
      row.querySelector("button").setAttribute("aria-pressed", String(active));
    }
  }
  table.onclick = (event) => {
    const row = event.target.closest(".metric");
    if (row) {
      markSelected(row.dataset.code);
      setStateValue("indicator", row.dataset.code);
    }
  };
  markSelected(root.selectedCode);
  scroller.append(table);
  root.replaceChildren(help, scroller);
  scroller.scrollTo(left, top);
}
