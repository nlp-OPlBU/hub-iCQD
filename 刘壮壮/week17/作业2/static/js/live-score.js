"use strict";

(() => {
  const makeNode = (...args) => window.InterviewDom.makeNode(...args);

  let snapshots = [];
  let scoringRound = null;

  function formatElapsed(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    const mins = Math.floor(total / 60);
    const secs = total % 60;
    return String(mins).padStart(2, "0") + ":" + String(secs).padStart(2, "0");
  }

  function formatDelta(delta) {
    if (delta == null || Number.isNaN(Number(delta))) return null;
    const val = Number(delta);
    if (val > 0) return { text: `↑ +${val.toFixed(1)}`, cls: "up" };
    if (val < 0) return { text: `↓ ${val.toFixed(1)}`, cls: "down" };
    return { text: "→ 0.0", cls: "flat" };
  }

  function buildSparkline(validItems) {
    if (validItems.length < 2) return null;
    const width = 260;
    const height = 64;
    const padX = 12;
    const padY = 10;
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("class", "live-sparkline");
    svg.setAttribute("aria-label", "实时打分趋势折线图");

    const stepX = (width - padX * 2) / Math.max(1, validItems.length - 1);
    const points = validItems.map((item, idx) => {
      const score = Math.max(0, Math.min(100, Number(item.overall_score) || 0));
      const x = padX + idx * stepX;
      const y = height - padY - (score / 100) * (height - padY * 2);
      return { x, y, score, round: item.round_index };
    });

    const polyline = document.createElementNS(ns, "polyline");
    polyline.setAttribute("fill", "none");
    polyline.setAttribute("stroke", "currentColor");
    polyline.setAttribute("stroke-width", "2.2");
    polyline.setAttribute("stroke-linecap", "round");
    polyline.setAttribute("stroke-linejoin", "round");
    polyline.setAttribute("points", points.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" "));
    svg.appendChild(polyline);

    points.forEach(p => {
      const circle = document.createElementNS(ns, "circle");
      circle.setAttribute("cx", p.x.toFixed(1));
      circle.setAttribute("cy", p.y.toFixed(1));
      circle.setAttribute("r", "3.2");
      circle.setAttribute("fill", "currentColor");
      const title = document.createElementNS(ns, "title");
      title.textContent = `第 ${p.round} 分钟：${p.score} 分`;
      circle.appendChild(title);
      svg.appendChild(circle);
    });

    return svg;
  }

  function renderTimelineSection(items, heading = "面试过程分钟级打分轨迹") {
    const valid = (items || []).filter(
      item => item && item.available && !item.skipped && item.overall_score != null,
    );
    if (!valid.length) return null;

    const section = makeNode("section", "evaluation-section live-timeline-section");
    section.appendChild(makeNode("h3", "", `${heading}（${valid.length} 次）`));

    const sparkline = buildSparkline(valid);
    if (sparkline) {
      const wrap = makeNode("div", "live-sparkline-wrap");
      wrap.appendChild(sparkline);
      section.appendChild(wrap);
    }

    const list = makeNode("div", "live-timeline-list");
    valid.forEach(item => {
      const row = makeNode("div", "live-timeline-item");
      const left = makeNode("div", "live-timeline-meta");
      left.append(
        makeNode("strong", "", `第 ${item.round_index} 次 · ${formatElapsed(item.elapsed_seconds)}`),
        makeNode("small", "", `累计 ${item.turn_count || 0} 条对话`),
      );
      const right = makeNode("div", "live-timeline-score");
      right.appendChild(makeNode("strong", "", `${item.overall_score} 分`));
      const delta = formatDelta(item.delta);
      if (delta) right.appendChild(makeNode("span", `live-delta ${delta.cls}`, delta.text));
      row.append(left, right);
      list.appendChild(row);
    });
    section.appendChild(list);
    return section;
  }

  function renderPanel(elements) {
    const valid = snapshots.filter(item => item.available && !item.skipped && item.overall_score != null);
    const latestValid = valid.length ? valid[valid.length - 1] : null;
    const latestAny = snapshots.length ? snapshots[snapshots.length - 1] : null;

    const root = makeNode("div", "live-score-panel");

    if (latestValid) {
      const header = makeNode("div", "live-score-hero");
      const scoreWrap = makeNode("div", "final-score");
      scoreWrap.append(
        makeNode("strong", "", String(latestValid.overall_score)),
        makeNode("span", "", "/ 100 实时五维分"),
      );
      header.appendChild(scoreWrap);

      const metaRow = makeNode("div", "live-score-badges");
      metaRow.appendChild(makeNode("span", "live-pill", `第 ${latestValid.round_index} 分钟 · ${formatElapsed(latestValid.elapsed_seconds)}`));
      const delta = formatDelta(latestValid.delta);
      if (delta) metaRow.appendChild(makeNode("span", `live-delta ${delta.cls}`, delta.text));
      header.appendChild(metaRow);
      root.appendChild(header);

      const dims = latestValid.dimension_scores || [];
      if (dims.length) {
        const dimSection = makeNode("section", "evaluation-section");
        dimSection.appendChild(makeNode("h3", "", "当前能力维度"));
        dims.forEach(item => {
          const row = makeNode("div", "dimension-row");
          const label = makeNode("div", "dimension-label");
          label.append(makeNode("strong", "", item.dimension || "能力"), makeNode("span", "", String(item.score ?? "—")));
          const meter = makeNode("div", "dimension-meter");
          const fill = makeNode("i", "");
          fill.style.width = Math.max(0, Math.min(100, Number(item.score) || 0)) + "%";
          meter.appendChild(fill);
          row.append(label, meter);
          dimSection.appendChild(row);
        });
        root.appendChild(dimSection);
      }

      const timeline = renderTimelineSection(valid, "分钟级得分轨迹");
      if (timeline) root.appendChild(timeline);
    } else {
      const empty = makeNode("div", "evaluation-empty");
      empty.append(
        makeNode("span", "evaluation-empty-icon", "◔"),
        makeNode("strong", "", "每 1 分钟自动实时打分"),
        makeNode("p", "", "候选人开始作答后，系统将每分钟基于当前对话进行一次轻量 JEV 阶段评分。"),
      );
      root.appendChild(empty);
    }

    if (scoringRound != null) {
      root.appendChild(makeNode("p", "jev-meta live-scoring-tip", `正在进行第 ${scoringRound} 次定时实时打分…`));
    } else if (latestAny && (!latestAny.available || latestAny.skipped) && latestAny.error) {
      root.appendChild(makeNode("p", "jev-meta" + (latestAny.skipped ? "" : " warning"), `第 ${latestAny.round_index} 分钟：${latestAny.error}`));
    }

    elements.evaluationContent.replaceChildren(root);
    if (scoringRound != null) {
      elements.evaluationStatus.textContent = `正在进行第 ${scoringRound} 分钟实时打分…`;
    } else if (valid.length) {
      elements.evaluationStatus.textContent = `实时打分中 · 每 1 分钟更新（已打分 ${valid.length} 次）`;
    } else {
      elements.evaluationStatus.textContent = "实时打分已开启 · 每 1 分钟更新";
    }
  }

  function reset(elements) {
    snapshots = [];
    scoringRound = null;
    renderPanel(elements);
  }

  function setScoring(event, elements) {
    scoringRound = event?.round_index || (snapshots.length + 1);
    renderPanel(elements);
  }

  function pushSnapshot(snapshot, elements) {
    scoringRound = null;
    if (snapshot) snapshots.push(snapshot);
    renderPanel(elements);
  }

  window.InterviewLiveScore = {
    reset,
    setScoring,
    pushSnapshot,
    renderTimelineSection,
  };
})();
