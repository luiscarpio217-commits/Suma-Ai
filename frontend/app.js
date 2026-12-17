/* Same-origin API. Only the browser handles the HttpOnly session cookie. */
const HEADERS = { "X-Suma": "1", "Content-Type": "application/json" };
const fragment = new URLSearchParams(location.hash.slice(1));
const accessToken = fragment.get("access");
if (accessToken) history.replaceState(null, "", location.pathname);
const supported = value => value === "en" || value === "es";
const linkLocale = accessToken && fragment.get("lang");
const savedLocale = localStorage.getItem("suma_locale");
let locale = supported(linkLocale) ? linkLocale : supported(savedLocale) ? savedLocale : "en";
let explicitChoice = false;
let strings = {};
let categories = [];
let submissionId;
let txnKind = "money_out";
let sheetTarget = null;      // null: new entry · {review: receiptId} · {edit: txnId}
let reviewImageUrls = [];    // object URLs to revoke on re-render

const $ = (sel) => document.querySelector(sel);
const fmt = (n) =>
  new Intl.NumberFormat(locale === "es" ? "es-US" : "en-US",
    { style: "currency", currency: "USD" }).format(n);

/* ---------- i18n ---------- */
async function loadLocale() {
  const requested = locale;
  const copy = await (await fetch(`locales/${requested}.json`)).json();
  if (requested !== locale) return;
  strings = copy;
  document.title = strings.app_name + " — " + strings.tagline;
  document.querySelector(`input[name="language"][value="${locale}"]`).checked = true;
  $("#langToggle").setAttribute("aria-label", strings.switch_language);
  document.documentElement.lang = locale;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    el.textContent = strings[el.dataset.i18n] ?? el.dataset.i18n;
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach(el => {
    el.placeholder = strings[el.dataset.i18nPlaceholder] ?? "";
  });
  document.querySelectorAll("[data-i18n-alt]").forEach(el => {
    el.alt = strings[el.dataset.i18nAlt] ?? "";
  });
  $("#langToggle").textContent = locale === "es" ? "EN" : "ES";
  const now = new Date();
  $("#monthLabel").textContent =
    `${strings.this_month} — ` +
    now.toLocaleDateString(locale === "es" ? "es-US" : "en-US",
      { month: "long", year: "numeric" });
}

/* ---------- data ---------- */
async function api(path, opts = {}) {
  const res = await fetch(path, { headers: HEADERS, ...opts });
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    $("#books").hidden = true;
    location.reload();
  }
  if (!res.ok) {
    const err = new Error("Request failed");
    err.status = res.status;
    throw err;
  }
  return res.json();
}

async function refreshDashboard() {
  const d = await api("/api/dashboard");
  for (const [tile, kind, label] of [["in", "money_in", "in"], ["out", "money_out", "out"], ["left", null, "left"]]) {
    $(".tile-" + tile).onclick = () => openDetails(d, kind, label);
  }
  $("#numIn").textContent = fmt(d.money_in);
  $("#numIn").classList.toggle("positive", d.money_in > 0);
  $("#numOut").textContent = fmt(d.money_out);
  const left = $("#numLeft");
  left.textContent = fmt(d.net);
  left.classList.toggle("positive", d.net > 0);
  left.classList.toggle("negative", d.net < 0);
  $(".tile-taxes").hidden = d.tax_set_aside == null;
  $(".tile-left").classList.toggle("wide", d.tax_set_aside == null);
  $("#numTaxes").textContent = d.tax_set_aside == null ? "" : fmt(d.tax_set_aside);
  $("#collectedNotice").hidden = !d.sales_tax_collected;
  $("#collectedNotice").textContent = fillIn(strings.sales_separate, {amount: fmt(d.sales_tax_collected)});
  fitTileNumbers();
}

/* On a narrow phone an amount like $2,350.00 is wider than its tile. Keep the
   board's big size when it fits; otherwise shrink that one number just enough. */
