"use strict";

// 从页面地址推导应用挂载前缀，使 /api/* 在带路径前缀的部署环境下也能正常访问。
// 例如页面位于 /voice-interview/ 时，API_BASE 为 /voice-interview。
const API_BASE = location.pathname.replace(/\/[^/]*$/, "");
const TITLE_STORAGE = "mock_interview_title";
const CRITERIA_STORAGE = "mock_interview_criteria";
const DEFAULT_OPENING = "你好，欢迎参加「{title}」模拟面试。我们先从自我介绍开始，请重点谈谈与你应聘岗位相关的经历。接下来会聊聊你做过的项目和岗位相关问题，最后也会留时间给你提问。";
const DEFAULT_CLOSING = "好的，今天的模拟面试就到这里。感谢你参加，祝你求职顺利，再见！";

let sessionId = "";
let evtSource  = null;
let activeUserMessage = null;
let activeAssistantMessage = null;
let assistantAudioStarted = false;
let assistantAudioDone = false;
let assistantResponseDone = false;
let assistantTextRevealTimer = null;
let autoCloseAfterAudio = false;
let interviewPlan = [];
let jobScreenshots = [];
let preparationId = "";
let resumeSourceFile = null;
let resumeImageFiles = [];
let resumeText = "";
let resumeLoading = false;
let resumeLoadSequence = 0;
let jobInfoLoading = false;
let openingPending = false;
let openingPlaybackTimer = null;
let closeRequested = false;
let closingText = "";
let openingText = "";

const $ = id => document.getElementById(id);
const els = {
  title: $("title"), jobDescription: $("jobDescription"),
  jobInfoFiles: $("jobInfoFiles"), jobInfoDropzone: $("jobInfoDropzone"),
  jobScreenshotList: $("jobScreenshotList"), resumeFile: $("resumeFile"),
  resumeDropzone: $("resumeDropzone"), resumeFileSelection: $("resumeFileSelection"),
  resumeFileName: $("resumeFileName"), removeResumeFile: $("removeResumeFile"),
  technicalQuestionCount: $("technicalQuestionCount"), nontechnicalQuestionCount: $("nontechnicalQuestionCount"),
  difficulty: $("difficulty"), prepStatus: $("prepStatus"),
  evaluationCriteria: $("evaluationCriteria"), evaluationStatus: $("evaluationStatus"), evaluationContent: $("evaluationContent"),
  questionsList: $("questionsList"),
  connectBtn: $("connectBtn"), closeBtn: $("closeBtn"),
  meterFill2: $("meterFill2"),
  recordHint: $("recordHint"),
  status: $("status"), heroCallState: $("heroCallState"),
  callHero: $("callHero"), callPage: $("callPage"),
  callStateBubble: $("callStateBubble"), callDuration: $("callDuration"),
  recordBtn: $("recordBtn"), forceCommitBtn: $("forceCommitBtn"), callCloseBtn: $("callCloseBtn"),
  messages: $("messages"), clearMessagesBtn: $("clearMessagesBtn"),
  events: $("events"), clearEventsBtn: $("clearEventsBtn"),
  errorToast: $("errorToast"), errorToastTitle: $("errorToastTitle"),
  errorToastMessage: $("errorToastMessage"), errorToastCloseBtn: $("errorToastCloseBtn"),
  historyBtn: $("historyBtn"), historyModal: $("historyModal"), historyCloseBtn: $("historyCloseBtn"),
  historyRefreshBtn: $("historyRefreshBtn"), historyList: $("historyList"), historyDetail: $("historyDetail"),
};

const makeNode = (...args) => window.InterviewDom.makeNode(...args);
const { bytesToBase64, base64ToBytes } = window.InterviewAudio;
const { setStatus, setHeroState, setCallBubble, setDurationStatus, showCallPage, hideCallPage, stopDuration } = window.InterviewCallState.create(els);
const historyUI = window.InterviewHistory.create({ apiBase: API_BASE, elements: els });
const { loadHistory } = historyUI;
const renderFinalReport = report => window.InterviewReport.render(report, els);
const audio = window.InterviewAudio.create({
  elements: els,
  getSessionId: () => sessionId,
  apiBase: API_BASE,
  onUplinkError: error => {
    if (!sessionId) return;
    showError("音频连接中断", error.message);
    addSystemMsg("音频上行连接中断，正在结束通话…");
    closeUpstream(sessionId, "audio_uplink_disconnect");
  },
  onUserVoice: () => {
    markUserActivity();
    if (sessionId && !activeUserMessage) {
      activeUserMessage = addMessage("user");
      activeUserMessage.content.textContent = "说话中…";
      setCallBubble("用户说话中…");
    }
  },
  setHeroState,
  setCallBubble,
  showCallPage,
});

els.jobDescription.value = "";
els.title.value = localStorage.getItem(TITLE_STORAGE) || "";
els.evaluationCriteria.value = localStorage.getItem(CRITERIA_STORAGE) || els.evaluationCriteria.value;
// ── 开场白与结束语 ────────────────────────────────────────────────────────────
function formatToday() {
  const d = new Date();
  return d.getFullYear() + "年" + (d.getMonth() + 1) + "月" + d.getDate() + "日";
}
function renderOpening(tpl, title) {
  return tpl.replace(/\{now\}/g, formatToday()).replace(/\{title\}/g, title);
}
// 忽略标点和空白，避免面试官只改了结束语的标点就无法识别。
function normText(s) {
  return String(s).replace(/[\s\p{P}\p{S}]/gu, "");
}
function isClosing(text) {
  const t = normText(text);
  if (!t) return false;
  if (/感谢你参加/.test(t) && /模拟面试/.test(t)) return true;
  const c = normText(closingText);
  if (!c) return false;
  // 面试官可能改写开头，因此优先匹配结束语尾部；短语则匹配全文。
  return t.includes(c.length > 8 ? c.slice(-8) : c);
}

