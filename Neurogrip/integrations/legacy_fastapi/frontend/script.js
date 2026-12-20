// ==========================================
// REHABFLEX - FRONTEND CONTROLLER
// ML + Ollama + Virtual Servos + Django Command Manager
// ==========================================

const DEFAULT_API = "http://127.0.0.1:8000";
const $ = id => document.getElementById(id);

// Manual controls require an explicit clinician acknowledgement. An ML
// review-required result always locks movement; it never unlocks hardware.
let manualServoUnlocked = false;
let clinicianReviewRequired = false;

let historyItems = [];

try {
    historyItems = JSON.parse(
        localStorage.getItem("rehabflexDemoHistory") || "[]"
    );
} catch {
    historyItems = [];
}

const apiBase = () =>
    (localStorage.getItem("rehabflexApiBase") || DEFAULT_API)
        .replace(/\/+$/, "");

function toast(message) {
    const el = $("toast");
    if (!el) {
        console.log(message);
        return;
    }

    el.textContent = message;
    el.classList.add("show");

    clearTimeout(toast.timer);

    toast.timer = setTimeout(() => {
        el.classList.remove("show");
    }, 3200);
}

function nav(page) {

    if (page === "servo" && !manualServoUnlocked) {
    toast("Manual controls are locked.");
    return;
}

    document.querySelectorAll(".page").forEach(element => {
        element.classList.toggle(
            "active",
            element.id === "page-" + page
        );
    });

    document.querySelectorAll(".nav button").forEach(button => {
        button.classList.toggle(
            "active",
            button.dataset.page === page
        );
    });

    const button = document.querySelector(
        '.nav button[data-page="' + page + '"]'
    );

    if ($("pageName")) {
        $("pageName").textContent = button
            ? button.innerText.replace(/[▦＋✦↗◉⚙☷]/g, "").trim()
            : "Overview";
    }
}

// ==========================================
// CLINICIAN REVIEW MODE
// ==========================================

function setClinicianReviewMode(prediction) {
    clinicianReviewRequired = prediction === "Clinician_Review_Required";
    const unlock = $("manualServoUnlock");
    if (clinicianReviewRequired) {
        manualServoUnlocked = false;
        if (unlock) {
            unlock.checked = false;
            unlock.disabled = true;
        }
    } else if (unlock) {
        unlock.disabled = false;
    }

    const servoNav = document.querySelector('.nav button[data-page="servo"]');
    const servoPage = $("page-servo");
    const exerciseController = $("exerciseController");
    if (servoNav) servoNav.hidden = false;
    if (servoPage) servoPage.hidden = false;
    if (exerciseController) {
        exerciseController.style.display = clinicianReviewRequired ? "none" : "";
    }
}

$("manualServoUnlock")?.addEventListener("change", event => {
    manualServoUnlocked = Boolean(event.target.checked) && !clinicianReviewRequired;
    if (clinicianReviewRequired && event.target.checked) event.target.checked = false;
    toast(manualServoUnlocked
        ? "Manual demo controls unlocked for this clinician session."
        : "Manual demo controls locked.");
});

document.querySelectorAll(".nav button").forEach(button => {
    button.addEventListener("click", () => {
        nav(button.dataset.page);
    });
});

document.querySelectorAll("[data-go]").forEach(button => {
    button.addEventListener("click", () => {
        nav(button.dataset.go);
    });
});

async function checkApi() {
    try {
        const response = await fetch(apiBase() + "/health");

        if (!response.ok) {
            throw new Error("HTTP " + response.status);
        }

        const data = await response.json();

        if ($("apiStatus")) {
            $("apiStatus").textContent =
                data.model_loaded ? "API connected" : "API online";

            $("apiStatus").style.background = "#f0fdf4";
            $("apiStatus").style.color = "#166534";
        }

        if ($("modelState")) {
            $("modelState").textContent =
                data.model_loaded ? "Loaded" : "Unknown";
        }
    } catch (error) {
        if ($("apiStatus")) {
            $("apiStatus").textContent = "API offline";
            $("apiStatus").style.background = "#fef2f2";
            $("apiStatus").style.color = "#991b1b";
        }

        if ($("modelState")) {
            $("modelState").textContent = "Offline";
        }

        console.error("API health check failed:", error);
    }
}