function fitTileNumbers() {
  for (const el of document.querySelectorAll(".tile-num")) {
    el.style.fontSize = "";
    let size = parseFloat(getComputedStyle(el).fontSize);
    while (el.scrollWidth > el.clientWidth && size > 14) {
      el.style.fontSize = `${--size}px`;
    }
  }
}
window.addEventListener("resize", fitTileNumbers);
document.fonts?.ready.then(fitTileNumbers);  // the web font can arrive after the numbers

async function refreshTxns() {
  const txns = await api("/api/transactions?limit=25");
  const list = $("#txnList");
  list.innerHTML = "";
  $("#emptyState").hidden = txns.length > 0;
  for (const t of txns) {
    const cat = categories.find(c => c.id === t.category_account_id);
    const li = document.createElement("li");
    li.className = "txn" + (t.status === "voided" ? " voided" : "");
    li.innerHTML = `
      <div class="txn-main">
        <div class="txn-who"></div>
        <div class="txn-meta"></div>
      </div>
      <span class="txn-amt ${t.kind === "money_in" ? "in" : ""}">
        ${t.kind === "money_in" ? "+" : "−"}${fmt(t.amount)}
      </span>`;
    li.querySelector(".txn-who").textContent =
      t.counterparty || (cat ? catName(cat) : "");
    li.querySelector(".txn-meta").textContent =
      `${t.txn_date} · ${cat ? catName(cat) : ""}` +
      (t.is_business ? ` · ${strings.business}` : "");
    if (Number(t.sales_tax)) li.querySelector(".txn-meta").textContent +=
      " · " + fillIn(strings.sales_included, {amount: fmt(t.sales_tax)});
    if (t.status === "posted") {
      const actions = document.createElement("div");
      actions.className = "txn-actions";
      const edit = document.createElement("button");
      edit.className = "btn btn-secondary txn-edit";
      edit.textContent = strings.edit;
      edit.onclick = () => openEditSheet(t);
      const undo = document.createElement("button");
      undo.className = "btn btn-secondary txn-void";
      undo.textContent = strings.void;
      undo.onclick = async () => {
        undo.disabled = edit.disabled = true;  // a double tap must not undo twice
        try {
          await api(`/api/transactions/${t.id}/void`, { method: "POST" }).catch((err) => {
            if (err.status !== 409) throw err;  // 409: already undone elsewhere — the goal
          });
          await refreshAll();
        } catch {
          undo.disabled = edit.disabled = false;
          alert(strings.error);
        }
      };
      actions.append(edit, undo);
      li.appendChild(actions);
    }
    list.appendChild(li);
  }
}

const catName = (c) => c.code === "5009" ? strings.vehicle : (locale === "es" ? c.name_es : c.name_en);

const refreshAll = () => Promise.all(
  [refreshDashboard(), refreshTxns(), refreshReview(), refreshHistory(), refreshTaxCard()]);

/* ---------- next tax payment ---------- */
// Not new Date("2027-01-15"): that's UTC midnight, still Jan 14 in US time zones.
const localDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
};

async function refreshTaxCard() {
  $("#taxCard").hidden = true;
  const t = await api("/api/tax-card");
  if (!t) return;
  const intl = locale === "es" ? "es-US" : "en-US";
  const monthName = (iso) => localDate(iso).toLocaleDateString(intl, { month: "long" });
  $("#taxCardDate").textContent = localDate(t.due_date)
    .toLocaleDateString(intl, { day: "numeric", month: "long", year: "numeric" });
  $("#taxCardMonths").textContent = fillIn(strings.tax_card_months, {
    from: monthName(t.period_start), to: monthName(t.period_end),
    year: localDate(t.period_end).getFullYear(),
  });
  $(".taxcard-label").hidden = $("#taxCardAmount").hidden = t.set_aside == null;
  $("#taxCardAmount").textContent = t.set_aside == null ? "" : fmt(t.set_aside);
  $("#taxCard").hidden = false;
}