// ── 生成题目展示与编辑 ────────────────────────────────────────────────────────
function renderPlan(questions) {
  interviewPlan = Array.isArray(questions) ? questions : [];
  els.questionsList.innerHTML = "";
  interviewPlan.forEach((item, index) => {
    const card = document.createElement("article");
    card.className = "plan-item";
    const title = document.createElement("div");
    title.className = "plan-item-title";
    const category = item.category === "non_technical" ? "非技术" : "技术";
    title.textContent = "Q" + (index + 1) + " · " + category;
    const question = document.createElement("input");
    question.className = "plan-question";
    question.value = item.question || "";
    question.setAttribute("aria-label", "面试问题 " + (index + 1));
    const focus = document.createElement("p");
    focus.className = "plan-focus";
    focus.textContent = item.focus ? "考察：" + item.focus : "岗位相关问题";
    const points = document.createElement("textarea");
    points.className = "plan-points";
    points.rows = Math.min(5, Math.max(2, (item.expected_points || []).length));
    points.value = (item.expected_points || []).join("\n");
    points.setAttribute("aria-label", "回答要点 " + (index + 1));
    const hint = document.createElement("span");
    hint.className = "plan-points-label";
    hint.textContent = "回答可提到的要点（每行一项）";
    card.append(title, question, focus, hint, points);
    els.questionsList.appendChild(card);
  });
}
function getQuestions() {
  // 读取当前页面中的题目编辑值，提交前去掉空题并保留内部评估字段。
  return Array.from(els.questionsList.querySelectorAll(".plan-item")).map((card, index) => ({
    question: card.querySelector(".plan-question").value.trim(),
    category: interviewPlan[index]?.category || "technical",
    focus: interviewPlan[index]?.focus || "",
    expected_points: card.querySelector(".plan-points").value.split(/\r?\n/).map(x => x.trim()).filter(Boolean),
  })).filter(item => item.question);
}

// ── 实时对话与通话事件 ────────────────────────────────────────────────────────
function addMessage(speaker, itemId) {
  const el = document.createElement("div");
  el.className = "msg-turn";
  const meta = document.createElement("span");
  meta.className = "q";
  meta.style.display = "inline";
  const role = speaker === "user" ? "用户" : "面试官";
  const time = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  meta.textContent = role + "（" + time + "）：";
  const content = document.createElement("span");
  content.className = "a pending";
  content.style.display = "inline";
  content.style.marginLeft = "4px";
  content.textContent = speaker === "user" ? "说话中…" : "…";
  el.append(meta, content);
  els.messages.appendChild(el);
  el.scrollIntoView({ block: "end", behavior: "smooth" });
  return { speaker, text: "", visibleChars: 0, revealCredit: 0, lastRevealAt: 0, textDone: false, pacedSpeech: false, el, content, itemId: itemId || null };
}
function scrollMessagesIfPinned() {
  const distanceFromBottom = els.messages.scrollHeight - els.messages.scrollTop - els.messages.clientHeight;
  if (distanceFromBottom < 80) els.messages.scrollTop = els.messages.scrollHeight;
}
function setQuestion(text, itemId) {
  let message = activeUserMessage;
  if (!message || (itemId && message.itemId && itemId !== message.itemId)) {
    message = addMessage("user", itemId);
    activeUserMessage = message;
  }
  if (itemId && !message.itemId) message.itemId = itemId;
  message.text = text;
  message.content.classList.remove("pending");
  message.content.textContent = text || "（未识别到语音）";
  scrollMessagesIfPinned();
  if (activeUserMessage === message) activeUserMessage = null;
}
function assistantCharacterDelay(character) {
  if (/[\u2e80-\u9fff\uf900-\ufaff]/.test(character)) return 185;
  if (/[，。！？、；：,.!?;…]/.test(character)) return 135;
  if (/\s/.test(character)) return 30;
  if (/[A-Za-z0-9]/.test(character)) return 55;
  return 100;
}
function clearAssistantTextReveal() {
  clearTimeout(assistantTextRevealTimer);
  assistantTextRevealTimer = null;
}
function showAssistantPrefix(message, count) {
  const characters = Array.from(message.text);
  const visible = Math.max(message.visibleChars, Math.min(count, characters.length));
  if (visible === message.visibleChars) return;
  message.visibleChars = visible;
  message.content.classList.remove("pending");
  message.content.textContent = characters.slice(0, visible).join("");
  scrollMessagesIfPinned();
}
function finalizeAssistantMessage(message) {
  if (message !== activeAssistantMessage) return;
  clearAssistantTextReveal();
  message.content.classList.remove("pending");
  message.content.textContent = message.text || "（本轮无文本回复）";
  const full = message.text || "";
  activeAssistantMessage = null;
  if (sessionId && isClosing(full)) autoCloseAfterAudio = true;
}
function revealAssistantText() {
  assistantTextRevealTimer = null;
  const message = activeAssistantMessage;
  if (!message) return;

  const now = performance.now();
  if (message.pacedSpeech || audio.isPlayerPlaying()) {
    if (message.lastRevealAt) message.revealCredit += Math.min(100, now - message.lastRevealAt);
    const characters = Array.from(message.text);
    let visible = message.visibleChars;
    while (visible < characters.length) {
      const delay = assistantCharacterDelay(characters[visible]);
      if (message.revealCredit < delay) break;
      message.revealCredit -= delay;
      visible += 1;
    }
    showAssistantPrefix(message, visible);
    message.lastRevealAt = now;
  } else {
    message.lastRevealAt = 0;
  }

  if (!message.pacedSpeech && message.textDone && (assistantResponseDone || assistantAudioDone) && !audio.isPlayerBusy()) {
    finalizeAssistantMessage(message);
    return;
  }
  if (message.pacedSpeech && message.textDone && message.visibleChars >= Array.from(message.text).length) {
    finalizeAssistantMessage(message);
    return;
  }
  if (message.pacedSpeech) {
    assistantTextRevealTimer = setTimeout(revealAssistantText, 40);
    return;
  }
  if (assistantAudioStarted && (assistantSpeaking || audio.isPlayerBusy())) {
    assistantTextRevealTimer = setTimeout(revealAssistantText, 40);
  }
}
function scheduleAssistantTextReveal() {
  if (assistantTextRevealTimer || !activeAssistantMessage) return;
  assistantTextRevealTimer = setTimeout(revealAssistantText, 40);
}
function appendAnswer(text) {
  if (!activeAssistantMessage) activeAssistantMessage = addMessage("assistant");
  activeAssistantMessage.text += text;
  scheduleAssistantTextReveal();
}
function finishAnswer(text) {
  if (text && !activeAssistantMessage) activeAssistantMessage = addMessage("assistant");
  const message = activeAssistantMessage;
  if (!message) return;
  if (text && text.length > message.text.length) message.text = text;
  message.textDone = true;
  const full = message.text || text || "";
  if (sessionId && isClosing(full)) {
    autoCloseAfterAudio = true;
    if (assistantAudioDone && !audio.isPlayerBusy()) {
      autoCloseAfterAudio = false;
      closeAfterPlayback();
    }
  }
  if (!message.pacedSpeech && assistantResponseDone && !audio.isPlayerBusy()) finalizeAssistantMessage(message);
  else scheduleAssistantTextReveal();
}
function addHostLine(text) {
  activeAssistantMessage = addMessage("assistant");
  activeAssistantMessage.text = text || "";
  activeAssistantMessage.textDone = true;
  activeAssistantMessage.pacedSpeech = true;
  activeAssistantMessage.lastRevealAt = performance.now();
  if (sessionId && isClosing(activeAssistantMessage.text)) {
    if (assistantAudioDone && !audio.isPlayerBusy()) closeAfterPlayback();
    else autoCloseAfterAudio = true;
  }
  scheduleAssistantTextReveal();
}
function addSystemMsg(text) {
  const el = document.createElement("div");
  el.className = "msg-system";
  el.textContent = text;
  els.messages.appendChild(el);
  el.scrollIntoView({ block: "end", behavior: "smooth" });
}
const MAX_EVENT_LOG_LINES = 300;
const eventLogNodes = [];
let eventLogScrollQueued = false;
function logEvent(text) {
  if (!els.events) return;
  const ts = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  const line = document.createTextNode("[" + ts + "] " + text + "\n");
  els.events.appendChild(line);
  eventLogNodes.push(line);
  while (eventLogNodes.length > MAX_EVENT_LOG_LINES) {
    const oldest = eventLogNodes.shift();
    if (oldest.parentNode === els.events) els.events.removeChild(oldest);
  }

  const logDetails = els.events.closest("details");
  if (!logDetails?.open || eventLogScrollQueued) return;
  eventLogScrollQueued = true;
  requestAnimationFrame(() => {
    eventLogScrollQueued = false;
    if (logDetails.open) els.events.scrollTop = els.events.scrollHeight;
  });
}
function clearEventLog() {
  els.events.replaceChildren();
  eventLogNodes.length = 0;
}
function showError(title, msg) {
  els.errorToastTitle.textContent = title;
  els.errorToastMessage.textContent = typeof msg === "object"
    ? (msg.message || JSON.stringify(msg)) : msg;
  els.errorToast.hidden = false;
}

