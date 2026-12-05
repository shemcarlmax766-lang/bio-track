/* BioTrack QR scanner.
 *
 * Uses the browser BarcodeDetector API when available, and always keeps a
 * manual code entry path so the page still works on browsers without it
 * (notably iOS Safari) or when camera permission is refused.
 */
(function () {
  "use strict";

  var stage = document.querySelector("[data-scan-stage]");
  if (!stage) { return; }

  var video = stage.querySelector("[data-scan-video]");
  var idle = stage.querySelector("[data-scan-idle]");
  var reticle = stage.querySelector("[data-scan-reticle]");
  var startBtn = document.querySelector("[data-scan-start]");
  var stopBtn = document.querySelector("[data-scan-stop]");
  var status = document.querySelector("[data-scan-status]");
  var manual = document.querySelector("[data-scan-manual]");
  var codeInput = document.getElementById("scan-code");

  var stream = null;
  var detector = null;
  var rafId = null;
  var stopping = false;

  function setStatus(text, kind) {
    status.textContent = text || "";
    status.className = "scan-status" + (kind ? " " + kind : "");
  }

  function resolve(code) {
    if (!code) { return; }
    setStatus("Looking up “" + code + "”…");
    var url = "/api/scan/resolve?code=" + encodeURIComponent(code);
    fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (response) {
        return response.json().then(function (body) {
          return { ok: response.ok, body: body };
        });
      })
      .then(function (result) {
        if (!result.ok || !result.body.ok) {
          throw new Error(result.body.error || "That code could not be resolved.");
        }
        setStatus("Found " + result.body.name + " — opening the record…", "ok");
        window.location.assign(result.body.url);
      })
      .catch(function (error) {
        setStatus(error.message || "Lookup failed.", "error");
        stopCamera();
      });
  }

  function stopCamera() {
    stopping = true;
    if (rafId) { window.cancelAnimationFrame(rafId); rafId = null; }
    if (stream) {
      stream.getTracks().forEach(function (track) { track.stop(); });
      stream = null;
    }
    video.hidden = true;
    reticle.hidden = true;
    idle.hidden = false;
    startBtn.hidden = false;
    stopBtn.hidden = true;
    stopping = false;
  }

  function scanLoop() {
    if (!detector || !video || stopping) { return; }
    detector.detect(video)
      .then(function (codes) {
        if (codes && codes.length) {
          var value = codes[0].rawValue || "";
          if (value) {
            setStatus("QR code detected — checking equipment…");
            stopCamera();
            resolve(value);
            return;
          }
        }
        rafId = window.requestAnimationFrame(scanLoop);
      })
      .catch(function () {
        rafId = window.requestAnimationFrame(scanLoop);
      });
  }

  function startCamera() {
    if (!("BarcodeDetector" in window)) {
      setStatus("This browser cannot scan with the camera. Type the asset number below " +
        "instead, or use the phone's camera app to open the QR link.", "error");
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus("Camera access is unavailable on this connection. Use the code field below.",
        "error");
      return;
    }
    setStatus("Requesting camera…");
    navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: "environment" } }, audio: false
    })
      .then(function (mediaStream) {
        stream = mediaStream;
        video.srcObject = mediaStream;
        video.hidden = false;
        idle.hidden = true;
        reticle.hidden = false;
        startBtn.hidden = true;
        stopBtn.hidden = false;
        return video.play();
      })
      .then(function () {
        detector = new window.BarcodeDetector({ formats: ["qr_code"] });
        setStatus("Point the camera at a BioTrack QR label.");
        scanLoop();
      })
      .catch(function (error) {
        setStatus("Camera could not start (" + error.message + "). Use the code field below.",
          "error");
        stopCamera();
      });
  }

  if (startBtn) { startBtn.addEventListener("click", startCamera); }
  if (stopBtn) { stopBtn.addEventListener("click", stopCamera); }

  if (manual) {
    manual.addEventListener("submit", function (event) {
      event.preventDefault();
      resolve((codeInput.value || "").trim());
    });
  }

  window.addEventListener("pagehide", function () {
    if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); }
  });
})();
