"use strict";

(() => {
  const makeNode = (...args) => window.InterviewDom.makeNode(...args);

  function createHistory({ apiBase, elements }) {
    function statusLabel(status) {
      return ({
        preparing: "准备中", prepared: "待面试", starting: "连接中", active: "进行中",
        completed: "已完成", preparation_failed: "准备失败", failed: "异常结束",
      })[status] || "已归档";
    }

    function dateLabel(value) {
      if (!value) return "时间未知";
      const date = new Date(value);
      return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
    }

    async function loadHistory() {
      elements.historyList.replaceChildren(makeNode("p", "history-placeholder", "正在读取本地记录…"));
      try {
        const response = await fetch(apiBase + "/api/history");
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
        const items = data.items || [];
        elements.historyList.replaceChildren();
        if (!items.length) {
          elements.historyList.appendChild(makeNode("p", "history-placeholder", "还没有保存的面试记录。"));
          elements.historyDetail.replaceChildren(makeNode("p", "history-placeholder", "准备面试后，记录会保存在本机 data 文件夹中。"));
          return;
        }
        items.forEach((item, index) => {
          const button = makeNode("button", "history-item");
          button.type = "button";
          button.dataset.sessionId = item.session_id;
          button.append(
            makeNode("strong", "", item.title || item.role_summary || "模拟面试"),
            makeNode("span", "", dateLabel(item.updated_at || item.created_at)),
            makeNode("small", "", `${statusLabel(item.status)} · ${item.question_count || 0} 道题`),
          );
          button.addEventListener("click", () => loadHistoryDetail(item.session_id));
          elements.historyList.appendChild(button);
          if (index === 0) loadHistoryDetail(item.session_id);
        });
      } catch (error) {
        elements.historyList.replaceChildren(makeNode("p", "history-error", "读取失败：" + error.message));
      }
    }

    async function loadHistoryDetail(sessionId) {
      elements.historyList.querySelectorAll(".history-item").forEach(button => {
        button.classList.toggle("active", button.dataset.sessionId === sessionId);
      });
      elements.historyDetail.replaceChildren(makeNode("p", "history-placeholder", "正在读取对话和评价…"));
      try {
        const response = await fetch(apiBase + "/api/history/" + encodeURIComponent(sessionId));
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
        renderHistoryDetail(data);
      } catch (error) {
        elements.historyDetail.replaceChildren(makeNode("p", "history-error", "读取失败：" + error.message));
      }
    }

    function renderHistoryDetail(data) {
      const metadata = data.metadata || {};
      const root = makeNode("div", "history-record");
      const header = makeNode("header", "history-record-head");
      header.append(
        makeNode("h3", "", metadata.title || metadata.role_summary || "模拟面试"),
        makeNode("p", "", `${statusLabel(metadata.status)} · ${dateLabel(metadata.created_at)}`),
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
        section.appendChild(makeNode("h4", "", "最终评价"));
        if (report.overall_score != null) section.appendChild(makeNode("strong", "history-overall-score", `五维加权分 ${report.overall_score} / 100`));
        const modelOverallScore = report.model_overall_score ?? report.jev?.scores?.overall?.score;
        if (modelOverallScore != null) {
          section.appendChild(makeNode("p", "jev-meta", `JEV 独立综合评分 ${modelOverallScore} 分，用于与五维加权分交叉验证。`));
        }
        (report.question_results || []).forEach((item, index) => {
          const category = item.category === "technical" ? "技术" : (item.category === "non_technical" ? "非技术" : "面试题");
          const statusLabels = {
            answered: "已回答", partial: "部分回答", unanswered: "已提问未回答",
            not_asked: "未提问", insufficient_evidence: "证据不足", unknown: "状态待确认",
          };
          const status = statusLabels[item.status] || "状态待确认";
          const row = makeNode("article", "history-question");
          row.append(
            makeNode("strong", "", `Q${index + 1} · ${category} · ${status} · ${item.score ?? "—"} 分`),
            makeNode("p", "", item.question || ""),
          );
          section.appendChild(row);
        });
        if (report.jev?.error) section.appendChild(makeNode("p", "jev-meta warning", report.jev.error));
        window.InterviewReport.appendAdvice(section, report, "h5");
        window.InterviewReport.appendStageScores(section, report.minute_scores, "h5");
        root.appendChild(section);
      }

      const transcript = data.transcript || [];
      const transcriptSection = makeNode("section", "history-section");
      transcriptSection.appendChild(makeNode("h4", "", `语音对话记录（${transcript.length}）`));
      if (!transcript.length) transcriptSection.appendChild(makeNode("p", "history-placeholder", "还没有语音转写记录。"));
      transcript.forEach(entry => {
        const turn = makeNode("article", "history-turn " + (entry.role === "user" ? "candidate" : "interviewer"));
        const speaker = entry.role === "user" ? "候选人" : "面试官";
        turn.append(makeNode("div", "history-turn-meta", `${speaker} · ${dateLabel(entry.ts)}`), makeNode("p", "", entry.text || ""));
        transcriptSection.appendChild(turn);
      });
      root.appendChild(transcriptSection);
      elements.historyDetail.replaceChildren(root);
    }

    function openHistory() {
      elements.historyModal.hidden = false;
      document.body.classList.add("history-open");
      loadHistory();
    }

    function closeHistory() {
      elements.historyModal.hidden = true;
      document.body.classList.remove("history-open");
    }

    elements.historyBtn.addEventListener("click", openHistory);
    elements.historyRefreshBtn.addEventListener("click", loadHistory);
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