// ── 静音监测与自动结束 ────────────────────────────────────────────────────────
// 用户持续 SILENCE_TIMEOUT_MS 无语音：第一次 TTS 提醒，再次超时则播结束语并挂断。
// 计时从主持人播放完毕后开始；用户开口清零提醒次数，模型主动说话只重置计时。
const SILENCE_TIMEOUT_MS = 10000;
const MAX_CALL_MS = 20 * 60 * 1000;  // 服务端 MAX_CALL_SECONDS 另留 30s 宽限兜底
let callStartedAt = 0;
let silenceTimer = null;
let silenceStrikes = 0;
let lastActivityAt = 0;
let assistantSpeaking = false;

function markActivity() { lastActivityAt = Date.now(); }
function markUserActivity() { silenceStrikes = 0; markActivity(); }
function assistantBusy() { return assistantSpeaking || audio.isPlayerBusy(); }
function clearOpeningPlaybackWatch() {
  clearTimeout(openingPlaybackTimer);
  openingPlaybackTimer = null;
}
function showOpeningStatus() {
  setCallBubble("正在播报开场白…");
}
function waitForOpeningPlayback() {
  clearOpeningPlaybackWatch();
  const earliestFinishAt = Date.now() + 500;
  const check = () => {
    if (!sessionId || !openingPending) return;
    if (Date.now() < earliestFinishAt || assistantBusy()) {
      openingPlaybackTimer = setTimeout(check, 120);
      return;
    }
    openingPending = false;
    openingPlaybackTimer = null;
    setCallBubble(audio.isMuted() ? "麦克风已关" : "正在听…");
  };
  check();
}

function startSilenceWatch() {
  stopSilenceWatch();
  silenceStrikes = 0;
  assistantSpeaking = false;
  callStartedAt = Date.now();
  markActivity();
  silenceTimer = setInterval(checkSilence, 500);
}
function stopSilenceWatch() { clearInterval(silenceTimer); silenceTimer = null; }

function checkSilence() {
  if (!sessionId || autoCloseAfterAudio) return;
  if (assistantBusy()) { markActivity(); return; }
  if (Date.now() - callStartedAt >= MAX_CALL_MS) {
    endWithPrompt("timeout", "已达到最长通话时长 20 分钟，结束访谈");
    return;
  }
  if (Date.now() - lastActivityAt < SILENCE_TIMEOUT_MS) return;
  markActivity();
  silenceStrikes++;
  if (silenceStrikes > 1) {
    endWithPrompt("goodbye", "用户再次 10 秒无输入，结束访谈");
    return;
  }
  addSystemMsg("用户 10 秒无输入，语音提醒一次");
  postJSON("/api/prompt", { session_id: sessionId, kind: "nudge" })
    .then(data => addHostLine(data.text))
    .catch(err => addSystemMsg("提醒播报失败：" + err.message));
}
// 提醒或超时结束语播报完毕后，等待本地音频播放结束再挂断。
function endWithPrompt(kind, note) {
  stopSilenceWatch();
  addSystemMsg(note);
  postJSON("/api/prompt", { session_id: sessionId, kind })
    .then(data => {
      addHostLine(data.text);
      // 若 TTS 音频迟迟未到，使用定时兜底关闭通话。
      setTimeout(() => { if (sessionId) doClose(); }, 20000);
    })
    .catch(err => {
      addSystemMsg("结束语播报失败：" + err.message);
      doClose();
    });
}