function safe(value) {
    return String(value).replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function displayValue(value, suffix = "") {
    return value === undefined || value === null || value === ""
        ? "Not recorded"
        : `${safe(value)}${suffix}`;
}

const featureLabels = {
    flexion_score_0_4: "Finger flexion (0–4)",
    extension_score_0_4: "Finger extension (0–4)",
    thumb_opposition_score_0_4: "Thumb opposition (0–4)",
    abduction_score_0_4: "Finger abduction (0–4)",
    adduction_score_0_4: "Finger adduction (0–4)",
    movement_control_score_0_4: "Movement control (0–4)",
    active_rom_degrees_demo_only: "Active ROM (degrees)",
    pain_score_0_10_demo_only: "Pain score (0–10)",
    fatigue_score_0_10_demo_only: "Fatigue score (0–10)",
    clinician_clearance_demo_flag: "Clinician clearance demo flag",
    contraindication_demo_flag: "Contraindication demo flag"
};

function renderBarChart(containerId, entries, suffix = "") {
    const container = $(containerId);
    if (!container) return;
    if (!entries.length) {
        container.innerHTML = '<div class="empty">No saved data to chart yet.</div>';
        return;
    }
    const maxValue = Math.max(1, ...entries.map(item => Number(item.value) || 0));
    container.innerHTML = entries.map(item => {
        const value = Number(item.value);
        const width = Math.max(0, Math.min(100, ((Number.isFinite(value) ? value : 0) / maxValue) * 100));
        return `<div class="chart-row">
            <div class="chart-label" title="${safe(item.label)}">${safe(item.label)}</div>
            <div class="chart-track"><div class="chart-fill" style="width:${width}%"></div></div>
            <b class="chart-value">${Number.isFinite(value) ? safe(value) : "—"}${suffix}</b>
        </div>`;
    }).join("");
}

function renderAnalytics() {
    const latest = historyItems.slice(0, 10).reverse();
    const trendEntries = key => latest
        .filter(item => {
            const value = item.inputs?.[key] ?? item[key === "active_rom_degrees_demo_only" ? "rom" : key];
            return value !== undefined && value !== null && value !== "" && Number.isFinite(Number(value));
        })
        .map(item => ({
            label: `#${historyItems.indexOf(item) + 1}`,
            value: Number(item.inputs?.[key] ?? item[key === "active_rom_degrees_demo_only" ? "rom" : key])
        }));

    renderBarChart("romChart", trendEntries("active_rom_degrees_demo_only"), "°");
    renderBarChart("painChart", trendEntries("pain_score_0_10_demo_only"), "/10");
    renderBarChart("fatigueChart", trendEntries("fatigue_score_0_10_demo_only"), "/10");

    const counts = {};
    historyItems.forEach(item => {
        const category = item.prediction || "Unknown";
        counts[category] = (counts[category] || 0) + 1;
    });
    renderBarChart("predictionChart", Object.entries(counts)
        .sort((a, b) => b[1] - a[1])
        .map(([label, value]) => ({ label: label.replaceAll("_", " "), value })));

    if ($("recordCount")) $("recordCount").textContent = historyItems.length;
    if ($("categoryCount")) $("categoryCount").textContent = new Set(historyItems.map(item => item.prediction).filter(Boolean)).size;
    if ($("fullRecordCount")) $("fullRecordCount").textContent = historyItems.filter(item => item.inputs && Object.keys(featureLabels).every(key => item.inputs[key] !== undefined)).length;
}

function showRecordDetails(index) {
    const item = historyItems[index];
    const panel = $("recordDetails");
    if (!item || !panel) return;

    const inputs = item.inputs || {};
    const inputRows = Object.entries(featureLabels).map(([key, label]) => `
        <div class="detail-item"><span>${safe(label)}</span><b>${displayValue(inputs[key])}</b></div>
    `).join("");

    const probabilityEntries = Object.entries(item.probabilities || {}).sort((a, b) => Number(b[1]) - Number(a[1]));
    const probabilityRows = probabilityEntries.length
        ? probabilityEntries.map(([label, value]) => `
            <div class="detail-item"><span>${safe(label.replaceAll("_", " "))}</span><b>${(Number(value) * 100).toFixed(1)}%</b></div>
        `).join("")
        : '<p class="sub">Probabilities were not saved for this older record.</p>';

    panel.innerHTML = `
        <div class="details-heading">
            <div><div class="eyebrow">SAVED ASSESSMENT</div><h2>Record details</h2><p class="sub">${safe(item.time || "Time not recorded")}</p></div>
            <button class="btn secondary" type="button" id="closeRecordDetails">Close</button>
        </div>
        <div class="notice">Demo/synthetic assessment only. This record is not a clinical diagnosis or treatment recommendation.</div>
        <div class="detail-item"><span>Predicted category</span><b>${safe(item.prediction || "Not recorded")}</b></div>
        <h3 class="detail-section-title">All 11 input features</h3><div class="details-grid">${inputRows}</div>
        <h3 class="detail-section-title">Model class scores</h3><div class="details-grid">${probabilityRows}</div>
        <h3 class="detail-section-title">Model warning</h3><p>${safe(item.clinicalWarning || "Not saved in this record.")}</p>
    `;
    panel.hidden = false;
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
    $("closeRecordDetails")?.addEventListener("click", () => {
        panel.hidden = true;
        panel.innerHTML = "";
    });
}

function renderHistory() {
    if ($("count")) $("count").textContent = historyItems.length;

    const searchValue = ($("recordSearch")?.value || "").trim().toLowerCase();
    const predictionFilter = $("predictionFilter")?.value || "";
    const filteredItems = historyItems.filter(item => {
        const matchesSearch = `${item.time || ""} ${item.prediction || ""}`.toLowerCase().includes(searchValue);
        return matchesSearch && (!predictionFilter || item.prediction === predictionFilter);
    });

    if ($("historyRows")) {
        $("historyRows").innerHTML = filteredItems.length
            ? filteredItems.map(item => {
                const index = historyItems.indexOf(item);
                const inputs = item.inputs || {};
                const rom = inputs.active_rom_degrees_demo_only ?? item.rom;
                const pain = inputs.pain_score_0_10_demo_only ?? item.pain;
                const fatigue = inputs.fatigue_score_0_10_demo_only;
                return `<tr>
                    <td>${safe(item.time || "Not recorded")}</td>
                    <td>${safe((item.prediction || "Unknown").replaceAll("_", " "))}</td>
                    <td>ROM: ${displayValue(rom, "°")} · Pain: ${displayValue(pain, "/10")} · Fatigue: ${displayValue(fatigue, "/10")}</td>
                    <td><button class="btn secondary record-view" type="button" data-record-index="${index}">View details</button></td>
                </tr>`;
            }).join("")
            : '<tr><td colspan="4">No matching assessments found.</td></tr>';
    }

    const filter = $("predictionFilter");
    if (filter) {
        const selected = filter.value;
        const categories = [...new Set(historyItems.map(item => item.prediction).filter(Boolean))];
        filter.innerHTML = '<option value="">All categories</option>' +
            categories.map(category => `<option value="${safe(category)}">${safe(category.replaceAll("_", " "))}</option>`).join("");
        filter.value = categories.includes(selected) ? selected : "";
    }
    renderAnalytics();
}
// ==========================================
// EXERCISE PLANS
// These angles are illustrative demo values.
// ==========================================

const exercisePlans = {
    Finger_Flexion_Extension: {
        title: "Finger Flexion–Extension",
        steps: [
            {
                name: "Open hand",
                angles: [10, 10, 10, 10, 10]
            },
            {
                name: "Bending fingers",
                angles: [20, 45, 50, 45, 40]
            },
            {
                name: "Hold position",
                angles: [20, 45, 50, 45, 40]
            },
            {
                name: "Straightening fingers",
                angles: [10, 10, 10, 10, 10]
            }
        ]
    },

    Finger_Abduction_Adduction: {
        title: "Finger Abduction–Adduction",
        steps: [
            {
                name: "Starting position",
                angles: [10, 10, 10, 10, 10]
            },
            {
                name: "Spreading fingers",
                angles: [10, 25, 35, 25, 20]
            },
            {
                name: "Returning fingers",
                angles: [10, 10, 10, 10, 10]
            }
        ]
    },

    Thumb_Opposition: {
        title: "Thumb Opposition",
        steps: [
            {
                name: "Starting position",
                angles: [10, 10, 10, 10, 10]
            },
            {
                name: "Moving thumb",
                angles: [55, 10, 10, 10, 10]
            },
            {
                name: "Returning thumb",
                angles: [10, 10, 10, 10, 10]
            }
        ]
    },

    Gentle_Hand_Control_Practice: {
        title: "Gentle Hand Control",
        steps: [
            {
                name: "Starting position",
                angles: [10, 10, 10, 10, 10]
            },
            {
                name: "Small movement",
                angles: [18, 22, 22, 20, 18]
            },
            {
                name: "Returning to start",
                angles: [10, 10, 10, 10, 10]
            }
        ]
    }
};

// ==========================================
// ESP32 COMMUNICATION
// ==========================================

// Django Command Manager and reference firmware accept the 0-180 degree
// prototype command range. This demo mapping is illustrative, not clinical.
function mapDemoAngle(angle) {
    const bounded = Math.max(0, Math.min(90, Number(angle)));
    return Math.round(bounded * 2);
}

function djangoCsrfToken() {
    return document.cookie.split(";").map(v => v.trim())
        .find(v => v.startsWith("csrftoken="))?.split("=").slice(1).join("=") || "";
}

async function sendServoCommands(angles) {
    if (!Array.isArray(angles) || angles.length !== 5) {
        throw new Error("Expected five servo angles.");
    }
    if (exercisePaused || !exerciseRunning) return;

    const movementSpeed = 80;
    const commands = angles.map((value, index) => ({
        servo_id: index + 1,
        angle: mapDemoAngle(value),
        speed: movementSpeed
    }));

    // The legacy UI no longer talks to ESP8266/FastAPI directly. It must be
    // hosted on the authenticated Django origin and use Django's sole gateway.
    const response = await fetch("/api/hardware/servos/", {
        method: "POST",
        credentials: "same-origin",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": djangoCsrfToken()
        },
        body: JSON.stringify({commands})
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error || `Django Command Manager rejected movement (HTTP ${response.status}).`);
    }
    console.log("Coordinated servo batch accepted by Django Command Manager", data);
}