/* ---------- earlier months ---------- */
async function refreshHistory() {
  const months = await api("/api/history");
  const list = $("#historyList");
  list.innerHTML = "";
  $("#historySection").hidden = months.length === 0;
  for (const m of months) {
    const li = document.createElement("li");
    li.className = "history-month";
    li.innerHTML = `<h3></h3><dl class="history-grid"></dl>`;
    li.querySelector("h3").textContent = new Date(m.year, m.month - 1, 1)
      .toLocaleDateString(locale === "es" ? "es-US" : "en-US", { month: "long", year: "numeric" });
    // Same four numbers, same labels, same order as the board.
    for (const [key, value] of [["in", m.money_in], ["out", m.money_out],
                                ["left", m.net], ["set_aside", m.tax_set_aside]]) {
      if (value == null) continue;
      const cell = document.createElement("div");
      cell.className = `history-${key}`;
      cell.innerHTML = "<dt></dt><dd></dd>";
      cell.querySelector("dt").textContent = strings[key];
      const dd = cell.querySelector("dd");
      dd.textContent = fmt(value);
      dd.classList.toggle("positive", (key === "in" || key === "left") && value > 0);
      dd.classList.toggle("negative", key === "left" && value < 0);
      li.querySelector("dl").appendChild(cell);
    }
    list.appendChild(li);
  }
}

/* ---------- needs-review queue ---------- */
async function refreshReview() {
  const items = await api("/api/review");
  const list = $("#reviewList");
  reviewImageUrls.forEach((u) => URL.revokeObjectURL(u));
  reviewImageUrls = [];
  list.innerHTML = "";
  $("#reviewSection").hidden = items.length === 0;
  $("#reviewCount").textContent = items.length;
  for (const r of items) {
    const li = document.createElement("li");
    li.className = "review-item";
    li.innerHTML = `
      <div class="review-item-top">
        <img class="review-thumb" alt="" hidden />
        <div class="review-main">
          <div class="review-who"></div>
          <div class="review-note"></div>
        </div>
        <span class="review-amt"></span>
      </div>
      <div class="review-actions">
        <button class="btn btn-secondary review-discard"></button>
        <button class="btn btn-main review-open"></button>
      </div>`;
    const cat = categories.find((c) => c.code === r.draft.category_code);
    const readable = r.draft.amount > 0 || r.draft.merchant || r.draft.transcript;
    li.querySelector(".review-who").textContent = readable
      ? r.draft.merchant || r.draft.transcript || (cat ? catName(cat) : "")
      : strings.review_unreadable;
    li.querySelector(".review-amt").textContent =
      r.draft.amount > 0 ? fmt(r.draft.amount) : "";
    li.querySelector(".review-note").textContent = r.draft.note || "";
    const open = li.querySelector(".review-open");
    open.textContent = strings.review_open;
    open.onclick = () => openReviewSheet(r);
    const discard = li.querySelector(".review-discard");
    discard.textContent = strings.review_discard;
    discard.onclick = () => discardReceipt(r.receipt_id);
    if (r.has_image) loadReviewThumb(r.receipt_id, li.querySelector(".review-thumb"));
    list.appendChild(li);
  }
}

async function discardReceipt(id) {
  if (!confirm(strings.review_discard_confirm)) return false;
  try {
    await api(`/api/review/${id}/reject`, { method: "POST" });
    await refreshReview();
    return true;
  } catch {
    alert(strings.error);
    return false;
  }
}

async function loadReviewThumb(id, img) {

  try {
    const res = await fetch(`/api/review/${id}/image`, { headers: { "X-Suma": "1" } });
    if (!res.ok) return;
    const url = URL.createObjectURL(await res.blob());
    reviewImageUrls.push(url);
    img.src = url;
    img.hidden = false;
  } catch { /* no thumbnail, the text still works */ }
}

