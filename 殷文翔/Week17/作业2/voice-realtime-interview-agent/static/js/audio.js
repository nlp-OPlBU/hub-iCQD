"use strict";

(() => {
  function bytesToBase64(bytes) {
    let binary = "";
    const step = 0x8000;
    for (let i = 0; i < bytes.length; i += step) {
      binary += String.fromCharCode(...bytes.subarray(i, i + step));
    }
    return btoa(binary);
  }

  function base64ToBytes(value) {
    const raw = atob(value);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    return bytes;
  }

  function downsampleToPcm16(input, inputRate, targetRate = 16000) {
    const ratio = inputRate / targetRate;
    const output = new Int16Array(Math.floor(input.length / ratio));
    for (let i = 0; i < output.length; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(Math.floor((i + 1) * ratio), input.length);
      let sum = 0;
      for (let j = start; j < end; j++) sum += input[j];
      const sample = Math.max(-1, Math.min(1, sum / Math.max(1, end - start)));
      output[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    }
    return new Uint8Array(output.buffer);
  }

  class BufferedPlayer {
    constructor() { this.chunks = []; this.audio = null; this.url = ""; }
    enqueue(bytes) { if (bytes && bytes.length) this.chunks.push(bytes.slice()); }
    async finish() {
      if (!this.chunks.length) return;
      // 不支持 MediaSource 时只能先收齐整段 Ogg，再一次性播放。
      const blob = new Blob(this.chunks, { type: "audio/ogg; codecs=opus" });
      this.chunks = [];
      this.url = URL.createObjectURL(blob);
      this.audio = new Audio(this.url);
      await this.audio.play().catch(() => { this.audio = null; });
    }
    busy() { return this.chunks.length > 0 || !!(this.audio && !this.audio.ended); }
    playing() { return !!(this.audio && !this.audio.paused && !this.audio.ended); }
    async stop() {
      if (this.audio) { this.audio.pause(); this.audio.removeAttribute("src"); this.audio.load(); this.audio = null; }
      if (this.url) { URL.revokeObjectURL(this.url); this.url = ""; }
      this.chunks = [];
    }
  }

  class MediaSourcePlayer {
    static supported() {
      const Source = window.MediaSource || window.ManagedMediaSource;
      return !!Source && Source.isTypeSupported && Source.isTypeSupported("audio/ogg; codecs=opus");
    }
    constructor() { this.chunks = []; this.mediaSource = null; this.sourceBuffer = null; this.audio = null; }
    async ensure() {
      if (this.sourceBuffer) return;
      const Source = window.MediaSource || window.ManagedMediaSource;
      this.mediaSource = new Source();
      this.audio = new Audio();
      this.audio.src = URL.createObjectURL(this.mediaSource);
      await new Promise(resolve => this.mediaSource.addEventListener("sourceopen", resolve, { once: true }));
      this.sourceBuffer = this.mediaSource.addSourceBuffer("audio/ogg; codecs=opus");
      this.sourceBuffer.addEventListener("updateend", () => this.pump());
      this.audio.play().catch(() => {});
    }
    async enqueue(bytes) {
      if (!bytes || !bytes.length) return;
      await this.ensure();
      this.chunks.push(bytes.slice());
      this.pump();
    }
    pump() {
      if (!this.sourceBuffer || this.sourceBuffer.updating || !this.chunks.length) return;
      try { this.sourceBuffer.appendBuffer(this.chunks.shift()); } catch (_) {}
    }
    async finish() { this.pump(); }
    playing() { return !!(this.audio && !this.audio.paused && !this.audio.ended && this.audio.currentTime > 0); }
    busy() {
      if (this.chunks.length || (this.sourceBuffer && this.sourceBuffer.updating)) return true;
      const audio = this.audio;
      if (!audio || audio.paused || !audio.buffered.length) return false;
      // 上游 done 只表示生成结束；浏览器缓冲区还有尾音时仍视为正在播放。
      return audio.buffered.end(audio.buffered.length - 1) - audio.currentTime > 0.05;
    }
    async stop() {
      try { if (this.mediaSource && this.mediaSource.readyState === "open") this.mediaSource.endOfStream(); } catch (_) {}
      if (this.audio) { this.audio.pause(); this.audio = null; }
      this.chunks = [];
    }
  }

  function createAudioController({ elements, getSessionId, apiBase, onUplinkError, onUserVoice, setHeroState, setCallBubble, showCallPage }) {
    // 16 kHz、单声道、16 位 PCM：每帧 320 个采样点，即 640 字节 / 20 ms。
    const inputFrameBytes = 640;
    const frameMs = 20;
    let mediaStream = null;
    let recorderContext = null;
    let recorderNode = null;
    let recorderSource = null;
    let recording = false;
    let muted = false;
    let frameTimer = null;
    let frameChunks = [];
    let frameBytes = 0;
    let uplinkSocket = null;
    let uplinkSessionId = "";
    let uplinkFailureReported = false;
    let controlSequence = 0;
    const pendingControls = new Map();
    let player = null;

    function appendInputAudio(bytes) {
      if (!bytes || !bytes.length) return;
      frameChunks.push(bytes.slice());
      frameBytes += bytes.length;
    }
    function readInputAudio(target, count) {
      // 一个浏览器音频回调不一定恰好对应 20 ms；跨缓冲块读写以维持固定上游帧大小。
      let filled = 0;
      while (filled < count && frameChunks.length) {
        const chunk = frameChunks[0];
        const take = Math.min(chunk.length, count - filled);
        target.set(chunk.subarray(0, take), filled);
        if (take < chunk.length) frameChunks[0] = chunk.subarray(take);
        else frameChunks.shift();
        filled += take;
      }
      frameBytes -= filled;
    }
    function clearInputAudio() { frameChunks = []; frameBytes = 0; }

    function settleControl(requestId, error, message) {
      const pending = pendingControls.get(requestId);
      if (!pending) return;
      clearTimeout(pending.timer);
      pendingControls.delete(requestId);
      if (error) pending.reject(error);
      else pending.resolve(message);
    }
    function rejectPendingControls(error) {
      for (const requestId of pendingControls.keys()) settleControl(requestId, error);
    }
    function reportUplinkError(socket, error) {
      if (uplinkFailureReported || (socket && socket.failureReported)) return;
      uplinkFailureReported = true;
      if (socket) socket.failureReported = true;
      if (onUplinkError) onUplinkError(error);
    }
    function handleUplinkMessage(socket, event) {
      if (typeof event.data !== "string") return;
      let message;
      try { message = JSON.parse(event.data); } catch (_) { return; }
      const requestId = String(message.request_id || "");
      if (requestId && pendingControls.has(requestId)) {
        if (message.type === "ack") settleControl(requestId, null, message);
        else if (message.type === "error") {
          settleControl(requestId, new Error(message.message || "音频控制失败"));
        }
        return;
      }
      if (message.type === "error") {
        reportUplinkError(socket, new Error(message.message || "音频上行失败"));
      }
    }
    function connectUplink(sessionId) {
      if (uplinkSocket && uplinkSessionId === sessionId && uplinkSocket.readyState === WebSocket.OPEN) {
        return Promise.resolve();
      }
      if (uplinkSocket) closeUplink();

      const protocol = location.protocol === "https:" ? "wss:" : "ws:";
      const url = protocol + "//" + location.host + apiBase + "/api/audio/ws?session_id=" + encodeURIComponent(sessionId);
      const socket = new WebSocket(url);
      socket.binaryType = "arraybuffer";
      uplinkSocket = socket;
      uplinkSessionId = sessionId;
      uplinkFailureReported = false;

      return new Promise((resolve, reject) => {
        let opened = false;
        let settled = false;
        const settleConnection = (error) => {
          if (settled) return;
          settled = true;
          clearTimeout(connectTimer);
          if (error) reject(error);
          else resolve();
        };
        const connectTimer = setTimeout(() => {
          socket.intentionalClose = true;
          socket.close();
          settleConnection(new Error("音频 WebSocket 连接超时"));
        }, 10000);

        socket.addEventListener("open", () => {
          opened = true;
          settleConnection();
        }, { once: true });
        socket.addEventListener("message", event => handleUplinkMessage(socket, event));
        socket.addEventListener("error", () => {
          if (!opened) settleConnection(new Error("无法建立音频 WebSocket 连接"));
        });
        socket.addEventListener("close", event => {
          const wasCurrentSocket = uplinkSocket === socket;
          if (wasCurrentSocket) {
            uplinkSocket = null;
            uplinkSessionId = "";
            rejectPendingControls(new Error("音频 WebSocket 已关闭"));
          }
          if (!opened) settleConnection(new Error("音频 WebSocket 连接失败（" + event.code + "）"));
          else if (!socket.intentionalClose && getSessionId() === sessionId) {
            reportUplinkError(socket, new Error("音频 WebSocket 已断开（" + event.code + "）"));
          }
        }, { once: true });
      });
    }
    function closeUplink() {
      const socket = uplinkSocket;
      uplinkSocket = null;
      uplinkSessionId = "";
      if (!socket) return;
      socket.intentionalClose = true;
      rejectPendingControls(new Error("音频 WebSocket 已关闭"));
      if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
        socket.close(1000, "client teardown");
      }
    }
    function sendUplinkControl(type, values = {}) {
      const socket = uplinkSocket;
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        return Promise.reject(new Error("音频 WebSocket 尚未连接"));
      }
      const requestId = String(++controlSequence);
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          settleControl(requestId, new Error("音频控制确认超时"));
        }, 10000);
        pendingControls.set(requestId, { resolve, reject, timer });
        try {
          socket.send(JSON.stringify({ type, request_id: requestId, ...values }));
        } catch (error) {
          settleControl(requestId, error);
        }
      });
    }
    function sendFrame(frame) {
      const sessionId = getSessionId();
      if (!sessionId) return;
      const socket = uplinkSocket;
      if (!socket || socket.readyState !== WebSocket.OPEN || uplinkSessionId !== sessionId) {
        reportUplinkError(socket, new Error("音频 WebSocket 尚未连接"));
        return;
      }
      try { socket.send(frame); } catch (error) { reportUplinkError(socket, error); }
    }
    function nextFrame() {
      const frame = new Uint8Array(inputFrameBytes);
      // 缓冲不足时 Uint8Array 剩余部分保持为 0，以固定 20 ms 节奏发送静音补齐帧。
      if (frameBytes > 0) readInputAudio(frame, Math.min(inputFrameBytes, frameBytes));
      sendFrame(frame);
    }
    function startPump() {
      if (frameTimer || !getSessionId()) return;
      nextFrame();
      frameTimer = setInterval(nextFrame, frameMs);
    }
    function stopPump(clear = true) {
      clearInterval(frameTimer);
      frameTimer = null;
      if (clear) clearInputAudio();
    }
    function sendBufferedFrames() {
      while (getSessionId() && frameBytes > 0) {
        // 结束录音时把尾部不足一帧的字节零填充，保持上游 PCM 帧格式固定。
        const frame = new Uint8Array(inputFrameBytes);
        readInputAudio(frame, Math.min(inputFrameBytes, frameBytes));
        sendFrame(frame);
      }
    }
    async function drainAudio() {
      stopPump(false);
      sendBufferedFrames();
      // 同一 WebSocket 上的 flush ACK 是屏障，确认前面的二进制帧已转发后再关闭会话。
      if (getSessionId()) await sendUplinkControl("flush");
    }
    async function drainAndCommit() {
      stopPump(false);
      sendBufferedFrames();
      if (getSessionId()) await sendUplinkControl("audio_commit");
    }
    async function setUplinkMuted(nextMuted) {
      if (nextMuted) {
        stopPump();
      }
      if (!getSessionId()) return;
      await sendUplinkControl("mute", { muted: nextMuted });
      if (!nextMuted) startPump();
    }
    function updateMicUi() {
      elements.recordBtn.classList.toggle("mic-muted", muted);
      elements.recordBtn.classList.toggle("mic-on", !muted);
      elements.recordBtn.setAttribute("aria-label", muted ? "开启麦克风" : "关闭麦克风");
      elements.recordBtn.title = muted ? "开启麦克风" : "关闭麦克风";
    }
    function setMutedState(nextMuted) {
      muted = !!nextMuted;
      clearInputAudio();
      updateMicUi();
      return muted;
    }
    async function startRecording() {
      if (recording || !getSessionId()) return;
      clearInputAudio();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (!getSessionId()) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      mediaStream = stream;
      recorderContext = new AudioContext();
      recorderSource = recorderContext.createMediaStreamSource(mediaStream);
      recorderNode = recorderContext.createScriptProcessor(1024, 1, 1);
      recorderNode.onaudioprocess = event => {
        if (!recording || muted) return;
        const input = event.inputBuffer.getChannelData(0);
        let peak = 0;
        for (let i = 0; i < input.length; i++) peak = Math.max(peak, Math.abs(input[i]));
        const meter = Math.min(100, Math.round(peak * 140)) + "%";
        elements.meterFill2.style.width = meter;
        if (peak > 0.02) onUserVoice();
        appendInputAudio(downsampleToPcm16(input, recorderContext.sampleRate));
      };
      recorderSource.connect(recorderNode);
      // ScriptProcessor 接到 destination 以持续触发音频回调；麦克风输入本身不被连到扬声器。
      recorderNode.connect(recorderContext.destination);
      recording = true;
      muted = false;
      startPump();
      updateMicUi();
      elements.recordBtn.disabled = false;
      elements.forceCommitBtn.disabled = false;
      setHeroState("正在听…", "listening");
      setCallBubble("正在听…");
      elements.recordHint.textContent = "全双工通话中，主动回复已开启，面试官将自主引导面试。";
      showCallPage();
    }
    async function stopRecording(commit) {
      recording = false;
      elements.meterFill2.style.width = "0%";
      if (recorderNode) recorderNode.disconnect();
      if (recorderSource) recorderSource.disconnect();
      if (mediaStream) mediaStream.getTracks().forEach(track => track.stop());
      if (recorderContext) await recorderContext.close().catch(() => {});
      recorderNode = recorderSource = mediaStream = recorderContext = null;
      if (commit) await drainAndCommit();
      else stopPump();
      updateMicUi();
    }
    async function startPlayback() {
      if (player) player.stop().catch(() => {});
      player = MediaSourcePlayer.supported() ? new MediaSourcePlayer() : new BufferedPlayer();
    }
    async function enqueuePlayback(bytes) {
      if (player) await player.enqueue(bytes);
    }
    async function finishPlayback() {
      if (player && player.finish) await player.finish();
    }
    async function stopPlayback() {
      const previous = player;
      player = null;
      if (previous) await previous.stop();
    }
    function isPlayerBusy() { return !!(player && player.busy()); }
    function isPlayerPlaying() { return !!(player && player.playing()); }

    return {
      startRecording, stopRecording, connectUplink, closeUplink, setUplinkMuted, setMutedState,
      isRecording: () => recording,
      isMuted: () => muted,
      toggleMuted: () => setMutedState(!muted),
      updateMicUi, startPump, drainAudio, drainAndCommit,
      startPlayback, enqueuePlayback, finishPlayback, stopPlayback, isPlayerBusy, isPlayerPlaying,
    };
  }

  window.InterviewAudio = { bytesToBase64, base64ToBytes, downsampleToPcm16, create: createAudioController };
})();
