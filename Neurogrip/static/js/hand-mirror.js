const scriptElement = document.currentScript || document.querySelector('script[src*="hand-mirror.js"]');
const modelUrl = scriptElement?.dataset.modelUrl || "/static/models/hand_landmarker.task";
const video = document.getElementById("mirror-video");
const canvas = document.getElementById("mirror-overlay");
const ctx = canvas.getContext("2d");
const startButton = document.getElementById("mirror-start");
const stopButton = document.getElementById("mirror-stop");
const statusBadge = document.getElementById("mirror-status");
const message = document.getElementById("mirror-message");
const placeholder = document.getElementById("mirror-placeholder");
const detection = document.getElementById("mirror-detection");
const fpsOutput = document.getElementById("mirror-fps");

const assistUrl = scriptElement?.dataset.assistUrl || "";
const canAssist = scriptElement?.dataset.canAssist === "true";

// Automatic motor control after camera and MediaPipe initialize.
const ASSIST_SEND_INTERVAL_MS = 100;

let lastAssistSend = 0;
let assistPumpRunning = false;
let pendingBends = null;
let motorFeedActive = false;
let assistStopSent = false;
let handLostSince = 0;
let handWasDetected = false;

const connections = [
  [0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],
  [5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],
  [13,17],[17,18],[18,19],[19,20],[0,17]
];

const fingerJoints = {
  Thumb: [2,3,4],
  Index: [5,6,7],
  Middle: [9,10,11],
  Ring: [13,14,15],
  Little: [17,18,19]
};

let stream = null;
let landmarker = null;
let animationId = null;
let lastFrameTime = 0;
let frameCounter = 0;
let fpsStart = 0;

function setStatus(text, kind = "secondary") {
  statusBadge.textContent = text;
  statusBadge.className = `badge text-bg-${kind}`;
}

function angleAt(a, b, c) {
  const ba = [a.x-b.x, a.y-b.y, a.z-b.z];
  const bc = [c.x-b.x, c.y-b.y, c.z-b.z];

  const dot = ba.reduce((sum, v, i) => sum + v*bc[i], 0);
  const magA = Math.hypot(...ba);
  const magC = Math.hypot(...bc);

  if (!magA || !magC) return 0;

  const cosine = Math.max(-1, Math.min(1, dot/(magA*magC)));

  return Math.acos(cosine) * 180 / Math.PI;
}

function fingerBends(points) {
  const result = {};

  for (const [name, indices] of Object.entries(fingerJoints)) {
    result[name] = Math.max(0, Math.min(180, 180-angleAt(
      points[indices[0]],
      points[indices[1]],
      points[indices[2]]
    )));
  }

  return result;
}

function updateReadings(bends) {
  for (const [name, value] of Object.entries(bends)) {
    const row = document.querySelector(
      `.mirror-finger[data-finger="${name}"]`
    );

    if (!row) continue;

    row.querySelector("strong").textContent =
      `${Math.round(value)}°`;

    row.querySelector(".progress-bar").style.width =
      `${Math.max(0, Math.min(100, value/180*100))}%`;
  }

  maybeSendMirrorAssist(bends);
}

function csrfToken() {
  return document.querySelector(
    'input[name="csrfmiddlewaretoken"]'
  )?.value ||
    document.cookie.split(";")
      .map(v => v.trim())
      .find(v => v.startsWith("csrftoken="))
      ?.split("=")
      .slice(1)
      .join("=") || "";
}

function stopMirrorAssist(reason) {
  // Pause motor feed locally.
  // Do not activate hardware emergency stop.
  motorFeedActive = false;
  assistStopSent = true;
  pendingBends = null;

  message.textContent =
    `Motor feed paused (${reason}). Hardware emergency-stop state unchanged.`;
}

function maybeSendMirrorAssist(bends) {
  if (!canAssist || !motorFeedActive || !assistUrl) return;

  pendingBends = {...bends};

  if (!assistPumpRunning) {
    void runAssistPump();
  }
}

async function runAssistPump() {
  if (assistPumpRunning) return;

  assistPumpRunning = true;

  try {
    while (pendingBends && canAssist && motorFeedActive) {

      const waitMs = Math.max(
        0,
        ASSIST_SEND_INTERVAL_MS - (Date.now() - lastAssistSend)
      );

      if (waitMs) {
        await new Promise(resolve => setTimeout(resolve, waitMs));
      }

      if (!pendingBends || !motorFeedActive) break;

      const bends = pendingBends;
      pendingBends = null;

      lastAssistSend = Date.now();

      try {
        const response = await fetch(assistUrl, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken()
          },
          body: JSON.stringify({
            enabled: true,
            bends
          })
        });

        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || `HTTP ${response.status}`);
        }

        if (data.status !== "throttled") {
          message.textContent =
            "Automatic mirror control active: targets sent through Command Manager.";
        }

      } catch (error) {
        pendingBends = null;

        message.textContent =
          `Motor command failed: ${error.message}`;

        stopMirrorAssist("motor command error");
        break;
      }
    }

  } finally {
    assistPumpRunning = false;

    if (pendingBends && motorFeedActive) {
      void runAssistPump();
    }
  }
}