function openReviewSheet(r) {
  openSheet(null);
  sheetTarget = { review: r.receipt_id, draft: r.draft };
  $("#sheetTitle").textContent = strings.review_title;
  $("#reviewDirection").hidden = false;
  $("#direction").required = true;
  $("#categorySelect").disabled = true;
  $("#btnSave").disabled = true;
  const suggestion = r.draft.kind === "money_in" ? strings.add_money_in :
    r.draft.kind === "money_out" ? strings.add_money_out : strings.direction_pick;
  showSheetNote(suggestion, r.draft.transcript || r.draft.merchant || strings.direction, true);
  const f = $("#txnForm");
  if (r.draft.amount > 0) f.amount.value = r.draft.amount;
  if (r.draft.merchant) f.counterparty.value = r.draft.merchant;
  if (r.draft.date) f.txn_date.value = r.draft.date;
  f.is_business.checked = !!r.draft.is_business;
}

$("#direction").onchange = () => {
  const draft = sheetTarget.draft;
  txnKind = $("#direction").value;
  showSalesField(txnKind);
  const changed = Boolean(txnKind && draft.kind && draft.kind !== txnKind);
  $("#correctionLabel").hidden = !changed;
  $("#correctDirection").required = changed;
  $("#correctDirection").checked = false;
  $("#btnSave").disabled = !txnKind;
  $("#categorySelect").disabled = !txnKind;
  $("#btnSave").textContent = txnKind === "money_in" ? strings.review_confirm_in :
    txnKind === "money_out" ? strings.review_confirm_out : strings.save;
  fillCategorySelect(txnKind);
  const match = categories.find(c => c.code === draft.category_code);
  if (match && !changed && match.type === (txnKind === "money_in" ? "income" : "expense")) {
    $("#categorySelect").value = match.id;
  }
};

/* Fixing a saved entry: the sheet opens with its values. The direction
   (money in / out) stays as it was; saving sends the fix, and the
   original stays visible in the list, crossed out. */
function openEditSheet(t) {
  openSheet(t.kind);
  sheetTarget = { edit: t.id };
  $("#sheetTitle").textContent = fillIn(strings.edit_title,
    { kind: t.kind === "money_in" ? strings.add_money_in : strings.add_money_out });
  showSheetNote(strings.edit_lead, strings.edit_hint, false);
  $("#btnSave").textContent = strings.edit_save;
  const f = $("#txnForm");
  f.amount.value = t.amount;
  f.sales_tax.value = t.sales_tax;
  f.counterparty.value = t.counterparty;
  f.txn_date.value = t.txn_date;
  f.category_account_id.value = t.category_account_id;
  f.is_business.checked = t.is_business;
}

function showSheetNote(lead, text, canDiscard) {
  $("#sheetNoteLead").textContent = lead;
  $("#sheetNoteText").textContent = text;
  $("#btnSheetDiscard").hidden = !canDiscard;
  $("#sheetNote").hidden = false;
}

const fillIn = (s, vars) => s.replace(/\{(\w+)\}/g, (m, k) => vars[k] ?? m);

$("#btnSheetDiscard").onclick = async () => {
  if (sheetTarget?.review != null && await discardReceipt(sheetTarget.review)) {
    $("#txnSheet").close();
    sheetTarget = null;
  }
};

async function loadCategories() {
  categories = await api("/api/categories");
}

function fillCategorySelect(kind) {
  const sel = $("#categorySelect");
  sel.innerHTML = "";
  sel.setCustomValidity("");
  if (kind !== "money_in" || sheetTarget?.review != null) {
    // No default here: a hurried save would be filed under whatever came
    // first, and that lands in the tax export. The select is required, so
    // this empty choice blocks saving until a real one is picked.
    const prompt = new Option(strings.category_pick, "", true, true);
    prompt.disabled = true;
    sel.appendChild(prompt);
  }
  const want = kind === "money_in" ? "income" : "expense";
  for (const c of categories.filter(c => c.type === want)) {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = catName(c);
    sel.appendChild(opt);
  }
}

/* ---------- add-transaction sheet ---------- */
function showSalesField(kind) {
  const f = $("#txnForm");
  $("#salesTaxLabel").hidden = f.sales_tax.disabled = kind !== "money_in";
  f.sales_tax.value = "";
}

$("#txnForm").sales_tax.oninput = e => {
  if (e.target.valueAsNumber > 0) $("#txnForm").is_business.checked = true;
};

