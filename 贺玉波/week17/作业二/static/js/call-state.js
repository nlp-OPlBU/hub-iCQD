"use strict";

(() => {
  function createCallState(elements) {
    let durationTimer = null;

    function setStatus(text, className) {
      elements.status.textContent = text;
      elements.status.className = "status" + (className ? " " + className : "");
    }

    function setHeroState(text, className) {
      elements.heroCallState.textContent = text;
      elements.heroCallState.className = "call-state" + (className ? " " + className : "");
    }

    function setCallBubble(text) {
      elements.callStateBubble.textContent = text;
    }

    function setDurationStatus(text) {
      elements.callDuration.dataset.status = text;
      elements.callDuration.setAttribute("aria-label", elements.callDuration.textContent + "，" + text);
    }

    function showCallPage() {
      elements.callHero.hidden = true;
      elements.callPage.hidden = false;
      elements.callDuration.textContent = "00:00";
      setDurationStatus("通话中");
      const startedAt = Date.now();
      durationTimer = setInterval(() => {
        const seconds = Math.floor((Date.now() - startedAt) / 1000);
        const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
        const remainder = String(seconds % 60).padStart(2, "0");
        elements.callDuration.textContent = minutes + ":" + remainder;
        elements.callDuration.setAttribute("aria-label", elements.callDuration.textContent + "，" + elements.callDuration.dataset.status);
      }, 1000);
    }

    function hideCallPage() {
      stopDuration();
      elements.callHero.hidden = false;
      elements.callPage.hidden = true;
    }

    function stopDuration() {
      clearInterval(durationTimer);
      durationTimer = null;
    }

    return { setStatus, setHeroState, setCallBubble, setDurationStatus, showCallPage, hideCallPage, stopDuration };
  }

  window.InterviewCallState = { create: createCallState };
})();