// 等当前回复在浏览器播放完成后再关闭通话，避免截断尾音。
function closeAfterPlayback() {
  const deadline = Date.now() + 20000;
  const tick = () => {
    if (!sessionId) return;
    if (assistantBusy() && Date.now() < deadline) { setTimeout(tick, 300); return; }
    setTimeout(() => { if (sessionId) doClose(); }, 500);
  };
  tick();
}

// ── 上游事件分发：更新转写、播放语音并同步通话状态 ─────────────────────────────
function summarizeEvent(event) {
  const type = event.type || "";
  const parts = [type];
  if (event.item_id) parts.push("item=" + event.item_id);
  if (event.event_id) parts.push("event_id=" + event.event_id);
  if (event.text) parts.push("text=" + JSON.stringify(event.text).slice(0, 300));
  if (event.transcript) parts.push("transcript=" + JSON.stringify(event.transcript).slice(0, 300));
  if (event.delta && typeof event.delta === "object" && event.delta.text) {
    parts.push("delta.text=" + JSON.stringify(event.delta.text).slice(0, 300));
  }
  if (event.delta && typeof event.delta === "string") {
    parts.push("delta=" + JSON.stringify(event.delta).slice(0, 200));
  }
  if (event.audio) parts.push("audio=" + String(event.audio).length + "b");
  if (event.message) parts.push("message=" + JSON.stringify(event.message).slice(0, 300));
  if (event.status) parts.push("status=" + event.status);
  if (event.response) parts.push("response=" + JSON.stringify(event.response).slice(0, 500));
  if (event.session) parts.push("session=" + JSON.stringify(event.session).slice(0, 500));
  if (event.error) parts.push("error=" + JSON.stringify(event.error).slice(0, 500));
  return parts.join(" ");
}
// 高频增量事件（尤其是音频帧）不写入调试面板，避免长通话持续堆积 DOM。
const NOISY_UPSTREAM_EVENT_TYPES = new Set([
  "response.output_audio.delta",
  "response.output_text.delta",
  "conversation.item.input_audio_transcription.delta",
]);
function handleUpstream(event) {
  if (!NOISY_UPSTREAM_EVENT_TYPES.has(event.type)) logEvent("↓ " + summarizeEvent(event));
  switch (event.type) {
    case "response.created":
      assistantAudioStarted = false;
      assistantAudioDone = false;
      assistantResponseDone = false;
      break;
    case "session.created":
      if (openingText) {
        addHostLine(openingText);
        openingPending = true;
        showOpeningStatus();
      }
      break;
    case "conversation.item.input_audio_transcription.started":
      markUserActivity();
      openingPending = false;
      clearOpeningPlaybackWatch();
      assistantSpeaking = false;
      audio.stopPlayback().catch(() => {});
      // 本地检测到用户说话时可能已先创建记录行，此处复用并补上上游 item_id。
      if (!activeUserMessage || (event.item_id && activeUserMessage.itemId && activeUserMessage.itemId !== event.item_id)) {
        activeUserMessage = addMessage("user", event.item_id);
      }
      if (!activeUserMessage.itemId) activeUserMessage.itemId = event.item_id || null;
      activeUserMessage.content.textContent = "说话中…";
      setCallBubble("用户说话中…");
      break;
    case "conversation.item.input_audio_transcription.delta":
      markUserActivity();
      break;
    case "conversation.item.input_audio_transcription.completed":
      markUserActivity();
      {
        const answer = event.text || event.transcript || "";
        setQuestion(answer, event.item_id);
      }
      break;
    case "response.output_audio.started":
      assistantSpeaking = true;
      assistantAudioStarted = true;
      assistantAudioDone = false;
      assistantResponseDone = false;
      audio.startPlayback().catch(() => {});
      scheduleAssistantTextReveal();
      setCallBubble(openingPending ? "正在播报开场白…" : "回复中…");
      break;
    case "response.output_audio.delta": {
      const audioDelta = event.audio || event.delta || "";
      if (audioDelta) {
        audio.enqueuePlayback(base64ToBytes(audioDelta)).catch(() => {});
        scheduleAssistantTextReveal();
      }
      break;
    }
    case "response.output_audio.done":
      assistantSpeaking = false;
      assistantAudioDone = true;
      markActivity();
      audio.finishPlayback().then(scheduleAssistantTextReveal).catch(() => {});
      if (autoCloseAfterAudio && sessionId) {
        autoCloseAfterAudio = false;
        addSystemMsg("检测到结束语，播放完毕后自动挂断…");
        closeAfterPlayback();
      }
      break;
    case "response.output_text.delta":
      appendAnswer(event.text || (event.delta && event.delta.text) || "");
      break;
    case "response.output_text.done":
      finishAnswer(event.text || (event.delta && event.delta.text) || "");
      break;
    case "response.done":
      assistantResponseDone = true;
      if (activeAssistantMessage) finishAnswer("");
      else clearAssistantTextReveal();
      if (openingPending) {
        showOpeningStatus();
        waitForOpeningPlayback();
      } else {
        setCallBubble("正在听…");
      }
      break;
    case "conversation.item.input_audio_transcription.failed":
      setQuestion("（识别失败）");
      break;
    case "error":
      showError("上游错误", event.message || JSON.stringify(event));
      break;
  }
}

// ── HTTP 请求、文件读取与面试准备 ─────────────────────────────────────────────
async function postJSON(url, payload) {
  const resp = await fetch(API_BASE + url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.error || "HTTP " + resp.status);
  return data;
}

