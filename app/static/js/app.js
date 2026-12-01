function formatTime(seconds) {
  if (seconds == null) return "Not set";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${minutes}:${String(secs).padStart(2, "0")}`;
}

function formatPace(seconds) {
  if (!seconds) return "";
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}/mi`;
}

function el(id) {
  return document.getElementById(id);
}

// All requests go through here so an expired login brings back the login screen
async function api(url, options) {
  const response = await fetch(url, options);
  if (response.status === 401 && url !== "/api/login") {
    el("auth").hidden = false;
  }
  return response;
}

function jsonOptions(method, body) {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

// ---------- Accounts ----------

let registering = false;

function setAuthMode(isRegister) {
  registering = isRegister;
  el("auth-title").textContent = isRegister ? "Create your account" : "Log in";
  el("auth-submit").textContent = isRegister ? "Create account" : "Log in";
  el("auth-toggle").textContent = isRegister ? "Have an account? Log in" : "New here? Create an account";
  el("name-field").hidden = !isRegister;
  el("auth-password").autocomplete = isRegister ? "new-password" : "current-password";
  el("auth-error").hidden = true;
}

el("auth-toggle").addEventListener("click", () => setAuthMode(!registering));

el("auth-form").addEventListener("submit", async event => {
  event.preventDefault();
  const url = registering ? "/api/register" : "/api/login";
  const response = await api(url, jsonOptions("POST", {
    name: el("auth-name").value,
    email: el("auth-email").value,
    password: el("auth-password").value,
  }));
  const data = await response.json();
  if (!response.ok) {
    el("auth-error").textContent = data.error;
    el("auth-error").hidden = false;
    return;
  }
  el("auth-password").value = "";
  el("auth").hidden = true;
  startApp(data);
});

el("logout-btn").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" });
  location.reload();
});

// ---------- Dashboard ----------

let currentProfile = null;
const GOAL_NAMES = { "5k": "5K", "10k": "10K", "half": "Half marathon", "marathon": "Marathon" };

async function loadDashboard() {
  const response = await api("/api/profile");
  if (!response.ok) return;
  const profile = await response.json();
  currentProfile = profile;

  el("runs-per-week").value = profile.runs_per_week_max;
  el("current-5k").textContent = profile.current_5k_seconds == null ? "–" : formatTime(profile.current_5k_seconds);
  el("frequency").textContent = `${profile.runs_per_week_min}–${profile.runs_per_week_max}`;
  if (profile.weekly_mileage_min == null || profile.weekly_mileage_max == null) {
    el("weekly-volume").textContent = "–";
  } else {
    el("weekly-volume").textContent = `${profile.weekly_mileage_min}–${profile.weekly_mileage_max}`;
  }
  el("longest-run").textContent = profile.longest_run_miles == null ? "Not set" : `${profile.longest_run_miles} miles`;
  el("goal-label").textContent = GOAL_NAMES[profile.goal_type] || "Not chosen yet";

  el("today-label").textContent =
    new Intl.DateTimeFormat(undefined, { weekday: "long", month: "long", day: "numeric" }).format(new Date()).toUpperCase();
}

// ---------- Week view ----------

function todayString() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

async function loadWeek() {
  const response = await api("/api/week");
  if (!response.ok) return;
  const data = await response.json();
  const setup = el("plan-setup");
  const card = el("week-card");

  if (data.plan == null) {
    // Plans need the starting numbers first
    setup.hidden = !currentProfile.complete;
    card.hidden = true;
    return;
  }
  setup.hidden = true;
  card.hidden = false;

  el("plan-name").textContent = data.plan.name.toUpperCase();
  const weekNumber = data.week_number == null ? "–" : data.week_number;
  el("week-title").textContent = `Week ${weekNumber} of ${data.plan.duration_weeks}`;

  const doneCount = data.workouts.filter(w => w.completed).length;
  el("week-progress").textContent = `${doneCount}/${data.workouts.length} DONE`;

  const list = el("week-list");
  list.innerHTML = "";
  const today = todayString();

  if (data.workouts.length === 0) {
    list.innerHTML = '<div class="empty-state compact"><p>No runs scheduled this week.</p></div>';
    return;
  }

  data.workouts.forEach(w => {
    const row = document.createElement("div");
    row.className = "run";
    if (w.date === today) row.classList.add("today");
    if (w.completed) row.classList.add("done");

    const day = new Date(w.date + "T00:00:00")
      .toLocaleDateString(undefined, { weekday: "short" }).toUpperCase();

    let detail = `${w.distance_miles} mi`;
    if (w.completed && w.result) {
      detail = `${w.result.distance_miles} mi in ${formatTime(w.result.duration_seconds)} (${formatPace(w.result.pace_seconds_per_mile)})`;
    }

    row.innerHTML = `
      <div class="run-day">${day}</div>
      <div class="run-info"><strong>${w.title}</strong><span>${detail}</span>${w.completed ? "" : `<span>${w.description}</span>`}</div>`;

    if (w.completed) {
      row.insertAdjacentHTML("beforeend", '<div class="run-check">✓</div>');
    } else {
      const btn = document.createElement("button");
      btn.className = "run-btn";
      btn.textContent = "Start";
      btn.addEventListener("click", () => openTimer(w));
      row.appendChild(btn);
    }
    list.appendChild(row);
  });
}

