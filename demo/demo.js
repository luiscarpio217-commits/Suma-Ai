// Preview-only adapter. The app owns password setup, login, logout and books.
const postDemo = path => api("/api/demo/" + path, { method: "POST" });
const title = key => {
  $("#accessTitle").dataset.i18n = key;
  $("#accessTitle").textContent = strings[key] || "";
};

function mode(page) {
  $("#join").hidden = page !== "join";
  $("#inbox").hidden = page !== "inbox";
  $("#signIn").hidden = page === "inbox" || page === "join";
  $("#languages").hidden = page === "inbox";
  $("#demoStatus").textContent = "";
  title({join:"demo_create", inbox:"demo_check", login:"welcome", setup:"set_password"}[page]);
}

async function requestInvite(event) {
  event.preventDefault();
  const button = event.submitter || event.currentTarget;
  button.disabled = true;
  try {
    const email = $("#demoEmail").value;
    await api("/api/auth/link", {method:"POST", body:JSON.stringify({email, locale})});
    $("#recipient").textContent = email;
    mode("inbox");
    $("#openInvite").focus();
  } catch (error) {
    $("#demoStatus").textContent = error.status === 429 ? strings.wait : strings.error;
  } finally { button.disabled = false; }
}

$("#join").onsubmit = requestInvite;
$("#forgot").onclick = $("#resend").onclick = requestInvite;
$("#returning").onclick = () => mode("login");
$("#invite").onclick = () => mode("join");
$("#openInvite").onclick = async () => {
  $("#openInvite").disabled = true;
  try {
    const message = await postDemo("message");
    // Change the query to load the actual password setup screen.
    const destination = "/signup?step=password";
    location.replace(destination + "#" + new URLSearchParams(message));
  } catch {
    $("#demoStatus").textContent = strings.demo_expired;
    $("#openInvite").disabled = false;
  }
};
$("#restartDemo").onclick = async () => {
  $("#restartDemo").disabled = true;
  try {
    await api("/api/auth/logout", {method:"POST"});
    await postDemo("address?fresh=true");
    sessionStorage.removeItem("demo_entered");
    location.replace("/signup");
  } catch {
    $("#restartDemo").disabled = false;
    alert(strings.error);
  }
};

if (accessToken) {
  mode("setup");
  $("#passwordHint").dataset.i18n = "demo_password";
} else {
  mode(sessionStorage.getItem("demo_entered") ? "login" : "join");
}
new MutationObserver(() => {
  if (!$("#books").hidden) sessionStorage.setItem("demo_entered", "yes");
}).observe($("#books"), {attributes:true, attributeFilter:["hidden"]});

postDemo("address").then(({email}) => {
  $("#demoEmail").value = $("#email").value = email;
  $("#email").readOnly = true;
  $("#sendInvite").disabled = false;
}).catch(() => { $("#demoStatus").textContent = strings.error; });
