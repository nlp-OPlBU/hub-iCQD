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
    appendEvaluationList(root, "提升建议", report.improvements || []);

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

  function buildLivePanel(elements) {
    const root = makeNode("div", "live-eval");
    root.appendChild(makeNode("p", "evaluation-note", "面试中每分钟基于当前对话更新过程参考分，最终以面试结束报告为准。"));
    const head = makeNode("div", "live-eval-head");
    const orb = makeNode("div", "score-orb");
    orb.append(makeNode("strong", "", "—"), makeNode("span", "", "/ 100 实时"));
    const info = makeNode("div");
    info.append(
      makeNode("p", "live-eval-question", "等待第一次评分…"),
      makeNode("p", "live-eval-progress", ""),
    );
    head.append(orb, info);
    root.append(head, makeNode("div", "dimension-chips"), makeNode("div", "live-timeline"));
    elements.evaluationContent.replaceChildren(root);
    elements.evaluationStatus.textContent = "面试中 · 实时评分";
    return root;
  }

  function renderLive(record, elements) {
    const root = elements.evaluationContent.querySelector(".live-eval") || buildLivePanel(elements);
    root.querySelector(".score-orb strong").textContent =
      record.overall_score == null ? "—" : String(record.overall_score);
    root.querySelector(".live-eval-question").textContent =
      "第 " + record.minute + " 分钟 · 当前 Q" + record.current_question + " / " + record.question_count;
    const progress = "已回答 " + (record.answered || 0) + " 题 · 覆盖 " + (record.covered || 0) + " 题";
    root.querySelector(".live-eval-progress").textContent =
      record.error ? progress + " · 部分数据暂不可用" : progress;

    const chips = root.querySelector(".dimension-chips");
    chips.replaceChildren();
    (record.dimension_scores || []).forEach(item => {
      chips.appendChild(makeNode("span", "dimension-chip", item.label + " " + item.score));
    });

    const timeline = root.querySelector(".live-timeline");
    const row = makeNode("article", "live-timeline-item");
    row.append(
      makeNode("strong", "", "第 " + record.minute + " 分钟"),
      makeNode("span", "", record.overall_score == null ? "—" : record.overall_score + " 分"),
      makeNode("small", "", "覆盖 " + (record.covered || 0) + "/" + record.question_count),
    );
    timeline.prepend(row);
  }

  window.InterviewReport = { render, renderLive };
})();