const RESUME_EXTENSIONS = new Set(["txt", "md", "text", "docx", "pdf"]);
const JOB_DESCRIPTION_EXTENSIONS = new Set(["txt", "md", "text"]);
const IMAGE_MIME_BY_EXTENSION = { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp" };
function fileExtension(filename) {
  const name = String(filename || "");
  const dot = name.lastIndexOf(".");
  return dot < 0 ? "" : name.slice(dot + 1).toLowerCase();
}
function screenshotMimeType(file) {
  if (["image/png", "image/jpeg", "image/webp"].includes(file.type)) return file.type;
  if (file.type && file.type !== "application/octet-stream") return "";
  return IMAGE_MIME_BY_EXTENSION[fileExtension(file.name)] || "";
}

async function parseInterviewFile(file, label, allowedExtensions, supportedFormats) {
  if (!allowedExtensions.has(fileExtension(file.name))) {
    throw new Error(label + "文件仅支持 " + supportedFormats + " 格式。");
  }
  if (file.size > 8 * 1024 * 1024) {
    throw new Error(label + "不能超过 8 MB。");
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  const result = await postJSON("/api/document", { filename: file.name, content_base64: bytesToBase64(bytes) });
  return result.text || "";
}

function renderJobScreenshotList() {
  els.jobScreenshotList.replaceChildren();
  jobScreenshots.forEach((file, index) => {
    const item = document.createElement("div");
    item.className = "upload-preview";
    const image = document.createElement("img");
    image.src = URL.createObjectURL(file);
    image.alt = "岗位截图 " + (index + 1);
    image.onload = () => URL.revokeObjectURL(image.src);
    image.onerror = () => URL.revokeObjectURL(image.src);
    const name = document.createElement("span");
    name.textContent = file.name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "remove-upload-btn";
    remove.setAttribute("aria-label", "移除 " + file.name);
    remove.textContent = "×";
    remove.addEventListener("click", () => {
      jobScreenshots.splice(index, 1);
      renderJobScreenshotList();
    });
    item.append(image, name, remove);
    els.jobScreenshotList.appendChild(item);
  });
}

async function addJobInfoFiles(files) {
  const selected = Array.from(files || []);
  if (!selected.length) return;
  if (jobInfoLoading) {
    els.prepStatus.textContent = "岗位文件正在读取，请稍后再添加。";
    return;
  }

  const textFiles = [];
  const imageFiles = [];
  for (const file of selected) {
    if (screenshotMimeType(file)) imageFiles.push(file);
    else if (JOB_DESCRIPTION_EXTENSIONS.has(fileExtension(file.name))) textFiles.push(file);
    else {
      els.prepStatus.textContent = "岗位资料仅支持 TXT、MD、TEXT、PNG、JPG 或 WebP 文件。";
      return;
    }
  }
  const combinedScreenshots = [...jobScreenshots, ...imageFiles];
  if (combinedScreenshots.length > 4) {
    els.prepStatus.textContent = "岗位截图最多上传 4 张。";
    return;
  }
  if (combinedScreenshots.some(file => file.size > 8 * 1024 * 1024) ||
      combinedScreenshots.reduce((sum, file) => sum + file.size, 0) > 10 * 1024 * 1024) {
    els.prepStatus.textContent = "每张截图不超过 8 MB，全部截图合计不超过 10 MB。";
    return;
  }

  jobInfoLoading = true;
  els.jobInfoDropzone.classList.add("is-loading");
  try {
    const importedText = [];
    for (const file of textFiles) {
      const text = await parseInterviewFile(file, "岗位信息", JOB_DESCRIPTION_EXTENSIONS, "TXT、MD 或 TEXT");
      if (text.trim()) importedText.push("【" + file.name + "】\n" + text.trim());
    }
    if (importedText.length) {
      const currentText = els.jobDescription.value.trim();
      els.jobDescription.value = [currentText, ...importedText].filter(Boolean).join("\n\n");
    }
    jobScreenshots = combinedScreenshots;
    renderJobScreenshotList();
    const summary = [];
    if (textFiles.length) summary.push("已导入 " + textFiles.length + " 个岗位文本文件");
    if (imageFiles.length) summary.push("已添加 " + imageFiles.length + " 张岗位截图");
    els.prepStatus.textContent = summary.join("，") || "岗位资料已更新。";
  } catch (err) {
    els.prepStatus.textContent = "岗位文件读取失败：" + err.message;
  } finally {
    jobInfoLoading = false;
    els.jobInfoDropzone.classList.remove("is-loading");
  }
}

async function loadResumeFile(files) {
  const selected = Array.from(files || []);
  const sequence = ++resumeLoadSequence;
  resumeLoading = false;
  els.resumeDropzone.classList.remove("is-loading");
  if (!selected.length) return;

  const imageFiles = selected.filter(file => screenshotMimeType(file));
  const documentFiles = selected.filter(file => !screenshotMimeType(file));
  if (imageFiles.length && documentFiles.length) {
    els.prepStatus.textContent = "简历文件和简历图片请分开选择，一次上传一种类型。";
    return;
  }
  if (imageFiles.length) {
    const combinedImages = resumeSourceFile ? imageFiles : [...resumeImageFiles, ...imageFiles];
    if (combinedImages.length > 4) {
      els.prepStatus.textContent = "简历图片最多上传 4 张。";
      return;
    }
    if (combinedImages.some(file => file.size > 8 * 1024 * 1024) ||
        combinedImages.reduce((sum, file) => sum + file.size, 0) > 10 * 1024 * 1024) {
      els.prepStatus.textContent = "每张简历图片不超过 8 MB，全部简历图片合计不超过 10 MB。";
      return;
    }
    resumeSourceFile = null;
    resumeText = "";
    resumeImageFiles = combinedImages;
    els.resumeFileName.textContent = "简历图片（" + combinedImages.length + " 张）：" + combinedImages.map(file => file.name).join("、");
    els.resumeFileSelection.hidden = false;
    els.prepStatus.textContent = "简历图片已添加。";
    return;
  }

  if (documentFiles.length !== 1) {
    els.prepStatus.textContent = "简历文档一次只能上传一个；图片简历可上传最多 4 张。";
    return;
  }
  const file = documentFiles[0];
  if (!RESUME_EXTENSIONS.has(fileExtension(file.name))) {
    els.prepStatus.textContent = "简历仅支持 TXT、MD、TEXT、DOCX、PDF，或 PNG、JPG、WebP 图片。";
    return;
  }
  if (file.size > 8 * 1024 * 1024) {
    els.prepStatus.textContent = "简历文件不能超过 8 MB。";
    return;
  }

  resumeLoading = true;
  els.resumeDropzone.classList.add("is-loading");
  els.prepStatus.textContent = "正在读取简历文件…";
  try {
    const text = await parseInterviewFile(file, "简历", RESUME_EXTENSIONS, "TXT、MD、TEXT、DOCX 或 PDF");
    if (sequence !== resumeLoadSequence) return;
    if (!text.trim()) throw new Error("未能从文件中提取到简历文本");
    resumeText = text;
    resumeSourceFile = file;
    resumeImageFiles = [];
    els.resumeFileName.textContent = file.name;
    els.resumeFileSelection.hidden = false;
    els.prepStatus.textContent = "简历已读取。";
  } catch (err) {
    if (sequence === resumeLoadSequence) els.prepStatus.textContent = "简历读取失败：" + err.message;
  } finally {
    if (sequence === resumeLoadSequence) {
      resumeLoading = false;
      els.resumeDropzone.classList.remove("is-loading");
    }
  }
}

function bindFileDropzone(dropzone, input, onFiles) {
  input.addEventListener("change", () => {
    const files = Array.from(input.files || []);
    input.value = "";
    onFiles(files);
  });
  dropzone.addEventListener("keydown", event => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    input.click();
  });
  dropzone.addEventListener("dragover", event => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    dropzone.classList.add("is-dragging");
  });
  dropzone.addEventListener("dragleave", event => {
    if (!dropzone.contains(event.relatedTarget)) dropzone.classList.remove("is-dragging");
  });
  dropzone.addEventListener("drop", event => {
    event.preventDefault();
    dropzone.classList.remove("is-dragging");
    onFiles(Array.from(event.dataTransfer.files || []));
  });
}