// ==========================================
// ASSESSMENT RESULTS
// ==========================================

function showResult(data) {
    if ($("inlineResult")) {
        $("inlineResult").classList.add("show");
    }

    if ($("inlinePrediction")) {
        $("inlinePrediction").textContent = data.prediction;
    }

    if ($("inlineWarning")) {
        $("inlineWarning").textContent =
            data.clinical_warning || "Demo output only.";
    }

    if ($("resultsEmpty")) {
        $("resultsEmpty").style.display = "none";
    }

    if ($("resultsBody")) {
        $("resultsBody").style.display = "block";
    }

    if ($("resultPrediction")) {
        $("resultPrediction").textContent = data.prediction;
    }

    if ($("resultTime")) {
        $("resultTime").textContent =
            "Received " + new Date().toLocaleString();
    }

    if ($("resultWarning")) {
        $("resultWarning").textContent =
            data.clinical_warning || "Demo output only.";
    }

    const box = $("probabilities");

    if (box) {
        box.innerHTML = "";

        const entries = Object.entries(
            data.class_probabilities || {}
        ).sort((a, b) => b[1] - a[1]);

        if (!entries.length) {
            box.innerHTML =
                '<div class="empty">No class probabilities returned.</div>';
        } else {
            entries.forEach(([label, value]) => {
                const percentage = Math.max(
                    0,
                    Math.min(100, Number(value) * 100)
                );

                const row = document.createElement("div");
                row.className = "prob";

                row.innerHTML = `
                    <span>${safe(label.replaceAll("_", " "))}</span>
                    <div class="track">
                        <div class="fill"
                             style="width:${percentage}%"></div>
                    </div>
                    <b>${percentage.toFixed(1)}%</b>
                `;

                box.appendChild(row);
            });
        }
    }

    // Load the exercise plan after the prediction.
selectExercise(data.prediction);

// Lock or unlock manual controls based on model output.
setClinicianReviewMode(data.prediction);

if (data.prediction === "Clinician_Review_Required") {
    nav("servo");
} else {
    nav("results");
}
}

