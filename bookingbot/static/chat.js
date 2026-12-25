// Web demo client. Shows the bot's replies as chat bubbles with tappable buttons,
// like WhatsApp reply buttons and lists. Tapping sends the button's id as `payload`.
const log = document.getElementById("log");
const form = document.getElementById("form");
const input = document.getElementById("text");

function newSessionId() {
  return Math.random().toString(36).slice(2, 12);
}
let session = null;
try { session = localStorage.getItem("demo-session"); } catch (_) {}
if (!session) {
  session = newSessionId();
  try { localStorage.setItem("demo-session", session); } catch (_) {}
}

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
  return div;
}

function buttonsFor(reply) {
  if (!reply.buttons.length) return;
  const box = document.createElement("div");
  box.className = "choices";
  // many short options (days, times) fit better in a grid
  if (reply.buttons.length > 4 && reply.buttons.every((b) => !b.description && b.title.length <= 14)) {
    box.classList.add("grid");
  }
  reply.buttons.forEach((b) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dir = "auto";
    btn.textContent = b.title;
    if (b.description) {
      const small = document.createElement("small");
      small.textContent = b.description;
      btn.appendChild(small);
    }
    btn.addEventListener("click", () => {
      // like WhatsApp: older menus stay visible but only the newest one is used
      document.querySelectorAll(".choices").forEach((c) => c.classList.add("used"));
      send({ payload: b.id }, b.title);
    });
    box.appendChild(btn);
  });
  log.appendChild(box);
  log.scrollTop = log.scrollHeight;
}

async function send(message, shownAs) {
  if (shownAs) bubble(shownAs, "me");
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session, ...message }),
    });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    if (data.replies.length === 0) bubble("(The shop has taken over this chat. Type \"menu\" to return to the bot.)", "note");
    data.replies.forEach((r) => { bubble(r.text, "bot"); buttonsFor(r); });
  } catch (err) {
    bubble("Could not reach the server. Please try again.", "note");
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  document.querySelectorAll(".choices").forEach((c) => c.classList.add("used"));
  send({ text }, text);
});

document.querySelectorAll(".sample").forEach((b) =>
  b.addEventListener("click", () => send({ text: b.textContent }, b.textContent)));

document.getElementById("reset").addEventListener("click", () => {
  session = newSessionId();
  try { localStorage.setItem("demo-session", session); } catch (_) {}
  log.innerHTML = "";
  send({ payload: "menu" });
});

fetch("/api/business").then((r) => r.json()).then((biz) => {
  document.getElementById("biz-name").textContent = biz.name;
  document.getElementById("chat-title").textContent = biz.name;
  const list = document.getElementById("services");
  biz.services.forEach((s) => {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = `${s.names.en} · ${s.minutes} min`;
    const price = document.createElement("span");
    price.className = "price";
    price.textContent = `₺${s.price}`;
    li.append(name, price);
    list.appendChild(li);
  });
  const fmt = (h) => (h ? `${h[0]}–${h[1]}` : "closed");
  document.getElementById("hours").textContent =
    `Mon–Fri ${fmt(biz.hours.mon)} · Sat ${fmt(biz.hours.sat)} · Sun ${fmt(biz.hours.sun)}`;
  document.getElementById("shop").hidden = false;
});

send({ payload: "menu" });
