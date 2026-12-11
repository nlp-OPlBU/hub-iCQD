"use strict";

(() => {
  const makeNode = (...args) => window.InterviewDom.makeNode(...args);

  function createHistory({ apiBase, elements, onStartTargetedCoaching }) {
    let activeDetailSessionId = "";
    let activeDetailData = null;

    function statusLabel(status) {
      return ({
        preparing: "准备中", prepared: "待面试", starting: "连接中", active: "进行中",
        completed: "已完成", preparation_failed: "准备失败", failed: "异常结束",
      })[status] || "已归档";
    }

    function coachingTrackLabel(track) {
      return track === "non_technical" ? "非技术面辅导" : "技术面辅导";
    }

    function itemSubtitle(item) {
      if (item.session_mode === "coaching") {
        return `${coachingTrackLabel(item.coaching_track)} · ${statusLabel(item.status)} · ${item.turn_count || 0} 轮对话`;
      }
      const parts = [statusLabel(item.status), `${item.question_count || 0} 道题`];
      if (item.overall_score != null) parts.push(`${item.overall_score} 分`);
      if (item.advice_available) parts.push("含建议");
      return parts.join(" · ");
    }

    function dateLabel(value) {
      if (!value) return "时间未知";
      const date = new Date(value);
      return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
    }

    async function loadHistory(selectedSessionId = "") {
      elements.historyList.replaceChildren(makeNode("p", "history-placeholder", "正在读取本地记录…"));
      try {
        const response = await fetch(apiBase + "/api/history");
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
        const items = data.items || [];
        elements.historyList.replaceChildren();
        if (!items.length) {
          activeDetailSessionId = "";
          activeDetailData = null;
          elements.historyList.appendChild(makeNode("p", "history-placeholder", "还没有保存的面试记录。"));
          elements.historyDetail.replaceChildren(makeNode("p", "history-placeholder", "准备面试后，记录会保存在本机 data 文件夹中。"));
          return;
        }
        const targetId = selectedSessionId && items.some(item => item.session_id === selectedSessionId)
          ? selectedSessionId
          : items[0].session_id;
        items.forEach(item => {
          const button = makeNode("button", "history-item");
          button.type = "button";
          button.dataset.sessionId = item.session_id;
          button.append(
            makeNode("strong", "", item.title || item.role_summary || "模拟面试"),
            makeNode("span", "", dateLabel(item.updated_at || item.created_at)),
            makeNode("small", "", itemSubtitle(item)),
          );
          button.addEventListener("click", () => loadHistoryDetail(item.session_id));
          elements.historyList.appendChild(button);
        });
        loadHistoryDetail(targetId);
      } catch (error) {
        elements.historyList.replaceChildren(makeNode("p", "history-error", "读取失败：" + error.message));
      }
    }

    async function loadHistoryDetail(sessionId) {
      activeDetailSessionId = sessionId;
      elements.historyList.querySelectorAll(".history-item").forEach(button => {
        button.classList.toggle("active", button.dataset.sessionId === sessionId);
      });
      elements.historyDetail.replaceChildren(makeNode("p", "history-placeholder", "正在读取对话和评价…"));
      try {
        const response = await fetch(apiBase + "/api/history/" + encodeURIComponent(sessionId));
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
        if (activeDetailSessionId !== sessionId) return;
        activeDetailData = data;
        renderHistoryDetail(data);
      } catch (error) {
        if (activeDetailSessionId !== sessionId) return;
        elements.historyDetail.replaceChildren(makeNode("p", "history-error", "读取失败：" + error.message));
      }
    }

    async function requestHistoryAdvice(sessionId, force) {
      if (!activeDetailData || activeDetailSessionId !== sessionId) return;
      renderHistoryDetail(activeDetailData, { adviceState: "loading" });
      try {
        const response = await fetch(apiBase + "/api/advice", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId, force: Boolean(force) }),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
        if (activeDetailSessionId !== sessionId) return;
        await loadHistoryDetail(sessionId);
        // 同步刷新左侧列表中的“含建议”角标，同时保持当前详情选中项不变。
        refreshListSubtitles();
      } catch (error) {
        if (activeDetailSessionId !== sessionId) return;
        const fallbackReport = {
          ...(activeDetailData.report || {}),
          advice_status: "failed",
          advice_error: error.message || "建议生成失败",
        };
        renderHistoryDetail({ ...activeDetailData, report: fallbackReport }, { adviceState: "failed" });
      }
    }

    async function refreshListSubtitles() {
      try {
        const response = await fetch(apiBase + "/api/history");
        const data = await response.json().catch(() => ({}));
        if (!response.ok) return;
        const byId = new Map((data.items || []).map(item => [item.session_id, item]));
        elements.historyList.querySelectorAll(".history-item").forEach(button => {
          const item = byId.get(button.dataset.sessionId);
          const small = button.querySelector("small");
          if (item && small) small.textContent = itemSubtitle(item);
        });
      } catch (_) {
        // 忽略后台列表元数据刷新失败，避免打断当前阅读。
      }
    }

    function renderHistoryDetail(data, options = {}) {
      const metadata = data.metadata || {};
      const isCoaching = metadata.session_mode === "coaching";
      const root = makeNode("div", "history-record");
      const header = makeNode("header", "history-record-head");
      const metaPrefix = isCoaching ? `${coachingTrackLabel(metadata.coaching_track)} · ` : "";
      header.append(
        makeNode("h3", "", metadata.title || metadata.role_summary || (isCoaching ? coachingTrackLabel(metadata.coaching_track) : "模拟面试")),
        makeNode("p", "", `${metaPrefix}${statusLabel(metadata.status)} · ${dateLabel(metadata.created_at)}`),
      );
      root.appendChild(header);

      const files = data.files || [];
      if (files.length) {
        const section = makeNode("section", "history-section");
        section.appendChild(makeNode("h4", "", "档案文件"));
        const fileList = makeNode("div", "history-files");
        files.forEach(name => {
          const link = makeNode("a", "", name);
          link.href = apiBase + "/api/history/" + encodeURIComponent(metadata.session_id) + "/file?name=" + encodeURIComponent(name);
          link.download = name;
          fileList.appendChild(link);
        });
        section.appendChild(fileList);
        root.appendChild(section);
      }

      const report = data.report;
      if (report) {
        const section = makeNode("section", "history-section history-report");
        section.appendChild(makeNode("h4", "", "最终评价与 AI 建议"));
        const canGenerateAdvice = !isCoaching
          && ["completed", "failed"].includes(metadata.status)
          && (data.transcript || []).length > 0;
        const liveSnapshots = (data.live_evaluations || [])
          .map(entry => entry && entry.evaluation)
          .filter(Boolean);
        const reportNode = window.InterviewReport.buildReportNode(report, {
          apiBase,
          sessionId: metadata.session_id,
          sessionTitle: metadata.title || metadata.role_summary || "模拟面试",
          liveEvaluations: liveSnapshots,
          adviceState: options.adviceState,
          onRequestAdvice: canGenerateAdvice
            ? (force => requestHistoryAdvice(metadata.session_id, force))
            : null,
          onStartTargetedCoaching: (!isCoaching && onStartTargetedCoaching)
            ? (payload => {
              closeHistory();
              onStartTargetedCoaching(payload);
            })
            : null,
        });
        section.appendChild(reportNode);
        root.appendChild(section);
      }

      const transcript = data.transcript || [];
      const transcriptSection = makeNode("section", "history-section");
      transcriptSection.appendChild(makeNode("h4", "", `语音对话记录（${transcript.length}）`));
      if (!transcript.length) transcriptSection.appendChild(makeNode("p", "history-placeholder", "还没有语音转写记录。"));
      transcript.forEach(entry => {
        const turn = makeNode("article", "history-turn " + (entry.role === "user" ? "candidate" : "interviewer"));
        const speaker = entry.role === "user"
          ? (isCoaching ? "学员" : "候选人")
          : (isCoaching ? "面试老师" : "面试官");
        turn.append(makeNode("div", "history-turn-meta", `${speaker} · ${dateLabel(entry.ts)}`), makeNode("p", "", entry.text || ""));
        transcriptSection.appendChild(turn);
      });
      root.appendChild(transcriptSection);
      elements.historyDetail.replaceChildren(root);
    }

    function openHistory() {
      elements.historyModal.hidden = false;
      document.body.classList.add("history-open");
      loadHistory(activeDetailSessionId);
    }

    function closeHistory() {
      elements.historyModal.hidden = true;
      document.body.classList.remove("history-open");
    }

    elements.historyBtn.addEventListener("click", openHistory);
    elements.historyRefreshBtn.addEventListener("click", () => loadHistory(activeDetailSessionId));
    elements.historyCloseBtn.addEventListener("click", closeHistory);
    elements.historyModal.addEventListener("click", event => {
      if (event.target === elements.historyModal) closeHistory();
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !elements.historyModal.hidden) closeHistory();
    });
    return { loadHistory, openHistory, closeHistory };
  }

  window.InterviewHistory = { create: createHistory };
})();