// ==========================================
// ASSESSMENT FORM
// ==========================================

if ($("assessmentForm")) {
    $("assessmentForm").addEventListener("submit", async event => {
        event.preventDefault();

        const button = $("submitBtn");

        if (button) {
            button.disabled = true;
            button.textContent = "Running prediction…";
        }

        if ($("formMessage")) {
            $("formMessage").textContent =
                "Sending demo inputs to the local ML API…";
        }

        try {
            const payload = {};

            for (
                const [key, value]
                of new FormData(event.currentTarget).entries()
            ) {
                payload[key] = Number(value);
            }

            const response = await fetch(apiBase() + "/predict", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(payload)
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || "HTTP " + response.status);
            }

            showResult(data);

            const recordedAt = new Date();

            historyItems.unshift({
                id: (window.crypto && crypto.randomUUID)
                    ? crypto.randomUUID()
                    : `${recordedAt.getTime()}-${Math.random().toString(16).slice(2)}`,
                time: recordedAt.toLocaleString(),
                timestamp: recordedAt.toISOString(),
                prediction: data.prediction,
                inputs: { ...payload },
                probabilities: data.class_probabilities || {},
                clinicalWarning: data.clinical_warning || "Demo output only.",
                // Keep these fields for compatibility with older dashboard features.
                rom: payload.active_rom_degrees_demo_only,
                pain: payload.pain_score_0_10_demo_only
            });

            historyItems = historyItems.slice(0, 100);

            localStorage.setItem(
                "rehabflexDemoHistory",
                JSON.stringify(historyItems)
            );

            renderHistory();

            if ($("formMessage")) {
                $("formMessage").textContent =
                    "Demo prediction received successfully.";
            }

            toast("Prediction received from ML API.");

        } catch (error) {
            console.error("Prediction error:", error);

            if ($("formMessage")) {
                $("formMessage").textContent =
                    "Prediction failed: " + error.message;
            }

            toast("API request failed.");

        } finally {
            if (button) {
                button.disabled = false;
                button.textContent = "Run demo prediction";
            }
        }
    });
}

