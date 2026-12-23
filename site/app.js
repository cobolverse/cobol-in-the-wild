import { $, $$, esc, json } from "./kit.js";

const site = await json("data/site.json"), { projects, compilers } = site;
$("[data-commit]").textContent = site.commit.slice(0, 7);
$("[data-commit]").href = `https://github.com/cobolverse/cobol-in-the-wild/commit/${site.commit}`;
$("#projects").innerHTML = projects.map((p) => `<button role="tab" id="p-${p.id}" aria-controls="plates">${esc(p.name)}</button>`).join("");

let project;

/** One compiler's plate: a square per file, then its errors. */
function plate(c) {
  const r = project.plates[c.id];
  if (!r) return "";
  const row = (b) => `<button data-c="${c.id}" data-kind="${esc(b.kind)}" aria-pressed="false"><span>${b.files}</span><span>${esc(b.files > 1 ? b.kind.replaceAll("NAME", "…").replace(/\bN\b/g, "…") : b.example)}</span></button>`;
  const top = r.blockers.slice(0, 3), rest = r.blockers.slice(3);
  return `<article class="plate"><header><h3><a href="${c.url}">${esc(c.name)}</a></h3><b>${r.ok} of ${r.files}</b></header>
    <div class="dots" data-c="${c.id}">${r.rows.map((f, i) => (f ? `<button data-i="${i}" class="${f.ok ? "ok" : ""}" title="${esc(project.files[i].file)}" aria-label="${esc(project.files[i].file)}, ${f.ok ? "compiles" : "doesn't compile"}" tabindex="-1"></button>` : "")).join("")}</div>
    <div class="errs">${top.map(row).join("")}${rest.length ? `<details><summary>${rest.length} more</summary>${rest.map(row).join("")}</details>` : ""}</div></article>`;
}

function show(id) {
  project = projects.find((p) => p.id === id) ?? projects[0];
  for (const b of $$("#projects button")) {
    const on = b.id === `p-${project.id}`;
    b.setAttribute("aria-selected", on);
    b.tabIndex = on ? 0 : -1;
  }
  $("#plates").setAttribute("aria-labelledby", `p-${project.id}`);
  $("#name").textContent = project.name;
  const n = project.files.length;
  $("#facts").innerHTML = `<a href="${project.repo}/tree/${project.commit}">${esc(project.repo.replace("https://github.com/", ""))}</a> at ${project.commit.slice(0, 7)}, ${esc(project.license)}. ${n} file${n > 1 ? "s" : ""}, ${project.format} format.${project.reference ? " Its own build works with GnuCOBOL." : ""}`;
  $("#list").className = n < 40 ? "few" : "";
  $("#list").innerHTML = compilers.map(plate).join("");
  $$(".dots").forEach((d) => { if (d.firstElementChild) d.firstElementChild.tabIndex = 0; });
  // start with a file that not everyone can compile
  look(Math.max(0, project.files.findIndex((_, i) => { const v = Object.values(project.plates).map((p) => p.rows[i]?.ok); return v.includes(true) && v.includes(false); })));
}

function look(i) {
  const f = project.files[i];
  $$(".dots .sel").forEach((b) => b.classList.remove("sel"));
  $$(`.dots [data-i="${i}"]`).forEach((b) => b.classList.add("sel"));
  const name = f.generated ? `${esc(f.file)}` : `<a href="${project.repo}/blob/${project.commit}/${f.file.split("/").map(encodeURIComponent).join("/")}">${esc(f.file)}</a>`;
  $("#specimen").innerHTML = `<h3>${name}</h3>${f.generated ? '<p class="dim">Written by the project\'s own code generator.</p>' : ""}` + compilers.map((c) => {
    const r = project.plates[c.id]?.rows[i];
    if (!r) return "";
    return `<h4>${esc(c.name)} ${r.ok ? '<span class="yes">compiles it</span>' : '<span class="nope">stops</span>'}</h4>${r.ok ? "" : `<pre>${esc(r.log.trim() || r.error)}</pre>`}`;
  }).join("");
}

function light(button) {
  const on = button.getAttribute("aria-pressed") !== "true", { c, kind } = button.dataset;
  $$('.errs [aria-pressed="true"]').forEach((b) => b.setAttribute("aria-pressed", false));
  $$(".dots .lit").forEach((b) => b.classList.remove("lit"));
  if (!on) return;
  button.setAttribute("aria-pressed", true);
  const hits = project.plates[c].rows.flatMap((r, i) => (r?.kind === kind ? [i] : []));
  for (const i of hits) $(`.dots[data-c="${c}"] [data-i="${i}"]`).classList.add("lit");
  look(hits[0]);
}

$("#list").addEventListener("click", (e) => {
  const dot = e.target.closest(".dots button"), err = e.target.closest(".errs button");
  if (dot) look(+dot.dataset.i);
  if (err) light(err);
});
$("#list").addEventListener("keydown", (e) => {
  const dot = e.target.closest(".dots button"), to = { ArrowRight: "nextElementSibling", ArrowLeft: "previousElementSibling" }[e.key];
  if (!dot || !to || !dot[to]) return;
  e.preventDefault();
  dot.tabIndex = -1; dot[to].tabIndex = 0; dot[to].focus();
  look(+dot[to].dataset.i);
});
$("#projects").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (b) { history.replaceState(null, "", `#${b.id.slice(2)}`); show(b.id.slice(2)); }
});
$("#projects").addEventListener("keydown", (e) => {
  const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (!by) return;
  show(projects.at((projects.indexOf(project) + by) % projects.length).id);
  $(`#p-${project.id}`).focus();
});
show(location.hash.slice(1));