bindFileDropzone(els.jobInfoDropzone, els.jobInfoFiles, addJobInfoFiles);
bindFileDropzone(els.resumeDropzone, els.resumeFile, loadResumeFile);
els.removeResumeFile.addEventListener("click", () => {
  resumeLoadSequence++;
  resumeLoading = false;
  resumeSourceFile = null;
  resumeImageFiles = [];
  resumeText = "";
  els.resumeFileSelection.hidden = true;
  els.resumeFileName.textContent = "";
  els.resumeDropzone.classList.remove("is-loading");
  els.prepStatus.textContent = "简历文件已移除。";
});

async function prepareInterviewPlan() {
  const jobDescription = els.jobDescription.value.trim();
  const resume = resumeText.trim();
  const technicalQuestionCount = Number(els.technicalQuestionCount.value);
  const nontechnicalQuestionCount = Number(els.nontechnicalQuestionCount.value);
  if (jobInfoLoading || resumeLoading) {
    els.prepStatus.textContent = "文件仍在读取，请完成后再开始面试。";
    return false;
  }
  const hasResume = Boolean((resumeSourceFile && resume) || resumeImageFiles.length);
  if ((!jobDescription && !jobScreenshots.length) || !hasResume) {
    els.prepStatus.textContent = "请提供岗位文字或截图，并上传简历文件或图片。";
    return false;
  }
  if (jobDescription.length > 60000 || resume.length > 60000) {
    els.prepStatus.textContent = "岗位介绍或简历内容过长，请控制在 6 万字以内。";
    return false;
  }
  if (resumeSourceFile && (!RESUME_EXTENSIONS.has(fileExtension(resumeSourceFile.name)) || resumeSourceFile.size > 8 * 1024 * 1024)) {
    els.prepStatus.textContent = "简历文件仅支持 TXT、MD、TEXT、DOCX、PDF，且不能超过 8 MB。";
    return false;
  }
  if (resumeImageFiles.length > 4 || resumeImageFiles.some(file => !screenshotMimeType(file) || file.size > 8 * 1024 * 1024) ||
      resumeImageFiles.reduce((sum, file) => sum + file.size, 0) > 10 * 1024 * 1024) {
    els.prepStatus.textContent = "简历图片需为 PNG、JPG 或 WebP；最多 4 张、单张不超过 8 MB、合计不超过 10 MB。";
    return false;
  }
  if (jobScreenshots.length > 4 || jobScreenshots.some(file => !screenshotMimeType(file) || file.size > 8 * 1024 * 1024) ||
      jobScreenshots.reduce((sum, file) => sum + file.size, 0) > 10 * 1024 * 1024) {
    els.prepStatus.textContent = "岗位截图需为 PNG、JPG 或 WebP；最多 4 张、单张不超过 8 MB、合计不超过 10 MB。";
    return false;
  }
  if (!Number.isInteger(technicalQuestionCount) || !Number.isInteger(nontechnicalQuestionCount) ||
      technicalQuestionCount < 0 || nontechnicalQuestionCount < 0 ||
      technicalQuestionCount > 10 || nontechnicalQuestionCount > 10 ||
      technicalQuestionCount + nontechnicalQuestionCount < 1 ||
      technicalQuestionCount + nontechnicalQuestionCount > 20) {
    els.prepStatus.textContent = "题量请设置为 0–10 道，技术与非技术题合计至少 1 道、最多 20 道。";
    return false;
  }
  if (!["easy", "medium", "hard"].includes(els.difficulty.value)) {
    els.prepStatus.textContent = "请选择有效的面试难度。";
    return false;
  }
  preparationId = "";
  els.prepStatus.textContent = "正在分析岗位资料与简历，准备面试…";
  try {
    const screenshots = await Promise.all(jobScreenshots.map(async file => ({
      filename: file.name,
      mime_type: screenshotMimeType(file),
      content_base64: bytesToBase64(new Uint8Array(await file.arrayBuffer())),
    })));
    const resumeDocument = resumeSourceFile ? {
      filename: resumeSourceFile.name,
      content_base64: bytesToBase64(new Uint8Array(await resumeSourceFile.arrayBuffer())),
    } : null;
    const resumeImages = await Promise.all(resumeImageFiles.map(async file => ({
      filename: file.name,
      mime_type: screenshotMimeType(file),
      content_base64: bytesToBase64(new Uint8Array(await file.arrayBuffer())),
    })));
    // 准备阶段把岗位、简历、截图、题量和难度交给服务端生成面试方案。
    const data = await postJSON("/api/prepare", {
      job_description: jobDescription,
      resume,
      title: els.title.value.trim(),
      resume_document: resumeDocument,
      resume_images: resumeImages,
      job_screenshots: screenshots,
      technical_question_count: technicalQuestionCount,
      nontechnical_question_count: nontechnicalQuestionCount,
      difficulty: els.difficulty.value,
    });
    preparationId = data.preparation_id || "";
    const plan = data.plan || {};
    if (!els.title.value.trim()) els.title.value = plan.role_title || "模拟面试";
    if (!els.jobDescription.value.trim() && plan.role_summary) els.jobDescription.value = plan.role_summary;
    renderPlan(plan.questions || []);
    if (Array.isArray(plan.evaluation_criteria) && plan.evaluation_criteria.length) {
      els.evaluationCriteria.value = plan.evaluation_criteria.join("、");
    }
    if (!preparationId || !getQuestions().length) {
      els.prepStatus.textContent = "面试方案未生成有效题目，请检查资料后重试。";
      return false;
    }
    els.prepStatus.textContent = "面试方案已准备好，正在连接语音面试…";
    setStatus("准备完成", "ok");
    if (!els.historyModal.hidden) loadHistory();
    return true;
  } catch (err) {
    els.prepStatus.textContent = "准备失败：" + err.message;
    showError("面试准备失败", err.message);
    return false;
  }
}