if ($("assessmentForm")) {
    $("assessmentForm").addEventListener("reset", () => {
        if ($("inlineResult")) {
            $("inlineResult").classList.remove("show");
        }

        if ($("formMessage")) {
            $("formMessage").textContent = "";
        }
    });
}

$("recordSearch")?.addEventListener("input", renderHistory);
$("predictionFilter")?.addEventListener("change", renderHistory);
$("historyRows")?.addEventListener("click", event => {
    const button = event.target.closest("[data-record-index]");
    if (button) showRecordDetails(Number(button.dataset.recordIndex));
});

if ($("clearHistory")) {
    $("clearHistory").addEventListener("click", () => {
        if (confirm("Clear demo assessment history from this browser?")) {
            historyItems = [];

            localStorage.setItem(
                "rehabflexDemoHistory",
                JSON.stringify([])
            );

            renderHistory();
            toast("Demo history cleared.");
        }
    });
}

// ==========================================
// SETTINGS
// ==========================================

if ($("settingsForm")) {
    $("settingsForm").addEventListener("submit", async event => {
        event.preventDefault();

        localStorage.setItem(
            "rehabflexApiBase",
            $("apiUrl").value.trim().replace(/\/+$/, "")
        );

        await checkApi();

        toast("API URL saved and tested.");
    });
}

if ($("testApi")) {
    $("testApi").addEventListener("click", checkApi);
}

if ($("apiUrl")) {
    $("apiUrl").value = apiBase();
}

// ==========================================
// OLLAMA CHAT
// ==========================================

if ($("chatForm")) {
    $("chatForm").addEventListener("submit", async event => {
        event.preventDefault();

        const input = $("chatInput");
        const chat = $("chat");
        const button = event.currentTarget.querySelector("button");
        const value = input.value.trim();

        if (!value) return;

        const addMessage = (message, who = "") => {
            const element = document.createElement("div");

            element.className = "msg" + (who ? " " + who : "");
            element.textContent = message;

            chat.appendChild(element);
            chat.scrollTop = chat.scrollHeight;

            return element;
        };

        addMessage(value, "user");

        input.value = "";
        button.disabled = true;
        button.textContent = "Thinking…";

        if ($("chatStatus")) {
            $("chatStatus").textContent =
                "Sending request to local Llama through FastAPI…";
        }

        const context = {
            history: historyItems.slice(0, 20).map(item => ({
                time: item.time,
                prediction: item.prediction,
                rom: item.rom,
                pain: item.pain
            }))
        };

        const latest = $("resultPrediction")
            ? $("resultPrediction").textContent.trim()
            : "";

        let prompt = value;

        if (historyItems.length || latest) {
            prompt +=
                "\n\nDashboard context (synthetic/demo data only):\n" +
                JSON.stringify({
                    latestDisplayedPrediction: latest || null,
                    ...context
                });
        }

        try {
            const response = await fetch(apiBase() + "/ask", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    message: prompt
                })
            });

            const data = await response.json();

            if (!response.ok || data.error) {
                throw new Error(
                    data.error || data.detail || "HTTP " + response.status
                );
            }

            addMessage(
                data.reply || "The AI returned an empty response."
            );

            if ($("chatStatus")) {
                $("chatStatus").textContent =
                    "Response received from local Ollama.";
            }

        } catch (error) {
            console.error("Chat error:", error);

            addMessage(
                "Could not reach the AI: " + error.message
            );

            if ($("chatStatus")) {
                $("chatStatus").textContent = "AI request failed.";
            }

        } finally {
            button.disabled = false;
            button.textContent = "Send";
            chat.scrollTop = chat.scrollHeight;
        }
    });
}

// ==========================================
// EXERCISE CONTROLLER
// ==========================================

let selectedExercise = null;
let exerciseTimer = null;
let exerciseStep = 0;
let exercisePaused = false;
let exerciseRunning = false;

let sessionDuration = 30;
let sessionElapsed = 0;
let completedReps = 0;
let sessionStartTime = null;
let sessionPausedTime = 0;

// ==========================================
// CREATE CONTROLLER + VISUALIZATION
// ==========================================

