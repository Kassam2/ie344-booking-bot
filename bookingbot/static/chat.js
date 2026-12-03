// Web demo client: sends messages to /api/chat and draws the replies as chat bubbles.
const log = document.getElementById("log");
const form = document.getElementById("form");
const input = document.getElementById("text");

function sessionId(reset = false) {
  let id = null;
  try { id = reset ? null : localStorage.getItem("demo-session"); } catch (_) {}
  if (!id) {
    id = Math.random().toString(36).slice(2, 12);
    try { localStorage.setItem("demo-session", id); } catch (_) {}
  }
  return id;
}
let session = sessionId();

function bubble(text, who) {
  const div = document.createElement("div");
  div.className = `msg ${who}`;
  div.dir = "auto";
  div.textContent = text;
  const time = document.createElement("span");
  time.className = "time";
  time.textContent = new Date().toTimeString().slice(0, 5);
  div.appendChild(time);
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

async function send(text) {
  bubble(text, "me");
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session, text }),
    });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    if (data.replies.length === 0) bubble("(The owner has taken over this chat. Type \"menu\" to return to the bot.)", "note");
    data.replies.forEach((r) => bubble(r, "bot"));
  } catch (err) {
    bubble("Could not reach the server. Please try again.", "note");
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  send(text);
});

document.querySelectorAll(".sample").forEach((b) =>
  b.addEventListener("click", () => send(b.textContent)));

document.getElementById("reset").addEventListener("click", () => {
  session = sessionId(true);
  log.innerHTML = "";
  send("hello");
});

fetch("/api/business").then((r) => r.json()).then((biz) => {
  document.getElementById("biz-name").textContent = biz.name;
  document.getElementById("chat-title").textContent = biz.name;
  const ul = document.getElementById("services");
  biz.services.forEach((s) => {
    const li = document.createElement("li");
    li.textContent = `${s.names.en} · ${s.minutes} min · ${s.price} TL`;
    ul.appendChild(li);
  });
});

if (!log.children.length) send("hello");