// ── JEV 报告渲染由 report.js 负责 ───────────────────────────────────────────
async function runExtraction(sid) {
  // 保留历史 API 名称；此请求只读取完整转写并由 JEV 分两阶段判断、评分。
  try {
    const data = await postJSON("/api/extract", { session_id: sid });
    const report = data.answers || {};
    renderFinalReport(report);
    addSystemMsg("模拟面试结束，完整评价报告已生成。");
    setStatus("已完成", "ok");
    setDurationStatus("已完成");
    setCallBubble("面试已结束");
    if (!els.historyModal.hidden) loadHistory();
  } catch (err) {
    addSystemMsg("面试评价生成失败：" + err.message);
    els.evaluationStatus.textContent = "完整评价生成失败";
    setStatus("评价失败", "error");
    setDurationStatus("评价失败");
    setCallBubble("评价失败");
  }
}

// ── 历史记录列表与详情由 history.js 负责 ────────────────────────────────────
// ── 通话结束与最终评价触发 ────────────────────────────────────────────────────
let finishedSid = "";
const CLOSE_REASONS = {
  audio_idle: "服务端长时间未收到音频，已自动挂断",
  max_duration: "超过最长通话时长，服务端已自动挂断",
  sse_disconnect: "事件流断开，服务端已自动挂断",
  upstream: "上游已结束会话",
};
async function finishCall(sid, reason) {
  if (!sid || finishedSid === sid) return;
  finishedSid = sid;
  const qs = getQuestions();
  // 若有题目待评估，保留通话页以便显示最终报告。
  await teardown(qs.length > 0);
  if (CLOSE_REASONS[reason]) addSystemMsg(CLOSE_REASONS[reason]);
  if (qs.length) {
    setDurationStatus("评价中");
    setCallBubble("正在评分并生成建议…");
    addSystemMsg("通话已结束，正在由 JEV 统一评分并生成复盘建议…");
    els.evaluationStatus.textContent = "正在生成终评与复盘建议…";
    setStatus("评价中…");
    runExtraction(sid);
  } else {
    setDurationStatus("已结束");
    setCallBubble("面试已结束");
    addSystemMsg("通话已结束");
    setStatus("已结束");
  }
}
// 通知服务端释放上游会话；若会话已经结束，此操作不会产生影响。
function closeUpstream(sid, reason) {
  if (sid) postJSON("/api/close", { session_id: sid, reason }).catch(() => {});
}

// ── 释放浏览器侧音频、播放器和事件流资源 ──────────────────────────────────────
async function teardown(keepPage) {
  openingPending = false;
  clearOpeningPlaybackWatch();
  clearAssistantTextReveal();
  assistantAudioStarted = assistantAudioDone = assistantResponseDone = false;
  stopDuration();
  stopSilenceWatch();
  await audio.stopRecording(false);
  audio.closeUplink();
  audio.stopPlayback().catch(() => {});
  if (evtSource) { evtSource.close(); evtSource = null; }
  activeUserMessage = null;
  activeAssistantMessage = null;
  sessionId = "";
  if (!keepPage) hideCallPage();
  els.connectBtn.disabled     = false;
  els.closeBtn.disabled       = true;
  els.recordBtn.disabled      = true;
  els.forceCommitBtn.disabled = true;
  setStatus("未连接");
  setHeroState("未连接");
}

