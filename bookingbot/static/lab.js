const $ = (id) => document.getElementById(id);
const pct = (x) => Math.round(x * 100) + "%";

function card(title, sub, body) {
  const div = document.createElement("div");
  div.className = "card";
  const h = document.createElement("h3");
  h.textContent = title;
  const p = document.createElement("div");
  p.className = "hint";
  p.textContent = sub;
  const pre = document.createElement("pre");
  pre.textContent = body;
  div.append(h, p, pre);
  return div;
}

fetch("/api/lab/prompts").then((r) => r.json()).then((data) => {
  $("active").textContent = data.active;
  data.versions.forEach((v) => {
    const d = document.createElement("details");
    const s = document.createElement("summary");
    s.textContent = `${v.version}: ${v.description}`;
    const pre = document.createElement("pre");
    pre.textContent = v.prompt;
    d.append(s, pre);
    $("prompts").appendChild(d);
  });
});

$("run").addEventListener("click", async () => {
  $("one").innerHTML = "<p class='hint'>Asking Gemini three times…</p>";
  const res = await fetch("/api/lab/parse", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: $("msg").value }),
  });
  const data = await res.json();
  $("one").innerHTML = "";
  $("one").appendChild(card("Rules only", "no AI, instant", JSON.stringify(data.rules, null, 1)));
  (data.versions || []).forEach((v) =>
    $("one").appendChild(card(v.version, `${v.seconds}s`, v.result ? JSON.stringify(v.result, null, 1) : "failed: " + v.error)));
});

document.querySelectorAll("button[data-v]").forEach((b) => b.addEventListener("click", async () => {
  const v = b.dataset.v;
  b.disabled = true;
  b.textContent = `Running ${v}…`;
  try {
    const res = await fetch(`/api/lab/evaluate/${v}`, { method: "POST" });
    const r = await res.json();
    const acc = r.field_accuracy;
    const misses = r.rows.filter((x) => !x.all_correct)
      .map((x) => "✗ " + x.text + "\n   got " + JSON.stringify(x.got || x.error)).join("\n");
    $("scores").appendChild(card(
      `${v}: ${r.fully_correct}/${r.answered} fully correct`,
      r.description,
      `intent ${pct(acc.intent)} · service ${pct(acc.service)} · date ${pct(acc.date)} · time ${pct(acc.time)}\n` +
      `avg ${r.avg_seconds}s per message, ${r.failed_calls} calls failed (not counted)\n\n${misses || "No mistakes."}`));
  } finally {
    b.disabled = false;
    b.textContent = `Run ${v}`;
  }
}));