// ---------- Run history ----------

const SOURCE_NAMES = { apple_health: "Apple Health", csv: "CSV import", timer: "Timer", manual: "Manual" };
let recentShown = 0;

async function loadRecent(reset) {
  if (reset) recentShown = 0;
  const response = await api(`/api/workouts/recent?limit=10&offset=${recentShown}`);
  if (!response.ok) return;
  const runs = await response.json();
  const list = el("workout-list");

  if (recentShown === 0) {
    list.innerHTML = "";
    if (runs.length === 0) {
      list.className = "empty-state compact";
      list.innerHTML = "<p>No workouts recorded yet.</p>";
      el("more-runs-btn").hidden = true;
      return;
    }
    list.className = "";
  }

  runs.forEach(r => {
    const when = new Date(r.date + "T00:00:00")
      .toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
    const row = document.createElement("div");
    row.className = "run";
    row.innerHTML = `
      <div class="run-day" style="width:92px">${when}</div>
      <div class="run-info"><strong>${r.distance_miles} mi</strong><span>${formatTime(r.duration_seconds)} · ${formatPace(r.pace_seconds_per_mile)} · ${SOURCE_NAMES[r.source] || r.source}</span></div>`;
    list.appendChild(row);
  });
  recentShown += runs.length;
  el("more-runs-btn").hidden = runs.length < 10;
}

el("more-runs-btn").addEventListener("click", () => loadRecent(false));

// ---------- Import ----------

el("import-btn").addEventListener("click", async () => {
  const status = el("import-status");
  status.hidden = false;
  const input = el("import-file");
  if (input.files.length === 0) {
    status.textContent = "Choose a file first.";
    return;
  }
  const form = new FormData();
  form.append("file", input.files[0]);
  status.textContent = "Importing… large files can take a minute.";

  let data = null;
  let ok = false;
  try {
    const response = await api("/api/import", { method: "POST", body: form });
    ok = response.ok;
    data = await response.json();
  } catch (error) {
    status.textContent = "Upload failed. Try again.";
    return;
  }
  if (!ok) {
    status.textContent = data.error;
    return;
  }
  status.textContent = `Imported ${data.imported} runs (${data.duplicates} already there, ${data.skipped} skipped).`;
  input.value = "";
  loadRecent(true);
});

// ---------- Profile editing ----------

function parseTime(text) {
  // Accepts "33:00" or "1:05:30"; returns seconds, or null if invalid
  const parts = text.trim().split(":");
  if (parts.length < 2 || parts.length > 3) return null;
  let total = 0;
  for (const part of parts) {
    if (!/^\d+$/.test(part)) return null;
    total = total * 60 + Number(part);
  }
  return total > 0 ? total : null;
}

function showProfileForm(show) {
  el("profile-form").hidden = !show;
  el("profile-view").hidden = show;
  el("edit-profile-btn").hidden = show;
  el("profile-error").hidden = true;
}

function openProfileForm() {
  const p = currentProfile;
  el("f-5k").value = p.current_5k_seconds == null ? "" : formatTime(p.current_5k_seconds);
  el("f-miles-min").value = p.weekly_mileage_min == null ? "" : p.weekly_mileage_min;
  el("f-miles-max").value = p.weekly_mileage_max == null ? "" : p.weekly_mileage_max;
  el("f-longest").value = p.longest_run_miles == null ? "" : p.longest_run_miles;
  el("f-runs-min").value = p.runs_per_week_min;
  el("f-runs-max").value = p.runs_per_week_max;

  // First-time users can't skip this step
  el("cancel-profile-btn").hidden = !p.complete;
  if (p.complete) {
    el("profile-copy").textContent = "These are the values used to build your plan. Update them as your fitness changes, then generate a new plan.";
  } else {
    el("profile-copy").textContent = "Welcome! Enter your starting numbers so Stride can build a plan that fits you.";
  }
  showProfileForm(true);
}