function openSheet(kind) {
  submissionId = crypto.randomUUID();
  $("#reviewDirection").hidden = true;
  $("#direction").required = $("#correctDirection").required = false;
  $("#correctionLabel").hidden = true;
  $("#categorySelect").disabled = $("#btnSave").disabled = false;
  txnKind = kind;
  sheetTarget = null;  // a new entry unless the caller says otherwise
  $("#sheetTitle").textContent =
    kind === "money_in" ? strings.add_money_in : strings.add_money_out;
  $("#sheetNote").hidden = true;
  $("#btnSheetDiscard").hidden = true;
  $("#btnSave").textContent = strings.save;
  fillCategorySelect(kind);
  const f = $("#txnForm");
  f.reset();
  showSalesField(kind);
  f.txn_date.value = new Date().toISOString().slice(0, 10);
  $("#txnSheet").showModal();
}

// The browser's own "select an item" bubble would be in the phone's language,
// not the app's; say it with our words instead.
$("#categorySelect").addEventListener("invalid", (e) =>
  e.target.setCustomValidity(strings.category_required));
$("#categorySelect").addEventListener("change", (e) => e.target.setCustomValidity(""));

$("#btnIn").onclick = () => openSheet("money_in");
$("#btnOut").onclick = () => openSheet("money_out");
$("#btnCancel").onclick = () => $("#txnSheet").close();

$("#txnForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const values = {
    txn_date: f.txn_date.value,
    amount: f.amount.value,
    sales_tax: txnKind === "money_in" ? f.sales_tax.value || "0" : "0",
    category_account_id: Number(f.category_account_id.value),
    counterparty: f.counterparty.value,
    is_business: f.is_business.checked,
  };
  if (Number(values.sales_tax) > 0 && (!values.is_business || Number(values.sales_tax) >= Number(values.amount))) {
    alert(strings.sales_invalid);
    return;
  }
  const save = $("#btnSave");
  save.disabled = true;  // a double tap must not save twice
  try {
    if (sheetTarget?.review != null) {
      // Confirming a captured receipt: post it and clear it from the queue.
      await api(`/api/review/${sheetTarget.review}/confirm`, {
        method: "POST",
        body: JSON.stringify({ ...values, kind: txnKind, correct_direction: $("#correctDirection").checked }),
      });
    } else if (sheetTarget?.edit != null) {
      await api(`/api/transactions/${sheetTarget.edit}/correct`, {
        method: "POST",
        body: JSON.stringify(values),
      });
    } else {
      await api("/api/transactions", {
        method: "POST",
        body: JSON.stringify({ submission_id: submissionId, kind: txnKind, ...values }),
      });
    }
    $("#txnSheet").close();
    sheetTarget = null;
    await refreshAll();
  } catch (err) {
    alert(strings.error);
    if (err.status === 409) {  // handled elsewhere meanwhile; retrying can't work
      $("#txnSheet").close();
      sheetTarget = null;
      await refreshAll().catch(() => {});
    }
  } finally {
    save.disabled = false;
  }
});

/* ---------- quick text capture ---------- */
// The line under the capture buttons; red only for an error (bad news only).
function setStatus(text, isError = false) {
  $("#quickStatus").textContent = text;
  $("#quickStatus").classList.toggle("is-error", isError);
}

let captureSource = "text";
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
$("#dictate").hidden = !Recognition;
$("#dictate").onclick = () => {
  if (!Recognition || !confirm(strings.voice_notice)) return;
  const recognition = new Recognition();
  recognition.lang = locale === "es" ? "es-US" : "en-US";
  recognition.onresult = e => {
    $("#quickText").value = e.results[0][0].transcript;
    captureSource = "voice";
    setStatus(strings.captured_review);
  };
  recognition.onerror = () => setStatus(strings.voice_error, true);
  recognition.onend = () => $("#dictate").disabled = false;
  $("#dictate").disabled = true;
  recognition.start();
};
$("#quickText").oninput = () => captureSource = "text";

