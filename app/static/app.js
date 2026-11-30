const state = {
  token: localStorage.getItem("cloudnotes_token") || "",
  user: null,
  notes: [],
};

const el = {
  alertBox: document.getElementById("alert-box"),
  authSection: document.getElementById("auth-section"),
  notesSection: document.getElementById("notes-section"),
  navUser: document.getElementById("nav-user"),
  welcomeUser: document.getElementById("welcome-user"),
  logoutBtn: document.getElementById("logout-btn"),
  tabLogin: document.getElementById("tab-login"),
  tabRegister: document.getElementById("tab-register"),
  loginForm: document.getElementById("login-form"),
  registerForm: document.getElementById("register-form"),
  noteForm: document.getElementById("note-form"),
  editorHeading: document.getElementById("editor-heading"),
  noteId: document.getElementById("note-id"),
  noteTitle: document.getElementById("note-title"),
  noteCategory: document.getElementById("note-category"),
  noteTags: document.getElementById("note-tags"),
  noteContent: document.getElementById("note-content"),
  saveNoteBtn: document.getElementById("save-note-btn"),
  cancelEditBtn: document.getElementById("cancel-edit-btn"),
  searchInput: document.getElementById("search-input"),
  filterCategory: document.getElementById("filter-category"),
  noteCount: document.getElementById("note-count"),
  notesGrid: document.getElementById("notes-grid"),
};

function showAlert(message, type = "error") {
  el.alertBox.textContent = message;
  el.alertBox.className = `alert alert-${type}`;
  clearTimeout(showAlert._timer);
  showAlert._timer = setTimeout(() => {
    el.alertBox.classList.add("hidden");
  }, 4500);
}

async function apiFetch(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const res = await fetch(url, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function setAuthenticatedView(user) {
  state.user = user;
  el.welcomeUser.textContent = `Signed in as ${user.username}`;
  el.navUser.classList.remove("hidden");
  el.authSection.classList.add("hidden");
  el.notesSection.classList.remove("hidden");
}

function setLoggedOutView() {
  state.user = null;
  state.token = "";
  state.notes = [];
  localStorage.removeItem("cloudnotes_token");
  el.navUser.classList.add("hidden");
  el.notesSection.classList.add("hidden");
  el.authSection.classList.remove("hidden");
}

function resetEditor() {
  el.noteId.value = "";
  el.noteTitle.value = "";
  el.noteCategory.value = "General";
  el.noteTags.value = "";
  el.noteContent.value = "";
  el.editorHeading.textContent = "New Note";
  el.saveNoteBtn.textContent = "Save Note";
  el.cancelEditBtn.classList.add("hidden");
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function renderNotes() {
  el.noteCount.textContent = `${state.notes.length} note${state.notes.length === 1 ? "" : "s"}`;
  if (!state.notes.length) {
    el.notesGrid.innerHTML = `<div class="empty-state">No notes found. Create your first note above!</div>`;
    return;
  }

  el.notesGrid.innerHTML = state.notes
    .map((note) => {
      const tagsHtml = (note.tags || [])
        .map((tag) => `<span class="tag-chip">#${escapeHtml(tag)}</span>`)
        .join("");
      const updated = new Date(note.updated_at).toLocaleString();
      return `
        <article class="note-card">
          <div class="note-header">
            <h3 class="note-title">${escapeHtml(note.title)}</h3>
            <span class="note-category">${escapeHtml(note.category)}</span>
          </div>
          <p class="note-content">${escapeHtml(note.content)}</p>
          ${tagsHtml ? `<div class="tag-list">${tagsHtml}</div>` : ""}
          <div class="note-footer">
            <span>${escapeHtml(updated)}</span>
            <div class="note-actions">
              <button class="btn btn-outline" data-action="edit" data-id="${note.id}">Edit</button>
              <button class="btn btn-danger" data-action="delete" data-id="${note.id}">Delete</button>
            </div>
          </div>
        </article>
      `;
    })
    .join("");
}

async function loadNotes() {
  try {
    const params = new URLSearchParams();
    if (el.searchInput.value.trim()) params.set("q", el.searchInput.value.trim());
    if (el.filterCategory.value !== "All") params.set("category", el.filterCategory.value);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const data = await apiFetch(`/api/notes${qs}`);
    state.notes = data.notes || [];
    renderNotes();
  } catch (err) {
    showAlert(err.message, "error");
  }
}

el.tabLogin.addEventListener("click", () => {
  el.tabLogin.classList.add("active");
  el.tabRegister.classList.remove("active");
  el.loginForm.classList.remove("hidden");
  el.registerForm.classList.add("hidden");
});

el.tabRegister.addEventListener("click", () => {
  el.tabRegister.classList.add("active");
  el.tabLogin.classList.remove("active");
  el.registerForm.classList.remove("hidden");
  el.loginForm.classList.add("hidden");
});

el.loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("login-username").value.trim(),
        password: document.getElementById("login-password").value,
      }),
    });
    state.token = data.token;
    localStorage.setItem("cloudnotes_token", data.token);
    setAuthenticatedView(data.user);
    showAlert("Signed in successfully", "success");
    await loadNotes();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

el.registerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("reg-username").value.trim(),
        email: document.getElementById("reg-email").value.trim(),
        password: document.getElementById("reg-password").value,
      }),
    });
    state.token = data.token;
    localStorage.setItem("cloudnotes_token", data.token);
    setAuthenticatedView(data.user);
    showAlert("Account created! Welcome to CloudNotes.", "success");
    await loadNotes();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

el.logoutBtn.addEventListener("click", async () => {
  try {
    await apiFetch("/api/auth/logout", { method: "POST" });
  } catch (_) {}
  setLoggedOutView();
  resetEditor();
  showAlert("Logged out", "success");
});

el.noteForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    title: el.noteTitle.value.trim(),
    category: el.noteCategory.value,
    tags: el.noteTags.value.trim(),
    content: el.noteContent.value.trim(),
  };
  const existingId = el.noteId.value;
  try {
    if (existingId) {
      await apiFetch(`/api/notes/${existingId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showAlert("Note updated", "success");
    } else {
      await apiFetch("/api/notes", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showAlert("Note created", "success");
    }
    resetEditor();
    await loadNotes();
  } catch (err) {
    showAlert(err.message, "error");
  }
});

el.cancelEditBtn.addEventListener("click", resetEditor);

el.notesGrid.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = Number(btn.dataset.id);
  const action = btn.dataset.action;

  if (action === "edit") {
    const note = state.notes.find((n) => n.id === id);
    if (!note) return;
    el.noteId.value = note.id;
    el.noteTitle.value = note.title;
    el.noteCategory.value = note.category;
    el.noteTags.value = (note.tags || []).join(", ");
    el.noteContent.value = note.content;
    el.editorHeading.textContent = "Edit Note";
    el.saveNoteBtn.textContent = "Update Note";
    el.cancelEditBtn.classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (action === "delete") {
    try {
      await apiFetch(`/api/notes/${id}`, { method: "DELETE" });
      showAlert("Note deleted", "success");
      if (Number(el.noteId.value) === id) resetEditor();
      await loadNotes();
    } catch (err) {
      showAlert(err.message, "error");
    }
  }
});

let searchTimer;
el.searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadNotes, 250);
});
el.filterCategory.addEventListener("change", loadNotes);

(async function bootstrap() {
  if (!state.token) return;
  try {
    const data = await apiFetch("/api/auth/me");
    setAuthenticatedView(data.user);
    await loadNotes();
  } catch (_) {
    setLoggedOutView();
  }
})();
