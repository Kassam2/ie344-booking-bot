const log = document.getElementById("log");
const traceBox = document.getElementById("trace");
const form = document.getElementById("form");
const input = document.getElementById("text");
let session = localStorage.getItem("agent-session") || newSession();
let turn = 0;

function newSession() {
  const id = "a" + Math.random().toString(36).slice(2, 12);
  localStorage.setItem("agent-session", id);
  return id;
}

function bubble(text, who) {
  const div = document.createElement("div");
  div.className = "msg " + who;
  div.dir = "auto";
  div.textContent = text;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
  return div;
}

function showTrace(steps) {
  if (turn === 0) traceBox.innerHTML = "";
  turn += 1;
  const head = document.createElement("div");
  head.className = "turn";
  head.textContent = "Message " + turn;
  traceBox.appendChild(head);
  steps.forEach((s) => {
    const div = document.createElement("div");
    div.className = "step" + (s.type === "error" || s.type === "stopped" ? " err" : "");
    const title = document.createElement("b");
    const pre = document.createElement("pre");
    if (s.type === "tool") {
      title.textContent = `Step ${s.step}: tool ${s.name}(${JSON.stringify(s.args)})`;
      pre.textContent = "→ " + JSON.stringify(s.result);
    } else if (s.type === "reply") {
      title.textContent = `Step ${s.step}: reply to customer`;
      pre.textContent = `${s.seconds}s`;
    } else {
      title.textContent = `Step ${s.step}: ${s.type}`;
      pre.textContent = s.detail || "";
    }
    div.append(title, pre);
    traceBox.appendChild(div);
  });
  traceBox.scrollTop = traceBox.scrollHeight;
}

async function send(text) {
  bubble(text, "me");
  const wait = bubble("", "bot");
  wait.innerHTML = '<span class="dots"><span></span><span></span><span></span></span>';
  try {
    const res = await fetch("/api/agent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session, text }),
    });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    wait.remove();
    bubble(data.reply, "bot");
    showTrace(data.trace);
  } catch (err) {
    wait.className = "msg note";
    wait.textContent = "Could not reach the agent. Please try again.";
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  send(text);
});
document.querySelectorAll(".sample").forEach((b) => b.addEventListener("click", () => send(b.textContent)));
document.getElementById("reset").addEventListener("click", () => {
  session = newSession();
  log.innerHTML = "";
  traceBox.innerHTML = "";
  turn = 0;
  bubble("New chat. Say hi or ask for a booking.", "note");
});
bubble("Say hi or ask for a booking, in English, Turkish or Arabic.", "note");
