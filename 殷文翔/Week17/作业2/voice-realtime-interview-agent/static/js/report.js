"use strict";

(() => {
  const makeNode = (...args) => window.InterviewDom.makeNode(...args);

  const STATUS_LABELS = {
    answered: "已回答",
    partial: "部分回答",
    unanswered: "已提问未回答",
    not_asked: "未提问",
    insufficient_evidence: "证据不足",
    unknown: "状态待确认",
  };

  function hasAdviceContent(report) {
    if (!report) return false;
    if (report.summary || report.recommendation) return true;
    if ((report.strengths || []).length || (report.improvements || []).length || (report.next_steps || []).length) return true;
    if ((report.dimension_scores || []).some(item => item && item.comment)) return true;
    return (report.question_results || []).some(item =>
      item && (item.answer_summary || item.evidence || (item.missing_points || []).length || item.suggested_answer)
    );
  }

  function resolveAdviceState(report, explicitState) {
    if (explicitState) return explicitState;
    if (!report) return "idle";
    if (report.advice_status) return report.advice_status;
    return hasAdviceContent(report) ? "ready" : "idle";
  }

  function appendEvaluationList(parent, heading, items, variant) {
    if (!items || !items.length) return;
    const section = makeNode("section", "evaluation-section" + (variant ? " advice-list-block " + variant : ""));
    section.appendChild(makeNode("h4", "", heading));
    const list = makeNode("ul", "evaluation-list");
    items.forEach(item => {
      const text = String(item || "").trim();
      if (text) list.appendChild(makeNode("li", "", text));
    });
    if (list.children.length) {
      section.appendChild(list);
      parent.appendChild(section);
    }
  }

  function scoreToneClass(score) {
    const value = Number(score);
    if (!Number.isFinite(value)) return "";
    if (value >= 80) return "is-high";
    if (value >= 60) return "is-mid";
    return "is-low";
  }

  function summarizeTargetedCoaching(report) {
    const results = (report && report.question_results) || [];
    const weakQuestions = [];
    let techWeak = 0;
    let nonTechWeak = 0;

    results.forEach((item, index) => {
      const status = item.status || "unknown";
      const score = item.score != null ? Number(item.score) : null;
      const isWeak = ["partial", "insufficient_evidence", "unanswered"].includes(status)
        || (score != null && Number.isFinite(score) && score < 75);
      if (isWeak) {
        weakQuestions.push({
          index: index + 1,
          question: item.question || "",
          category: item.category || "",
          status,
          score,
        });
        if (item.category === "non_technical") nonTechWeak += 1;
        else techWeak += 1;
      }
    });

    const recommendedTrack = nonTechWeak > techWeak ? "non_technical" : "technical";
    const weakDims = ((report && report.dimension_scores) || [])
      .filter(item => item && item.score != null && Number.isFinite(Number(item.score)))
      .slice()
      .sort((a, b) => Number(a.score) - Number(b.score))
      .slice(0, 2);

    const parts = [];
    if (weakQuestions.length) {
      parts.push("重点打磨 " + weakQuestions.slice(0, 4).map(item => `Q${item.index}`).join("、"));
    }
    if (weakDims.length) {
      parts.push("补强维度：" + weakDims.map(item => `${item.dimension}（${item.score}分）`).join("、"));
    }
    return {
      recommendedTrack,
      weakQuestions,
      summaryText: parts.join(" · ") || "结合本场面试表现进行 1v1 针对性话术与思路带练",
    };
  }

  function buildSparklineNode(snapshots) {
    const points = (snapshots || [])
      .map((snap, idx) => ({
        idx,
        score: snap && snap.overall_score != null ? Number(snap.overall_score) : null,
      }))
      .filter(item => item.score != null && Number.isFinite(item.score));
    if (points.length < 2) return null;

    const width = 240;
    const height = 52;
    const padX = 8;
    const padY = 8;
    const minVal = Math.max(0, Math.min(...points.map(p => p.score)) - 8);
    const maxVal = Math.min(100, Math.max(...points.map(p => p.score)) + 8);
    const span = Math.max(10, maxVal - minVal);

    const coords = points.map((p, i) => {
      const x = padX + (i / (points.length - 1)) * (width - padX * 2);
      const y = height - padY - ((p.score - minVal) / span) * (height - padY * 2);
      return { x: Number(x.toFixed(1)), y: Number(y.toFixed(1)), score: p.score };
    });

    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "live-sparkline");
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("aria-label", "实时分数趋势折线图");

    const polyline = document.createElementNS(ns, "polyline");
    polyline.setAttribute("fill", "none");
    polyline.setAttribute("stroke", "#3d8b63");
    polyline.setAttribute("stroke-width", "2");
    polyline.setAttribute("stroke-linecap", "round");
    polyline.setAttribute("stroke-linejoin", "round");
    polyline.setAttribute("points", coords.map(c => `${c.x},${c.y}`).join(" "));
    svg.appendChild(polyline);

    coords.forEach((c, idx) => {
      const dot = document.createElementNS(ns, "circle");
      dot.setAttribute("cx", String(c.x));
      dot.setAttribute("cy", String(c.y));
      dot.setAttribute("r", idx === coords.length - 1 ? "3.5" : "2.2");
      dot.setAttribute("fill", idx === coords.length - 1 ? "#256c42" : "#79a98a");
      svg.appendChild(dot);
    });

    const wrap = makeNode("div", "live-sparkline-wrap");
    const caption = makeNode("div", "live-sparkline-caption");
    caption.append(
      makeNode("span", "", `实时趋势（共 ${points.length} 次快照）`),
      makeNode("strong", "", `当前 ${points[points.length - 1].score} 分`),
    );
    wrap.append(caption, svg);
    return wrap;
  }

  function buildLiveEvaluationNode(snapshots, options = {}) {
    const list = Array.isArray(snapshots) ? snapshots : [];
    const hiddenMode = Boolean(options.hiddenMode);
    const enabled = options.enabled !== false;
    const totalFallback = Number(options.totalQuestions) || 0;

    const root = makeNode("div", "live-evaluation");
    const toolbar = makeNode("div", "live-eval-toolbar");
    toolbar.appendChild(makeNode(
      "span",
      "live-eval-pill" + (enabled ? " is-active" : ""),
      enabled ? "实时 JEV 运行中" : "已关闭实时评估",
    ));

    if (enabled && options.onToggleHidden) {
      const toggleBtn = makeNode("button", "advice-action-btn", hiddenMode ? "显示实时分" : "考场隐藏");
      toggleBtn.type = "button";
      toggleBtn.addEventListener("click", options.onToggleHidden);
      toolbar.appendChild(toggleBtn);
    }
    root.appendChild(toolbar);

    if (!enabled) {
      const note = makeNode("div", "evaluation-empty");
      note.append(
        makeNode("strong", "", "已关闭面试中实时评估"),
        makeNode("p", "", "面试结束后将基于完整对话统一执行 JEV 客观评分与 AI 教练建议。"),
      );
      root.appendChild(note);
      return root;
    }

    if (hiddenMode) {
      const latest = list[list.length - 1] || null;
      const masked = makeNode("div", "live-masked-card");
      masked.append(
        makeNode("strong", "", "考场沉浸模式：实时分数已隐藏"),
        makeNode(
          "p",
          "",
          latest
            ? `后台仍在持续记录实时轨迹（已完成 ${list.length} 次快照，已覆盖 ${latest.covered_count ?? 0} / ${latest.total_questions || totalFallback} 题），面试结束后统一揭晓完整报告。`
            : "后台将在问答推进时静默记录实时评分轨迹，面试结束后统一揭晓完整报告。",
        ),
      );
      root.appendChild(masked);
      return root;
    }

    if (!list.length) {
      const waiting = makeNode("div", "evaluation-empty");
      waiting.append(
        makeNode("span", "evaluation-empty-icon", "✦"),
        makeNode("strong", "", "等待首轮问答完成"),
        makeNode("p", "", "每完成一轮有效问答（或满 1 分钟），将自动刷新题库覆盖进度与五维趋势。"),
      );
      root.appendChild(waiting);
      return root;
    }

    const latest = list[list.length - 1];
    const previous = list.length >= 2 ? list[list.length - 2] : null;
    const covered = Number(latest.covered_count || 0);
    const total = Number(latest.total_questions || totalFallback || (latest.question_results || []).length);
    const pct = total > 0 ? Math.min(100, Math.round((covered / total) * 100)) : 0;

    const head = makeNode("div", "live-eval-head");
    const orb = makeNode("div", "score-orb");
    orb.append(
      makeNode("strong", "", String(latest.overall_score ?? "—")),
      makeNode("span", "", "/ 100"),
    );

    const meta = makeNode("div", "live-eval-meta");
    const deltaRow = makeNode("div", "live-eval-delta-row");
    deltaRow.appendChild(makeNode("span", "live-eval-question", `已覆盖 ${covered} / ${total || "—"} 题`));
    if (previous && previous.overall_score != null && latest.overall_score != null) {
      const diff = Number((Number(latest.overall_score) - Number(previous.overall_score)).toFixed(1));
      if (diff > 0) deltaRow.appendChild(makeNode("span", "score-delta is-up", `↑ +${diff}`));
      else if (diff < 0) deltaRow.appendChild(makeNode("span", "score-delta is-down", `↓ ${diff}`));
      else deltaRow.appendChild(makeNode("span", "score-delta is-flat", "持平"));
    }
    const triggerLabel = latest.trigger === "interval" ? "定时快照" : "问答刷新";
    const latencyLabel = latest.latency_ms != null ? ` · ${Math.round(Number(latest.latency_ms))}ms` : "";
    meta.append(
      deltaRow,
      makeNode("p", "jev-meta", `第 ${latest.sequence || list.length} 次 · ${triggerLabel}${latencyLabel}`),
    );
    head.append(orb, meta);
    root.appendChild(head);

    if (total > 0) {
      const progressBar = makeNode("div", "live-progress-bar");
      const progressFill = makeNode("i", "");
      progressFill.style.width = pct + "%";
      progressBar.appendChild(progressFill);
      root.appendChild(progressBar);
    }

    if (!latest.jev_available && latest.jev_error) {
      root.appendChild(makeNode("p", "jev-meta warning", "实时 JEV 暂不可用：" + latest.jev_error));
    }

    const sparkline = buildSparklineNode(list);
    if (sparkline) root.appendChild(sparkline);

    const dims = latest.dimension_scores || [];
    const prevDimMap = new Map(
      ((previous && previous.dimension_scores) || []).map(item => [item.dimension, item.score]),
    );
    if (dims.length) {
      const section = makeNode("section", "evaluation-section");
      section.appendChild(makeNode("h3", "", "实时五维趋势"));
      dims.forEach(item => {
        const row = makeNode("div", "dimension-row");
        const label = makeNode("div", "dimension-label");
        const prevScore = prevDimMap.get(item.dimension);
        let scoreText = String(item.score ?? "—");
        if (prevScore != null && item.score != null) {
          const diff = Number((Number(item.score) - Number(prevScore)).toFixed(1));
          if (diff > 0) scoreText += ` (↑+${diff})`;
          else if (diff < 0) scoreText += ` (↓${diff})`;
        }
        label.append(makeNode("strong", "", item.dimension || "能力"), makeNode("span", "", scoreText));
        const meter = makeNode("div", "dimension-meter");
        const fill = makeNode("i", scoreToneClass(item.score));
        fill.style.width = Math.max(0, Math.min(100, Number(item.score) || 0)) + "%";
        meter.appendChild(fill);
        row.append(label, meter);
        section.appendChild(row);
      });
      root.appendChild(section);
    }

    const questions = latest.question_results || [];
    if (questions.length) {
      const qSection = makeNode("section", "evaluation-section");
      qSection.appendChild(makeNode("h3", "", "题库覆盖状态"));
      const grid = makeNode("div", "live-question-grid");
      questions.forEach((item, index) => {
        const statusKey = item.status || "unknown";
        const chip = makeNode("div", "live-question-chip is-" + statusKey);
        chip.title = `Q${index + 1}：${item.question || ""}（${STATUS_LABELS[statusKey] || "待确认"}）`;
        chip.append(
          makeNode("strong", "", `Q${index + 1}`),
          makeNode("span", "", STATUS_LABELS[statusKey] || "待确认"),
        );
        if (item.score != null) {
          chip.appendChild(makeNode("em", "", `${item.score}`));
        }
        grid.appendChild(chip);
      });
      qSection.appendChild(grid);
      root.appendChild(qSection);
    }

    return root;
  }

  function renderLive(snapshots, elements, options = {}) {
    const node = buildLiveEvaluationNode(snapshots, options);
    elements.evaluationContent.replaceChildren(node);
    const list = Array.isArray(snapshots) ? snapshots : [];
    if (options.enabled === false) {
      elements.evaluationStatus.textContent = "面试结束后统一评估";
    } else if (options.hiddenMode) {
      elements.evaluationStatus.textContent = list.length
        ? `后台已记录 ${list.length} 次实时快照`
        : "考场模式 · 静默记录中";
    } else if (list.length) {
      const latest = list[list.length - 1];
      elements.evaluationStatus.textContent = `实时更新 · 已覆盖 ${latest.covered_count ?? 0}/${latest.total_questions || options.totalQuestions || "—"} 题`;
    } else {
      elements.evaluationStatus.textContent = "实时评估已开启 · 等待首轮问答";
    }
  }

  function buildAdviceCard(report, options) {
    const adviceState = resolveAdviceState(report, options.adviceState);
    const onRequestAdvice = options.onRequestAdvice || options.onRetryAdvice;
    const card = makeNode("section", "advice-card is-" + adviceState);

    const head = makeNode("div", "advice-card-head");
    const titleWrap = makeNode("div", "advice-card-title");
    titleWrap.appendChild(makeNode("h3", "", "AI 面试教练建议"));
    if (adviceState === "ready" && report.advice_model) {
      titleWrap.appendChild(makeNode("span", "advice-model-tag", report.advice_model));
    }
    head.appendChild(titleWrap);

    if (onRequestAdvice && adviceState !== "loading") {
      const btnText = adviceState === "ready"
        ? "重新生成"
        : (adviceState === "failed" || adviceState === "unavailable" ? "重试生成" : "生成建议");
      const actionBtn = makeNode("button", "advice-action-btn", btnText);
      actionBtn.type = "button";
      actionBtn.addEventListener("click", () => onRequestAdvice(adviceState === "ready"));
      head.appendChild(actionBtn);
    }
    card.appendChild(head);

    if (adviceState === "loading") {
      const loading = makeNode("div", "advice-loading");
      loading.append(
        makeNode("span", "advice-spinner", ""),
        makeNode("p", "", "AI 面试教练正在结合完整转写、岗位要求与 JEV 评分整理针对性改进建议…"),
      );
      card.appendChild(loading);
      return card;
    }

    if (adviceState === "failed" || adviceState === "unavailable") {
      const fallbackMsg = adviceState === "unavailable"
        ? "未配置建议生成模型，当前仅展示 JEV 客观评分。"
        : "面试建议生成失败，JEV 评分已完整保留，可点击右上角重试。";
      card.appendChild(makeNode("p", "advice-status-note is-warning", report.advice_error || fallbackMsg));
      return card;
    }

    if (adviceState === "idle" && !hasAdviceContent(report)) {
      card.appendChild(makeNode(
        "p",
        "advice-status-note",
        onRequestAdvice
          ? "尚未生成 AI 面试教练建议，点击右上角「生成建议」即可基于本次转写与评分生成逐题复盘与口述示范。"
          : "等待生成 AI 面试教练建议…",
      ));
      return card;
    }

    if (report.summary) {
      card.appendChild(makeNode("p", "report-summary", report.summary));
    }
    appendEvaluationList(card, "表现亮点", report.strengths || [], "is-strength");
    appendEvaluationList(card, "优先提升项", report.improvements || [], "is-improvement");
    appendEvaluationList(card, "下一步练习清单", report.next_steps || [], "is-next-step");
    if (report.recommendation) {
      card.appendChild(makeNode("p", "report-recommendation", report.recommendation));
    }
    return card;
  }

  function buildCoachingCtaCard(report, options) {
    if (!options.onStartTargetedCoaching || !options.sessionId) return null;
    const plan = summarizeTargetedCoaching(report);
    const trackLabel = plan.recommendedTrack === "non_technical" ? "非技术面" : "技术面";
    const card = makeNode("section", "coaching-cta-card");
    card.append(
      makeNode("strong", "", `针对本次薄弱项开启 1v1 语音辅导（推荐：${trackLabel}）`),
      makeNode("p", "", plan.summaryText),
    );
    const btn = makeNode("button", "coaching-cta-btn", "带入本次复盘，去 1v1 语音辅导");
    btn.type = "button";
    btn.addEventListener("click", () => options.onStartTargetedCoaching({
      sourceInterviewId: options.sessionId,
      title: options.sessionTitle || "",
      track: plan.recommendedTrack,
      focusSummary: plan.summaryText,
      weakQuestions: plan.weakQuestions,
    }));
    card.appendChild(btn);
    return card;
  }

  function buildReportNode(report, options = {}) {
    const safeReport = report || {};
    const root = makeNode("div", "final-report" + (options.compact ? " is-compact" : ""));

    const scoreRow = makeNode("div", "final-score-row");
    const score = makeNode("div", "final-score");
    score.append(
      makeNode("strong", "", String(safeReport.overall_score ?? "—")),
      makeNode("span", "", "/ 100 五维加权分"),
    );
    scoreRow.appendChild(score);

    if (options.sessionId && options.apiBase !== undefined) {
      const summaryLink = makeNode("a", "report-download-link", "下载复盘 MD");
      summaryLink.href = options.apiBase + "/api/history/" + encodeURIComponent(options.sessionId) + "/file?name=summary.md";
      summaryLink.download = "summary.md";
      scoreRow.appendChild(summaryLink);
    }
    root.appendChild(scoreRow);

    if (safeReport.jev?.available) {
      const confidence = safeReport.jev.scores?.overall?.confidence || 0;
      const partial = safeReport.jev.partial ? " · 部分状态或评分项暂不可用" : "";
      root.appendChild(makeNode("p", "jev-meta", `JEV ${safeReport.jev.model || "模型"} · 置信度 ${Math.round(confidence * 100)}%${partial}`));
    } else {
      root.appendChild(makeNode("p", "jev-meta warning", safeReport.jev?.error || "JEV 未返回评分，题目状态待确认"));
    }

    const modelOverallScore = safeReport.model_overall_score ?? safeReport.jev?.scores?.overall?.score;
    if (modelOverallScore != null) {
      const delta = safeReport.overall_score == null
        ? ""
        : `；与五维加权分相差 ${Math.abs(Number(safeReport.overall_score) - Number(modelOverallScore)).toFixed(1)} 分`;
      root.appendChild(makeNode("p", "jev-meta", `五维加权分按各维度等权计算；JEV 独立综合评分 ${modelOverallScore} 分，用于交叉验证${delta}。`));
    }

    root.appendChild(buildAdviceCard(safeReport, options));

    const ctaCard = buildCoachingCtaCard(safeReport, options);
    if (ctaCard) root.appendChild(ctaCard);

    if (Array.isArray(options.liveEvaluations) && options.liveEvaluations.length >= 2) {
      const sparkline = buildSparklineNode(options.liveEvaluations);
      if (sparkline) root.appendChild(sparkline);
    }

    const dimensions = safeReport.dimension_scores || [];
    if (dimensions.length) {
      const section = makeNode("section", "evaluation-section");
      section.appendChild(makeNode("h3", "", "能力维度"));
      dimensions.forEach(item => {
        const row = makeNode("div", "dimension-row");
        const label = makeNode("div", "dimension-label");
        label.append(makeNode("strong", "", item.dimension || "能力"), makeNode("span", "", String(item.score ?? "—")));
        const meter = makeNode("div", "dimension-meter");
        const fill = makeNode("i", scoreToneClass(item.score));
        fill.style.width = Math.max(0, Math.min(100, Number(item.score) || 0)) + "%";
        meter.appendChild(fill);
        row.append(label, meter);
        if (item.comment) row.appendChild(makeNode("p", "dimension-comment", item.comment));
        section.appendChild(row);
      });
      root.appendChild(section);
    }

    const results = safeReport.question_results || [];
    if (results.length) {
      const section = makeNode("section", "evaluation-section question-results");
      section.appendChild(makeNode("h3", "", "逐题复盘"));
      results.forEach((item, index) => {
        const row = makeNode("article", "question-result");
        const category = item.category === "technical" ? "技术" : (item.category === "non_technical" ? "非技术" : "面试题");
        const statusKey = item.status || "unknown";
        const statusLabel = STATUS_LABELS[statusKey] || STATUS_LABELS.unknown;

        const header = makeNode("div", "question-result-head");
        const metaLeft = makeNode("div", "question-result-tags");
        metaLeft.append(
          makeNode("strong", "", `Q${index + 1}`),
          makeNode("span", "question-category-pill", category),
          makeNode("span", "status-pill is-" + statusKey, statusLabel),
        );
        header.append(metaLeft, makeNode("span", "question-score-badge", `${item.score ?? "—"} 分`));
        row.append(header, makeNode("p", "question-text", item.question || ""));

        if (item.answer_summary) {
          row.appendChild(makeNode("p", "result-answer", item.answer_summary));
        }
        if (item.evidence) {
          row.appendChild(makeNode("blockquote", "evaluation-evidence", "“" + item.evidence + "”"));
        }
        if (item.missing_points?.length) {
          const missing = makeNode("div", "result-missing");
          missing.appendChild(makeNode("strong", "", "可补充要点："));
          missing.appendChild(document.createTextNode(item.missing_points.join("、")));
          row.appendChild(missing);
        }
        if (item.suggested_answer) {
          const details = makeNode("details", "result-suggested");
          if (options.expandSuggestions) details.open = true;
          details.append(
            makeNode("summary", "", "查看口述优化示范"),
            makeNode("p", "", item.suggested_answer),
          );
          row.appendChild(details);
        }
        section.appendChild(row);
      });
      root.appendChild(section);
    }

    root.appendChild(makeNode("p", "report-caveat", "评价与建议仅基于本次转写与简历证据，用于练习复盘，不构成招聘录用结论。"));
    return root;
  }

  function render(report, elements, options = {}) {
    const adviceState = resolveAdviceState(report, options.adviceState);
    const root = buildReportNode(report, options);
    elements.evaluationContent.replaceChildren(root);
    if (adviceState === "loading") {
      elements.evaluationStatus.textContent = "JEV 已出分 · 正在生成 AI 建议…";
    } else if (adviceState === "ready") {
      elements.evaluationStatus.textContent = "JEV 评分与 AI 建议已生成";
    } else if (adviceState === "failed") {
      elements.evaluationStatus.textContent = "JEV 已出分 · 建议生成失败（可重试）";
    } else if (adviceState === "unavailable") {
      elements.evaluationStatus.textContent = "JEV 报告已生成（建议模型未配置）";
    } else {
      elements.evaluationStatus.textContent = "面试后报告已生成";
    }
  }

  window.InterviewReport = {
    render,
    renderLive,
    buildReportNode,
    buildLiveEvaluationNode,
    buildSparklineNode,
    resolveAdviceState,
    summarizeTargetedCoaching,
    STATUS_LABELS,
  };
})();