$("#quickForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("#quickText");
  if (!input.value.trim() || input.disabled) return;
  input.disabled = true;
  setStatus("…");
  try {
    const r = await api("/api/capture/text", {
      method: "POST",
      body: JSON.stringify({ text: input.value, locale, source: captureSource }),
    });
    input.value = "";
    captureSource = "text";
    setStatus(strings.captured_review);
    await refreshReview();
    openReviewSheet({ receipt_id: r.receipt_id, draft: r });
  } catch {
    setStatus(strings.error, true);
  } finally {
    input.disabled = false;
  }
});

/* ---------- receipt photo ---------- */
const PHOTO_MAX_EDGE = 1600;  // plenty to read a receipt

/* Phone photos run 3–12 MB. Re-encoding at a readable size uploads fast on a
   phone connection, stays under the reader's size limit, turns formats the
   server doesn't take (iPhone HEIC, WebP) into JPEG, and drops hidden photo
   data such as location. */
async function shrinkPhoto(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const scale = Math.min(1, PHOTO_MAX_EDGE / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.naturalWidth * scale);
    canvas.height = Math.round(img.naturalHeight * scale);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";  // JPEG has no transparency; see-through turns white, not black
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return await new Promise((done) => canvas.toBlob((b) => done(b || file), "image/jpeg", 0.85));
  } catch {
    return file;  // this browser can't open it; the server says whether it can
  } finally {
    URL.revokeObjectURL(url);
  }
}

$("#btnPhoto").onclick = () => $("#photoInput").click();

$("#photoInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = "";  // so the same photo can be chosen again
  if (!file) return;
  const btn = $("#btnPhoto");
  btn.disabled = true;
  $("#btnPhotoLabel").textContent = strings.photo_reading;
  setStatus("");
  try {
    const photo = await shrinkPhoto(file);
    const form = new FormData();
    form.append("file", photo, photo === file ? file.name : "receipt.jpg");
    const r = await api("/api/capture/photo", {
      method: "POST", body: form, headers: { "X-Suma": "1" },
    });
    setStatus(strings.captured_review);
    await refreshReview();
    openReviewSheet({ receipt_id: r.receipt_id, draft: r });
  } catch (err) {
    alert(err.status === 413 || err.status === 415 ? strings.photo_unusable : strings.error);
  } finally {
    btn.disabled = false;
    $("#btnPhotoLabel").textContent = strings.photo;
  }
});

/* ---------- language choice ---------- */
async function applyLanguage(next) {
  locale = next;
  localStorage.setItem("suma_locale", locale);
  await loadLocale();
}

$("#languages").onchange = async e => {
  explicitChoice = true;
  $("#authStatus").textContent = "";
  await applyLanguage(e.target.value);
};

$("#langToggle").onclick = async () => {
  const next = locale === "es" ? "en" : "es";
  $("#langToggle").disabled = true;
  try {
    await api("/api/auth/locale", { method: "PATCH", body: JSON.stringify({ locale: next }) });
    await applyLanguage(next);
    await refreshAll();
  } catch { alert(strings.error); }
  finally { $("#langToggle").disabled = false; }
};

/* ---------- beta access ---------- */
function showAccess() {
  $("#books").hidden = true;
  $("#access").hidden = false;
  $("#emailLabel").hidden = $("#email").disabled = Boolean(accessToken);
  $("#passwordHint").hidden = $("#backLogin").hidden = !accessToken;
  $("#forgot").hidden = $("#invite").hidden = Boolean(accessToken);
  $("#password").autocomplete = accessToken ? "new-password" : "current-password";
  $("#accessTitle").dataset.i18n = accessToken ? "set_password" : "welcome";
  $("#login").dataset.i18n = accessToken ? "password_save" : "login";
}