function createExerciseController() {
    let panel = $("exerciseController");

    if (panel) {
        return panel;
    }

    const resultsPage = $("page-results");

    if (!resultsPage) {
        console.error("Missing #page-results.");
        return null;
    }

    panel = document.createElement("section");
    panel.id = "exerciseController";

    panel.style.cssText = `
        margin-top:24px;
        padding:22px;
        background:white;
        border:1px solid #e5e7eb;
        border-radius:16px;
        color:#172033;
    `;

    panel.innerHTML = `
        <h2>Exercise Controller</h2>

        <p id="exerciseTitle">No exercise selected</p>

        <p id="exerciseStatus" aria-live="polite">
            Run an assessment to select an exercise.
        </p>

        <div id="virtualServos" style="
            display:grid;
            grid-template-columns:repeat(auto-fit,minmax(90px,1fr));
            gap:12px;
            margin:22px 0;
        "></div>

        <h4>Current movement</h4>
        <p id="exerciseStep">Waiting for prediction</p>

        <div style="margin:16px 0;">
            <label for="sessionDuration">
                <strong>Session Duration:</strong>
            </label>

            <select id="sessionDuration">
                <option value="15">15 seconds</option>
                <option value="30" selected>30 seconds</option>
                <option value="60">60 seconds</option>
                <option value="120">120 seconds</option>
            </select>
        </div>

        <p>Repetitions: <strong id="repCount">0</strong> / 5</p>

        <p>Elapsed Time: <strong id="elapsedTime">0</strong> seconds</p>

        <div style="
            width:100%;
            background:#e5e7eb;
            border-radius:10px;
            height:12px;
        ">
            <div id="sessionProgress" style="
                width:0%;
                height:12px;
                background:#eab308;
                border-radius:10px;
            "></div>
        </div>

        <div id="sessionSummary" style="margin-top:16px;"></div>

        <button id="startExercise" type="button">Start</button>
        <button id="pauseExercise" type="button" disabled>Pause</button>
        <button id="stopExercise" type="button" disabled>Stop</button>

        <p style="font-size:12px;color:#64748b;margin-top:16px">
            Prototype demonstration only. Exercise angles are illustrative,
            not clinically validated. Verify hardware safety before use.
        </p>
    `;

    resultsPage.appendChild(panel);

    const servoNames = [
        "Thumb",
        "Index",
        "Middle",
        "Ring",
        "Little"
    ];

    $("virtualServos").innerHTML = servoNames.map((name, index) => `
        <div style="
            padding:12px;
            border:1px solid #e5e7eb;
            border-radius:12px;
            text-align:center;
        ">
            <strong>${name}</strong>

            <div style="
                height:90px;
                width:18px;
                margin:12px auto;
                background:#f1f5f9;
                border-radius:20px;
                display:flex;
                align-items:flex-end;
                overflow:hidden;
            ">
                <div id="virtualFill${index}" style="
                    width:100%;
                    height:10%;
                    background:#eab308;
                    transition:height .25s;
                "></div>
            </div>

            <strong id="virtualAngle${index}">10°</strong>
        </div>
    `).join("");

    $("startExercise").addEventListener(
        "click",
        startExerciseSimulation
    );

    $("pauseExercise").addEventListener(
        "click",
        toggleExercisePause
    );

    $("stopExercise").addEventListener(
        "click",
        stopExerciseSimulation
    );

    return panel;
}

// ==========================================
// SELECT EXERCISE AFTER ML PREDICTION
// ==========================================

function selectExercise(prediction) {
    stopExerciseSimulation();

    createExerciseController();

    const title = $("exerciseTitle");
    const status = $("exerciseStatus");
    const start = $("startExercise");
    const pause = $("pauseExercise");
    const stop = $("stopExercise");

    selectedExercise = exercisePlans[prediction] || null;

    if (!selectedExercise) {
        if (title) {
            title.textContent =
                prediction === "Clinician_Review_Required"
                    ? "Clinician Review Required"
                    : "Exercise unavailable";
        }

        if (status) {
            status.textContent =
                prediction === "Clinician_Review_Required"
                    ? "Movement blocked. Clinician review is required."
                    : "No matching exercise plan was found.";
        }

        if ($("exerciseStep")) {
            $("exerciseStep").textContent = "Movement disabled";
        }

        if (start) start.disabled = true;
        if (pause) pause.disabled = true;
        if (stop) stop.disabled = true;

        renderVirtualServos([10, 10, 10, 10, 10]);

        return;
    }

    title.textContent = selectedExercise.title;

    status.textContent =
        "Exercise loaded. Press Start to begin the demonstration.";

    $("exerciseStep").textContent = "Ready to begin";

    start.disabled = false;
    pause.disabled = true;
    stop.disabled = true;

    renderVirtualServos(selectedExercise.steps[0].angles);
}

