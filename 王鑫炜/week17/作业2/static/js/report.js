"use strict";

(() => {
  const makeNode = (...args) => window.InterviewDom.makeNode(...args);

  function appendEvaluationList(parent, heading, items) {
    if (!items || !items.length) return;
    const section = makeNode("section", "evaluation-section");
    section.appendChild(makeNode("h3", "", heading));
    const list = makeNode("ul", "evaluation-list");
    items.forEach(item => list.appendChild(makeNode("li", "", item)));
    section.appendChild(list);
    parent.appendChild(section);
  }

  function minuteScoreLabel(item) {
    const minutes = Math.floor(item.elapsed_seconds / 60);
    const seconds = String(item.elapsed_seconds % 60).padStart(2, "0");
    const detail = item.status === "scored" ? `${item.score} / 100` :
      item.status === "insufficient_evidence" ? "无新增候选人转写" : "评分暂不可用";
    return `${minutes}:${seconds} · ${detail}`;
  }

  function appendStageScores(parent, items, headingTag = "h3") {
    if (!items?.length) return;
    const section = makeNode("section", "evaluation-section");
    section.appendChild(makeNode(headingTag, "", "通话阶段分"));
    const list = makeNode("ul", "evaluation-list");
    items.forEach(item => list.appendChild(makeNode("li", "", minuteScoreLabel(item))));
    section.appendChild(list);
    parent.appendChild(section);
  }

  function renderLiveScores(items, elements) {
    const root = makeNode("div", "final-report");
    appendStageScores(root, items);
    elements.evaluationContent.replaceChildren(root);
    elements.evaluationStatus.textContent = "最新阶段评分 · " + minuteScoreLabel(items.at(-1));
  }

  function appendAdvice(parent, report, headingTag = "h3") {
    const items = report.advice || [];
    if (!items.length && !["unavailable", "insufficient_evidence"].includes(report.advice_status)) return;
    const section = makeNode("section", "evaluation-section");
    section.appendChild(makeNode(headingTag, "", "提升建议"));
    if (!items.length) {
      const detail = report.advice_status === "unavailable"
        ? "建议生成暂不可用。"
        : "本场回答中缺少足够的证据，暂时无法给出具体建议。";
      section.appendChild(makeNode("p", "", detail));
    }
    for (const item of items) {
      const card = makeNode("article", "question-result");
      card.append(
        makeNode("blockquote", "evaluation-evidence", "“" + item.evidence + "”"),
        makeNode("p", "result-answer", item.observation),
        makeNode("p", "result-missing", "练习 · " + item.practice),
      );
      section.appendChild(card);
    }
    parent.appendChild(section);
  }

  function render(report, elements) {
    const root = makeNode("div", "final-report");
    const score = makeNode("div", "final-score");
    score.append(makeNode("strong", "", String(report.overall_score ?? "—")), makeNode("span", "", "/ 100 五维加权分"));
    root.append(score);
    if (report.jev?.available) {
      const confidence = report.jev.scores?.overall?.confidence || 0;
      const partial = report.jev.partial ? " · 部分状态或评分项暂不可用" : "";
      root.appendChild(makeNode("p", "jev-meta", `JEV ${report.jev.model || "模型"} · 置信度 ${Math.round(confidence * 100)}%${partial}`));
    } else {
      root.appendChild(makeNode("p", "jev-meta warning", report.jev?.error || "JEV 未返回评分，题目状态待确认"));
    }
    const modelOverallScore = report.model_overall_score ?? report.jev?.scores?.overall?.score;
    if (modelOverallScore != null) {
      const delta = report.overall_score == null ? "" : `；与五维加权分相差 ${Math.abs(Number(report.overall_score) - Number(modelOverallScore)).toFixed(1)} 分`;
      root.appendChild(makeNode("p", "jev-meta", `五维加权分按各维度等权计算；JEV 独立综合评分 ${modelOverallScore} 分，用于交叉验证${delta}。`));
    }
    if (report.summary) root.appendChild(makeNode("p", "report-summary", report.summary));
    appendEvaluationList(root, "表现亮点", report.strengths || []);
    appendAdvice(root, report);
    if (!report.advice?.length) appendEvaluationList(root, "提升建议", report.improvements || []);
    appendStageScores(root, report.minute_scores);

    const dimensions = report.dimension_scores || [];
    if (dimensions.length) {
      const section = makeNode("section", "evaluation-section");
      section.appendChild(makeNode("h3", "", "能力维度"));
      dimensions.forEach(item => {
        const row = makeNode("div", "dimension-row");
        const label = makeNode("div", "dimension-label");
        label.append(makeNode("strong", "", item.dimension || "能力"), makeNode("span", "", String(item.score ?? "—")));
        const meter = makeNode("div", "dimension-meter");
        const fill = makeNode("i", "");
        fill.style.width = Math.max(0, Math.min(100, Number(item.score) || 0)) + "%";
        meter.appendChild(fill);
        row.append(label, meter);
        if (item.comment) row.appendChild(makeNode("p", "dimension-comment", item.comment));
        section.appendChild(row);
      });
      root.appendChild(section);
    }

    const results = report.question_results || [];
    if (results.length) {
      const section = makeNode("section", "evaluation-section question-results");
      section.appendChild(makeNode("h3", "", "逐题复盘"));
      results.forEach((item, index) => {
        const row = makeNode("article", "question-result");
        const category = item.category === "technical" ? "技术" : (item.category === "non_technical" ? "非技术" : "面试题");
        const statusLabels = {
          answered: "已回答", partial: "部分回答", unanswered: "已提问未回答",
          not_asked: "未提问", insufficient_evidence: "证据不足", unknown: "状态待确认",
        };
        const statusLabel = statusLabels[item.status] || "状态待确认";
        row.append(
          makeNode("strong", "", `Q${index + 1} · ${category} · ${statusLabel} · ${item.score ?? "—"} 分`),
          makeNode("p", "", item.question || ""),
        );
        if (item.answer_summary) row.appendChild(makeNode("p", "result-answer", item.answer_summary));
        if (item.evidence) row.appendChild(makeNode("blockquote", "evaluation-evidence", "“" + item.evidence + "”"));
        if (item.missing_points?.length) row.appendChild(makeNode("p", "result-missing", "可补充：" + item.missing_points.join("、")));
        section.appendChild(row);
      });
      root.appendChild(section);
    }
    if (report.recommendation) root.appendChild(makeNode("p", "report-recommendation", report.recommendation));
    root.appendChild(makeNode("p", "report-caveat", "评价仅基于本次转写证据，用于练习复盘。"));
    elements.evaluationContent.replaceChildren(root);
    elements.evaluationStatus.textContent = "面试后报告已生成";
  }

  window.InterviewReport = { render, renderLiveScores, appendAdvice, appendStageScores };
})();