async function authenticate(action) {
  const email = $("#email");
  if (!accessToken && !email.reportValidity()) return;
  // Signing in on a new device must not overwrite the account preference.
  const body = action === "login" && !explicitChoice ? {} : { locale };
  if (accessToken) body.token = accessToken;
  else body.email = email.value.trim();
  if (action !== "link") body.password = $("#password").value;
  const buttons = $("#signIn").querySelectorAll("button");
  buttons.forEach(b => b.disabled = true);
  $("#authStatus").textContent = "";
  try {
    await api("/api/auth/" + action, { method: "POST", body: JSON.stringify(body) });
    if (action === "link") $("#authStatus").textContent = strings.link_sent;
    else location.reload();
  } catch (error) {
    $("#authStatus").textContent = error.status === 429 ? strings.wait : strings.login_error;
  } finally {
    buttons.forEach(b => b.disabled = false);
  }
}

$("#signIn").onsubmit = e => {
  e.preventDefault();
  authenticate(accessToken ? "set-password" : "login");
};
$("#forgot").onclick = $("#invite").onclick = () => authenticate("link");
$("#backLogin").onclick = () => location.reload();
$("#logout").onclick = async () => {
  try {
    await api("/api/auth/logout", { method: "POST" });
    location.reload();
  } catch { alert(strings.error); }
};

(async function init() {
  showAccess();
  await loadLocale();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  if (accessToken) return;
  try {
    const account = await api("/api/auth/me");
    if (supported(account.locale) && (account.locale !== locale || savedLocale !== account.locale)) {
      await applyLanguage(account.locale);
    }
    $("#langToggle").hidden = false;
    $("#access").hidden = true;
    $("#books").hidden = false;
    await loadCategories();
    await refreshAll();
  } catch (err) {
    if (err.status !== 401) alert(strings.error);
  }
})();

$("#exportYear").value = new Date().getFullYear();
document.querySelectorAll("[data-download]").forEach(button => {
  button.onclick = async () => {
    const year = $("#exportYear");
    const file = button.dataset.download;
    const annual = file.endsWith(".csv");
    if (annual && !year.reportValidity()) return;
    const selected = year.value;
    button.disabled = true;
    $("#downloadError").textContent = "";
    try {
      const res = await fetch("/api/export/" + file + (annual ? "?year=" + selected : ""));
      if (res.status === 401) return location.reload();
      if (!res.ok) throw new Error("download");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = annual ? selected + "-" + file : "suma.zip";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    } catch {
      $("#downloadError").textContent = strings.download_failed;
    } finally {
      button.disabled = false;
    }
  };
});

$("#closeForm").onsubmit = async event => {
  event.preventDefault();
  if (!confirm(strings.close_confirm)) return;
  const password = $("#closePassword");
  try {
    await api("/api/auth/close", {
      method: "POST", body: JSON.stringify({ password: password.value }),
    });
    $("#books").hidden = true;
    alert(strings.closed);
    location.reload();
  } catch (err) {
    $("#closeStatus").textContent = err.status === 429 ? strings.wait : strings.close_failed;
  } finally {
    password.value = "";
  }
};

async function openDetails(board, kind, label) {
  try {
    const rows = await api(`/api/dashboard/details?year=${board.year}&month=${board.month}`);
    const list = $("#detailsList");
    list.replaceChildren();
    $("#detailsTitle").textContent = strings[label];
    for (const row of rows) {
      if (kind && row.kind !== kind) continue;
      const category = categories.find(c => c.id === row.category_account_id);
      const li = document.createElement("li");
      li.className = "txn";
      const text = document.createElement("div");
      text.className = "txn-main";
      text.textContent = row.counterparty || (category ? catName(category) : "");
      const date = document.createElement("div");
      date.className = "txn-meta";
      date.textContent = localDate(row.txn_date).toLocaleDateString(locale === "es" ? "es-US" : "en-US");
      text.appendChild(date);
      const value = document.createElement("strong");
      value.className = row.kind === "money_in" ? "positive" : "";
      value.textContent = fmt(row.contribution);
      li.append(text, value);
      list.appendChild(li);
    }
    $("#detailsHint").textContent = list.children.length ? strings.detail_hint : strings.detail_empty;
    $("#monthDetails").showModal();
  } catch { alert(strings.error); }
}