el("edit-profile-btn").addEventListener("click", openProfileForm);
el("cancel-profile-btn").addEventListener("click", () => showProfileForm(false));

el("save-profile-btn").addEventListener("click", async () => {
  const errorBox = el("profile-error");
  const seconds = parseTime(el("f-5k").value);
  if (seconds == null) {
    errorBox.textContent = "Enter your 5K time like 33:00.";
    errorBox.hidden = false;
    return;
  }
  const response = await api("/api/profile", jsonOptions("PUT", {
    current_5k_seconds: seconds,
    weekly_mileage_min: Number(el("f-miles-min").value),
    weekly_mileage_max: Number(el("f-miles-max").value),
    longest_run_miles: Number(el("f-longest").value),
    runs_per_week_min: Number(el("f-runs-min").value),
    runs_per_week_max: Number(el("f-runs-max").value),
  }));
  if (!response.ok) {
    const data = await response.json();
    errorBox.textContent = data.error;
    errorBox.hidden = false;
    return;
  }
  showProfileForm(false);
  await loadDashboard();
  loadWeek();
});

// ---------- Plan setup ----------

el("generate-btn").addEventListener("click", async () => {
  const response = await api("/api/plan", jsonOptions("POST", {
    distance: el("distance").value,
    runs_per_week: Number(el("runs-per-week").value),
  }));
  if (response.ok) {
    await loadDashboard();
    loadWeek();
  }
});

el("reset-plan-btn").addEventListener("click", async () => {
  if (!confirm("Replace your current plan?")) return;
  await api("/api/plan", { method: "DELETE" });
  loadWeek();
});

// ---------- Timer ----------

let currentWorkout = null;
let startedAt = null;      // timestamp when the clock last started
let elapsedBefore = 0;     // milliseconds from earlier start/pause segments
let tickHandle = null;

function elapsedSeconds() {
  let ms = elapsedBefore;
  if (startedAt != null) ms += Date.now() - startedAt;
  return Math.floor(ms / 1000);
}

function drawClock() {
  el("timer-clock").textContent = formatTime(elapsedSeconds());
}

function openTimer(workout) {
  currentWorkout = workout;
  startedAt = null;
  elapsedBefore = 0;
  el("timer-title").textContent = `${workout.title.toUpperCase()} · ${workout.distance_miles} MI`;
  el("timer-toggle").textContent = "Start";
  el("timer-controls").hidden = false;
  el("timer-finish").hidden = true;
  el("timer-save").hidden = true;
  el("timer").hidden = false;
  drawClock();
}

function closeTimer() {
  clearInterval(tickHandle);
  startedAt = null;
  el("timer").hidden = true;
}

el("timer-toggle").addEventListener("click", () => {
  const btn = el("timer-toggle");
  if (startedAt == null) {
    startedAt = Date.now();
    tickHandle = setInterval(drawClock, 250);
    btn.textContent = "Pause";
    el("timer-finish").hidden = false;
  } else {
    elapsedBefore += Date.now() - startedAt;
    startedAt = null;
    clearInterval(tickHandle);
    btn.textContent = "Resume";
  }
});

el("timer-finish").addEventListener("click", () => {
  if (startedAt != null) {
    elapsedBefore += Date.now() - startedAt;
    startedAt = null;
  }
  clearInterval(tickHandle);
  drawClock();
  el("timer-controls").hidden = true;
  el("timer-miles").value = currentWorkout.distance_miles;
  el("timer-save").hidden = false;
});

el("timer-cancel").addEventListener("click", () => {
  if (elapsedSeconds() > 0 && !confirm("Discard this run?")) return;
  closeTimer();
});

el("timer-save-btn").addEventListener("click", async () => {
  const response = await api(`/api/workouts/${currentWorkout.id}/complete`, jsonOptions("POST", {
    duration_seconds: elapsedSeconds(),
    distance_miles: Number(el("timer-miles").value),
  }));
  if (!response.ok) {
    alert("Enter a distance greater than zero.");
    return;
  }
  closeTimer();
  loadWeek();
  loadRecent(true);
});

// ---------- Start ----------

async function startApp(user) {
  el("who").textContent = (user.name || user.email).toUpperCase();
  await loadDashboard();
  if (!currentProfile.complete) openProfileForm();
  loadWeek();
  loadRecent(true);
}

async function init() {
  const response = await api("/api/me");
  if (response.ok) {
    startApp(await response.json());
  }
}

init();