function clearReadings() {
  document.querySelectorAll(".mirror-finger").forEach(row => {
    row.querySelector("strong").textContent = "—°";
    row.querySelector(".progress-bar").style.width = "0%";
  });
}

function drawLandmarks(points) {
  const width = video.videoWidth;
  const height = video.videoHeight;

  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }

  ctx.clearRect(0, 0, width, height);

  const xy = points.map(p => ({
    x: (1-p.x)*width,
    y: p.y*height
  }));

  ctx.lineWidth = Math.max(2, width/500);
  ctx.strokeStyle = "#20e58a";
  ctx.fillStyle = "#ffb547";

  for (const [a,b] of connections) {
    ctx.beginPath();
    ctx.moveTo(xy[a].x, xy[a].y);
    ctx.lineTo(xy[b].x, xy[b].y);
    ctx.stroke();
  }

  for (const p of xy) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, Math.max(3,width/240), 0, Math.PI*2);
    ctx.fill();
  }
}

async function createLandmarker() {
  const visionModule = await import(
    "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs"
  );

  const vision = await visionModule.FilesetResolver.forVisionTasks(
    "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm"
  );

  const options = {
    baseOptions: {
      modelAssetPath: modelUrl,
      delegate: "GPU"
    },
    runningMode: "VIDEO",
    numHands: 1,
    minHandDetectionConfidence: 0.5,
    minHandPresenceConfidence: 0.5,
    minTrackingConfidence: 0.5
  };

  try {
    return await visionModule.HandLandmarker.createFromOptions(
      vision,
      options
    );

  } catch (gpuError) {
    options.baseOptions.delegate = "CPU";

    return await visionModule.HandLandmarker.createFromOptions(
      vision,
      options
    );
  }
}

function renderLoop(now) {
  if (!stream || !landmarker) return;

  if (video.readyState >= 2 && video.currentTime !== lastFrameTime) {

    lastFrameTime = video.currentTime;

    const result = landmarker.detectForVideo(video, now);

    if (result.landmarks?.length) {

      const points = result.landmarks[0];

      drawLandmarks(points);

      handLostSince = 0;
      handWasDetected = true;

      updateReadings(fingerBends(points));

      detection.textContent = "Detected";
      detection.className = "text-success";

    } else {

      ctx.clearRect(0,0,canvas.width,canvas.height);

      clearReadings();

      detection.textContent = "No hand";
      detection.className = "text-warning";

      
    }

    frameCounter++;

    if (!fpsStart) fpsStart = now;

    if (now-fpsStart >= 1000) {
      fpsOutput.textContent =
        `${Math.round(frameCounter*1000/(now-fpsStart))}`;

      fpsStart = now;
      frameCounter = 0;
    }
  }

  animationId = requestAnimationFrame(renderLoop);
}

async function startCamera() {
  startButton.disabled = true;

  message.textContent = "Requesting webcam permission…";

  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        facingMode: "user",
        width: {ideal: 1280},
        height: {ideal: 720}
      }
    });

    video.srcObject = stream;

    await video.play();

    placeholder.hidden = true;

    message.textContent =
      "Camera started. Loading hand-tracking model…";

    landmarker = await createLandmarker();

    assistStopSent = false;
    pendingBends = null;
    lastAssistSend = 0;
    handLostSince = 0;
    handWasDetected = false;

   motorFeedActive = Boolean(canAssist && assistUrl);

    setStatus("Camera + tracking active", "success");

    message.textContent = canAssist
      ? (
          motorFeedActive
            ? "Camera ready. Automatic motor control is armed; show one hand to begin."
            : "Hand tracking active, but motor control is unavailable. Check clinician permission and API URLs."
        )
      : "Hand tracking is active in visual-only mode. Therapist/admin access is required for motor control.";

    detection.textContent = "Searching…";

    stopButton.disabled = false;

    animationId = requestAnimationFrame(renderLoop);

  } catch (error) {

    stopCamera();

    setStatus("Camera unavailable", "danger");

    message.textContent =
      `Could not start mirror: ${error.message}. Check browser camera permission and internet access for MediaPipe.`;

    startButton.disabled = false;
  }
}

function stopCamera() {
  void stopMirrorAssist("camera stopped");

  pendingBends = null;
  motorFeedActive = false;

  handLostSince = 0;
  handWasDetected = false;

  if (animationId) {
    cancelAnimationFrame(animationId);
  }

  animationId = null;

  if (stream) {
    stream.getTracks().forEach(track => track.stop());
  }

  stream = null;

  video.pause();
  video.srcObject = null;

  if (landmarker) {
    landmarker.close();
  }

  landmarker = null;

  ctx.clearRect(0, 0, canvas.width, canvas.height);

  placeholder.hidden = false;

  clearReadings();

  detection.textContent = "Not started";
  fpsOutput.textContent = "—";

  setStatus("Camera stopped", "secondary");

  message.textContent = "Camera and hand tracking are off.";

  startButton.disabled = false;
  stopButton.disabled = true;
}

startButton.addEventListener("click", startCamera);

stopButton.addEventListener("click", stopCamera);

window.addEventListener("beforeunload", () => {
  stopMirrorAssist("page closed");

  if (stream) {
    stream.getTracks().forEach(track => track.stop());
  }
});