// ==========================================
// UPDATE VISUAL SERVO CARDS
// ==========================================

function renderVirtualServos(angles) {
    angles.forEach((angle, index) => {
        const safeAngle = Math.max(
            0,
            Math.min(90, Number(angle))
        );

        const fill = $("virtualFill" + index);
        const label = $("virtualAngle" + index);

        if (fill) {
            fill.style.height =
                Math.max(5, (safeAngle / 90) * 100) + "%";
        }

        if (label) {
            label.textContent = safeAngle + "°";
        }
    });
}

// ==========================================
// START EXERCISE
// ==========================================

function startExerciseSimulation() {
    if (!selectedExercise || exerciseRunning) {
        return;
    }

    clearTimeout(exerciseTimer);
    exerciseTimer = null;

    exerciseStep = 0;
    exercisePaused = false;
    exerciseRunning = true;

    sessionDuration = Number(
        $("sessionDuration").value
    );

    sessionElapsed = 0;
    completedReps = 0;
    sessionPausedTime = 0;
    sessionStartTime = Date.now();

    $("repCount").textContent = "0";
    $("elapsedTime").textContent = "0";
    $("sessionProgress").style.width = "0%";
    $("sessionSummary").textContent = "";

    $("startExercise").disabled = true;
    $("pauseExercise").disabled = false;
    $("stopExercise").disabled = false;

    runExerciseStep();
}

// ==========================================
// EXECUTE ONE EXERCISE STEP
// ==========================================

async function runExerciseStep() {
    if (
        !selectedExercise ||
        exercisePaused ||
        !exerciseRunning
    ) {
        return;
    }

    const steps = selectedExercise.steps;

    sessionElapsed = Math.floor(
        (Date.now() - sessionStartTime) / 1000
    );

    $("elapsedTime").textContent = sessionElapsed;

    $("sessionProgress").style.width =
        Math.min(
            100,
            (sessionElapsed / sessionDuration) * 100
        ) + "%";

    if (sessionElapsed >= sessionDuration) {
        stopExerciseSimulation();

        $("exerciseStatus").textContent = "Session completed.";

        $("sessionSummary").textContent =
            "Session finished. Repetitions completed: " +
            completedReps +
            ". Duration: " + sessionElapsed + " seconds.";

        return;
    }

    const step = steps[exerciseStep];

    // Update visualization before sending the command.
    renderVirtualServos(step.angles);

    $("exerciseStep").textContent =
        step.name + " (" +
        (exerciseStep + 1) + "/" +
        steps.length + ")";

    $("exerciseStatus").textContent =
        "Sending commands to ESP32...";

    try {
        await sendServoCommands(step.angles);

        if (
            exercisePaused ||
            !exerciseRunning
        ) {
            return;
        }

        $("exerciseStatus").textContent =
            "Exercise running — Django Command Manager accepted the coordinated targets.";

    } catch (error) {
        console.error("ESP32 command error:", error);

        stopExerciseSimulation();

        $("exerciseStatus").textContent =
            "Hardware command failed: " + error.message;

        toast("Command Manager rejected movement. Check Console and Django hardware status.");

        return;
    }

    exerciseTimer = setTimeout(() => {
        if (
            exercisePaused ||
            !exerciseRunning
        ) {
            return;
        }

        exerciseStep =
            (exerciseStep + 1) % steps.length;

        if (exerciseStep === 0) {
            completedReps++;

            $("repCount").textContent = completedReps;

            if (completedReps >= 5) {
                stopExerciseSimulation();

                $("exerciseStatus").textContent =
                    "5 repetitions completed.";

                $("sessionSummary").textContent =
                    "Session finished. Repetitions: " +
                    completedReps +
                    ". Elapsed time: " +
                    sessionElapsed + " seconds.";

                return;
            }
        }

        runExerciseStep();

    }, 1200);
}

// ==========================================
// PAUSE / RESUME
// ==========================================

function toggleExercisePause() {
    if (!selectedExercise || !exerciseRunning) {
        return;
    }

    if (!exercisePaused) {
        exercisePaused = true;

        sessionPausedTime = Date.now();

        clearTimeout(exerciseTimer);
        exerciseTimer = null;

        $("pauseExercise").textContent = "Resume";

        $("exerciseStatus").textContent =
            "Paused. No new servo commands will be sent.";

    } else {
        const pauseDuration =
            Date.now() - sessionPausedTime;

        sessionStartTime += pauseDuration;

        sessionPausedTime = 0;
        exercisePaused = false;

        $("pauseExercise").textContent = "Pause";

        $("exerciseStatus").textContent =
            "Resuming exercise...";

        runExerciseStep();
    }
}