// ── 创建面试会话并订阅服务端 SSE 事件 ─────────────────────────────────────────
els.connectBtn.addEventListener("click", async () => {
  els.connectBtn.disabled = true;
  if (!(await prepareInterviewPlan())) {
    els.connectBtn.disabled = false;
    return;
  }
  const topic     = els.jobDescription.value.trim();
  const resume    = resumeText.trim();
  const questions = getQuestions();
  const title     = els.title.value.trim() || "模拟面试";
  const hasResume = Boolean((resumeSourceFile && resume) || resumeImageFiles.length);
  if ((!topic && !jobScreenshots.length) || !hasResume || !questions.length || !preparationId) {
    els.prepStatus.textContent = "面试准备信息不完整，请检查岗位资料和简历后重试。";
    els.connectBtn.disabled = false;
    return;
  }
  const opening   = openingText = renderOpening(DEFAULT_OPENING, title);
  openingPending = Boolean(opening);
  clearOpeningPlaybackWatch();
  closingText     = DEFAULT_CLOSING;
  localStorage.setItem(TITLE_STORAGE, els.title.value.trim());
  localStorage.setItem(CRITERIA_STORAGE, els.evaluationCriteria.value.trim());

  setStatus("连接中…");
  setHeroState("连接中…", "ok");
  els.evaluationStatus.textContent = "等待面试结束后统一评估";

  try {
    const data = await postJSON("/api/session", {
      api_key:    "",
      archive_id: preparationId,
      topic,
      title,
      resume,
      evaluation_criteria: els.evaluationCriteria.value.trim(),
      opening,
      closing:  closingText,
      agent_role: "你是一名专业、友善的模拟面试官。",
      questions,
      speed:    0,
      loudness: 0,
    });
    sessionId = data.session_id;
    closeRequested = false;
    els.callCloseBtn.disabled = false;

    evtSource = new EventSource(API_BASE + "/api/events?session_id=" + encodeURIComponent(sessionId));

    evtSource.onmessage = async evt => {
      const msg = JSON.parse(evt.data);

      if (msg.type === "local.connected") {
        setStatus("通话中", "ok");
        setHeroState("已连接", "ok");
        logEvent("• connected session=" + sessionId);
        addSystemMsg("已连接 · session=" + sessionId);
        if (window.InterviewLiveScore) {
          window.InterviewLiveScore.reset(els);
        } else {
          els.evaluationStatus.textContent = "实时打分已开启 · 每 1 分钟更新";
          els.evaluationContent.replaceChildren(makeNode("div", "evaluation-empty", "面试期间每分钟自动打分，结束后生成完整报告与提升建议。"));
        }
        try {
          await audio.connectUplink(sessionId);
          startSilenceWatch();
          try {
            await audio.startRecording();
            if (openingPending) showOpeningStatus();
          } catch (err) {
            if (!sessionId) return;
            audio.setMutedState(true);
            audio.setUplinkMuted(true).catch(e => addSystemMsg("静音通知失败：" + e.message));
            audio.updateMicUi();
            els.recordBtn.disabled      = false;
            els.forceCommitBtn.disabled = false;
            setHeroState("麦克风已关", "ok");
            setCallBubble("麦克风已关");
            els.recordHint.textContent = micError(err);
            addSystemMsg(micError(err));
            showCallPage();
          }
          if (sessionId) els.closeBtn.disabled = false;
        } catch (err) {
          showError("音频连接失败", err.message);
          closeUpstream(sessionId, "audio_uplink_error");
        }
      }

      if (msg.type === "upstream.event") handleUpstream(msg.event || {});

      if (msg.type === "local.live_score_started") {
        logEvent(`• live_score_started round=${msg.round_index}`);
        if (window.InterviewLiveScore) window.InterviewLiveScore.setScoring(msg, els);
      }

      if (msg.type === "local.live_score") {
        const snap = msg.snapshot || {};
        logEvent(`• live_score round=${snap.round_index} score=${snap.overall_score ?? "n/a"} skipped=${Boolean(snap.skipped)}`);
        if (window.InterviewLiveScore) window.InterviewLiveScore.pushSnapshot(snap, els);
      }

      if (msg.type === "local.error") {
        showError("连接错误", msg.message || "未知错误");
        logEvent("• error: " + msg.message);
        closeUpstream(sessionId, "local_error");
        teardown();
      }

      if (msg.type === "local.closed") {
        logEvent("• session closed");
        await finishCall(sessionId, msg.reason);
      }

      if (msg.type === "local.warning") {
        logEvent("• warning: " + msg.message);
        addSystemMsg("warning: " + msg.message);
      }
    };

    evtSource.onerror = () => {
      if (!sessionId) return;
      showError("事件流断开", "SSE connection lost");
      closeUpstream(sessionId, "sse_error");
      teardown();
    };
  } catch (err) {
    showError("通话创建失败", err.message);
    setStatus("错误", "error");
    setHeroState("连接失败");
    els.connectBtn.disabled = false;
  }
});

// ── 麦克风开关 ────────────────────────────────────────────────────────────────
els.recordBtn.addEventListener("click", () => {
  if (!audio.isRecording()) return;
  const muted = audio.toggleMuted();
  audio.setUplinkMuted(muted).catch(err => addSystemMsg("静音切换失败：" + err.message));
  if (muted) {
    setHeroState("麦克风已关", "ok");
    setCallBubble("麦克风已关");
    addSystemMsg("麦克风已关闭，已停止上行音频（input_audio_mute.commit）。");
  } else {
    setHeroState("正在听…", "listening");
    setCallBubble("正在听…");
  }
});

// ── 手动提交当前音频缓冲 ──────────────────────────────────────────────────────
els.forceCommitBtn.addEventListener("click", () => {
  if (!sessionId) return;
  logEvent("↑ input_audio_buffer.commit (force)");
  audio.drainAndCommit().then(() => { if (sessionId && !audio.isMuted()) audio.startPump(); }).catch(err => {
    addSystemMsg("提交当前语音失败：" + err.message);
  });
});

// ── 手动结束通话 ──────────────────────────────────────────────────────────────
async function doClose() {
  if (!sessionId || closeRequested) return;
  closeRequested = true;
  els.closeBtn.disabled       = true;
  els.callCloseBtn.disabled   = true;
  els.recordBtn.disabled      = true;
  els.forceCommitBtn.disabled = true;
  setCallBubble("正在关闭…");
  logEvent("↑ session.close");
  const sid = sessionId;
  await audio.stopRecording(true).catch(err => addSystemMsg("等待音频发送完成失败：" + err.message));
  await postJSON("/api/close", { session_id: sid }).catch(() => {});
  // 通常由 local.closed 事件触发最终评价；若 SSE 已断开，则在此直接收尾。
  if (!evtSource || evtSource.readyState === EventSource.CLOSED) await finishCall(sid);
}
els.closeBtn.addEventListener("click", doClose);
els.callCloseBtn.addEventListener("click", doClose);

// ── 页面关闭时用 sendBeacon 尽量通知服务端结束会话 ────────────────────────────
window.addEventListener("pagehide", () => {
  if (!sessionId) return;
  const body = JSON.stringify({ session_id: sessionId, reason: "pagehide" });
  navigator.sendBeacon(API_BASE + "/api/close", new Blob([body], { type: "application/json" }));
});

// ── 其他按钮事件 ──────────────────────────────────────────────────────────────
els.clearMessagesBtn.addEventListener("click", () => {
  els.messages.innerHTML = "";
  activeUserMessage = null;
  activeAssistantMessage = null;
  clearAssistantTextReveal();
});
els.clearEventsBtn.addEventListener("click", clearEventLog);
els.errorToastCloseBtn.addEventListener("click", () => { els.errorToast.hidden = true; });
