/**
 * 前端交互：调用后端 /api/chat，展示回复与 Jev 意图分类结果。
 */

const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const resetBtn = document.getElementById("reset-btn");

// 每个浏览器会话一个 ID，后端据此维护多轮上下文。
const sessionId = `web-${Math.random().toString(36).slice(2, 10)}`;

let sending = false;

function appendMessage(role, text, meta = null) {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  wrapper.appendChild(bubble);

  if (role === "bot" && meta) {
    const tag = document.createElement("span");
    if (meta.is_shopping && meta.category_label) {
      tag.className = `tag tag-${meta.category}`;
      tag.textContent = `${meta.category_label} · 购物相关 ${(meta.shopping_probability * 100).toFixed(0)}%`;
    } else {
      tag.className = "tag tag-unknown";
      tag.textContent = `非购物问题 · 购物相关 ${(meta.shopping_probability * 100).toFixed(0)}%`;
    }
    wrapper.appendChild(tag);
  }

  chatWindow.appendChild(wrapper);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return wrapper;
}

function appendTyping() {
  const wrapper = document.createElement("div");
  wrapper.className = "message bot";

  const bubble = document.createElement("div");
  bubble.className = "bubble typing";
  bubble.innerHTML = "<span></span><span></span><span></span>";

  wrapper.appendChild(bubble);
  chatWindow.appendChild(wrapper);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return wrapper;
}

function autoResize() {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 140)}px`;
}

async function sendMessage(message) {
  appendMessage("user", message);
  sending = true;
  sendBtn.disabled = true;
  const typing = appendTyping();

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message }),
    });
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || `请求失败（HTTP ${response.status}）`);
    }

    typing.remove();
    appendMessage("bot", data.answer, data);
  } catch (error) {
    typing.remove();
    appendMessage("bot", `请求出错：${error.message}`);
  } finally {
    sending = false;
    sendBtn.disabled = false;
    messageInput.focus();
  }
}

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = messageInput.value.trim();
  if (!message || sending) {
    return;
  }
  messageInput.value = "";
  autoResize();
  sendMessage(message);
});

// Enter 发送，Shift + Enter 换行。
messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});

messageInput.addEventListener("input", autoResize);

resetBtn.addEventListener("click", async () => {
  if (sending) {
    return;
  }
  try {
    await fetch("/api/chat/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId }),
    });
  } catch (error) {
    console.warn("重置会话失败：", error);
  }

  chatWindow.innerHTML = "";
  appendMessage(
    "bot",
    "对话已清空。请继续提问购物相关问题，非购物问题我会回答“不知道”。"
  );
  messageInput.focus();
});

messageInput.focus();