// ==========================================
// STOP EXERCISE
// ==========================================

function stopExerciseSimulation() {
    clearTimeout(exerciseTimer);
    exerciseTimer = null;

    exerciseRunning = false;
    exercisePaused = false;

    if ($("startExercise")) {
        $("startExercise").disabled = !selectedExercise;
    }

    if ($("pauseExercise")) {
        $("pauseExercise").disabled = true;
        $("pauseExercise").textContent = "Pause";
    }

    if ($("stopExercise")) {
        $("stopExercise").disabled = true;
    }
}

// ==========================================
// INITIALIZE
// ==========================================

renderHistory();
checkApi();

// ====================================
// REHABFLEX: THERAPIST MANUAL CONTROLS
// ====================================

const manualServoIds = [1, 2, 3, 4, 5];

// Update angle labels while moving sliders.
manualServoIds.forEach(id => {
    const slider = document.getElementById(`servo${id}`);

    if (!slider) return;

    slider.addEventListener("input", () => {
        document.getElementById(`angle${id}`).textContent =
            slider.value + "°";
    });
});

async function applyServo(servoId) {
    if (!manualServoUnlocked) {
        toast("Manual controls are locked.");
        return;
    }

    const slider = document.getElementById(`servo${servoId}`);
    const speedSelector = document.getElementById(`speed${servoId}`);

    if (!slider || !speedSelector) {
        console.error("Servo slider or speed selector missing.");
        return;
    }

    const angle = Number(slider.value);
    const speed = Number(speedSelector.value);

    await sendManualServoCommand(servoId, angle, speed);
}

function toSafeServoAngle(value) {
    return Math.round(Math.max(0, Math.min(180, Number(value))));
}

async function djangoHardwarePost(path, payload) {
    const response = await fetch(path, {
        method: "POST",
        credentials: "same-origin",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": djangoCsrfToken()
        },
        body: JSON.stringify(payload)
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Django Command Manager rejected movement (HTTP ${response.status}).`);
    return data;
}

async function sendManualServoCommand(servoId, angle, speed = 30) {
    const status = document.getElementById("servoStatus");
    if (!manualServoUnlocked) {
        if (status) status.textContent = "Manual controls are locked.";
        return;
    }
    if (!Number.isInteger(servoId) || servoId < 1 || servoId > 5 ||
        !Number.isFinite(angle) || angle < 0 || angle > 180 ||
        ![15, 30, 60, 100].includes(speed)) {
        if (status) status.textContent = "Invalid servo ID, angle or speed.";
        return;
    }
    if (status) status.textContent = `Sending Servo ${servoId} through Django Command Manager…`;
    try {
        await djangoHardwarePost("/api/hardware/servo/", {
            servo_id: servoId, angle: toSafeServoAngle(angle), speed
        });
        if (status) status.textContent = `Servo ${servoId}: target ${toSafeServoAngle(angle)}° accepted.`;
    } catch (error) {
        if (status) status.textContent = `Command failed: ${error.message}`;
        console.error("Centralized servo error:", error);
    }
}

// Apply all five positions with individual speeds
document.getElementById("applyAllServos")
    ?.addEventListener("click", async function () {
        if (!manualServoUnlocked) {
            toast("Manual controls are locked.");
            return;
        }
        this.disabled = true;
        const status = document.getElementById("servoStatus");
        try {
            const commands = manualServoIds.map(servoId => {
                const slider = document.getElementById(`servo${servoId}`);
                const speedSelector = document.getElementById(`speed${servoId}`);
                if (!slider || !speedSelector) throw new Error(`Servo ${servoId}: controls missing.`);
                return {
                    servo_id: servoId,
                    angle: toSafeServoAngle(Number(slider.value)),
                    speed: Number(speedSelector.value)
                };
            });
            const result = await djangoHardwarePost("/api/hardware/servos/", {commands});
            if (status) status.textContent = `Centralized coordinated batch accepted (${result.commands?.length || 5} servos).`;
        } catch (error) {
            if (status) status.textContent = "Apply All failed: " + error.message;
        } finally {
            this.disabled = false;
        }
    });


document.getElementById("legacyEmergencyStop")?.addEventListener("click", async () => {
    const status = document.getElementById("servoStatus");
    try {
        await djangoHardwarePost("/api/hardware/stop/", {});
        if (status) status.textContent = "Emergency stop active. Reset only after inspecting the mechanism.";
    } catch (error) {
        if (status) status.textContent = "Emergency stop failed: " + error.message;
    }
});
