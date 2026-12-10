"use strict";

(() => {
  const makeNode = (...args) => window.InterviewDom.makeNode(...args);

  const PRIORITY_LABELS = { high: "高优先", medium: "中优先", low: "低优先" };
  const STATUS_LABELS = {
    answered: "已回答",
    partial: "部分回答",
    unanswered: "已提问未回答",
    not_asked: "未提问",
    insufficient_evidence: "证据不足",
    unknown: "状态待确认",
  };

  function appendEvaluationList(parent, heading, items) {
    if (!items || !items.length) return;
    const section = makeNode("section", "evaluation-section");
    section.appendChild(makeNode("h3", "", heading));
    const list = makeNode("ul", "evaluation-list");
    items.forEach(item => list.appendChild(makeNode("li", "", item)));
    section.appendChild(list);
    parent.appendChild(section);
  }

  function appendAdviceSection(root, advice) {
    if (!advice) return;
    const container = makeNode("section", "evaluation-section advice-panel");
    const head = makeNode("div", "advice-panel-head");
    head.appendChild(makeNode("h3", "", "候选人复盘与提升建议"));
    if (advice.model) head.appendChild(makeNode("span", "advice-badge", advice.model));
    container.appendChild(head);

    if (!advice.available) {
      container.appendChild(makeNode("p", "jev-meta warning", advice.error || "建议 Agent 暂不可用"));
      root.appendChild(container);
      return;
    }

    if (advice.overall_summary) {
      container.appendChild(makeNode("p", "report-summary", advice.overall_summary));
    }
    if (advice.pacing_feedback) {
      const pacing = makeNode("div", "advice-callout");
      pacing.append(
        makeNode("strong", "", "过程节奏复盘"),
        makeNode("p", "", advice.pacing_feedback),
      );
      container.appendChild(pacing);
    }

    appendEvaluationList(container, "表现亮点", advice.strengths || []);
    appendEvaluationList(container, "核心待改进点", advice.weaknesses || []);

    if (Array.isArray(advice.dimension_advice) && advice.dimension_advice.length) {
      const dimSec = makeNode("section", "evaluation-section");
      dimSec.appendChild(makeNode("h3", "", "维度诊断与改进"));
      advice.dimension_advice.forEach(item => {
        const card = makeNode("article", "advice-card");
        const scorePart = item.current_score != null ? ` · ${item.current_score} 分` : "";
        card.appendChild(makeNode("strong", "", `${item.dimension || "能力维度"}${scorePart}`));
        if (item.diagnosis) card.appendChild(makeNode("p", "advice-diagnosis", `现状：${item.diagnosis}`));
        if (item.suggestion) card.appendChild(makeNode("p", "advice-suggestion", `建议：${item.suggestion}`));
        dimSec.appendChild(card);
      });
      container.appendChild(dimSec);
    }

    if (Array.isArray(advice.question_advice) && advice.question_advice.length) {
      const qSec = makeNode("section", "evaluation-section");
      qSec.appendChild(makeNode("h3", "", "逐题优化建议"));
      advice.question_advice.forEach(item => {
        const card = makeNode("article", "advice-card");
        const statusText = STATUS_LABELS[item.status] || "状态待确认";
        card.append(
          makeNode("strong", "", `Q${item.question_index} · ${statusText}`),
          makeNode("p", "advice-question", item.question || ""),
        );
        if (item.evidence_quote) {
          card.appendChild(makeNode("blockquote", "evaluation-evidence", item.evidence_quote));
        }
        if (Array.isArray(item.missing_points) && item.missing_points.length) {
          card.appendChild(makeNode("p", "result-missing", "可补充要点：" + item.missing_points.join("、")));
        }
        if (item.improvement_tip) {
          card.appendChild(makeNode("p", "advice-suggestion", "优化思路：" + item.improvement_tip));
        }
        qSec.appendChild(card);
      });
      container.appendChild(qSec);
    }

    if (Array.isArray(advice.action_plan) && advice.action_plan.length) {
      const planSec = makeNode("section", "evaluation-section");
      planSec.appendChild(makeNode("h3", "", "短期练习行动计划"));
      advice.action_plan.forEach(item => {
        const card = makeNode("article", "advice-card advice-plan-item");
        const top = makeNode("div", "advice-plan-head");
        top.append(
          makeNode("span", `advice-priority ${item.priority || "medium"}`, PRIORITY_LABELS[item.priority] || "建议"),
          makeNode("strong", "", item.focus_area || "重点练习"),
        );
        card.appendChild(top);
        if (item.action) card.appendChild(makeNode("p", "", `行动：${item.action}`));
        if (item.expected_outcome) card.appendChild(makeNode("p", "advice-outcome", `预期效果：${item.expected_outcome}`));
        planSec.appendChild(card);
      });
      container.appendChild(planSec);
    }

    if (advice.closing_encouragement) {
      container.appendChild(makeNode("p", "report-recommendation", advice.closing_encouragement));
    }

    root.appendChild(container);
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

    if (!report.advice) {
      if (report.summary) root.appendChild(makeNode("p", "report-summary", report.summary));
      appendEvaluationList(root, "表现亮点", report.strengths || []);
      appendEvaluationList(root, "提升建议", report.improvements || []);
    }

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

    if (window.InterviewLiveScore && Array.isArray(report.live_scores) && report.live_scores.length) {
      const liveSection = window.InterviewLiveScore.renderTimelineSection(report.live_scores);
      if (liveSection) root.appendChild(liveSection);
    }

    appendAdviceSection(root, report.advice);

    const results = report.question_results || [];
    if (results.length) {
      const section = makeNode("section", "evaluation-section question-results");
      section.appendChild(makeNode("h3", "", "逐题复盘"));
      results.forEach((item, index) => {
        const row = makeNode("article", "question-result");
        const category = item.category === "technical" ? "技术" : (item.category === "non_technical" ? "非技术" : "面试题");
        const statusLabel = STATUS_LABELS[item.status] || "状态待确认";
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
    if (!report.advice && report.recommendation) {
      root.appendChild(makeNode("p", "report-recommendation", report.recommendation));
    }
    root.appendChild(makeNode("p", "report-caveat", "评价与建议仅基于本次转写证据，用于练习复盘。"));
    elements.evaluationContent.replaceChildren(root);
    elements.evaluationStatus.textContent = report.advice?.available
      ? "面试后报告与提升建议已生成"
      : "面试后报告已生成";
  }

  window.InterviewReport = { render };
})();
