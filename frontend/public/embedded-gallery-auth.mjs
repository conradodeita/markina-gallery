const panel = document.querySelector("[data-embed-auth]");
const detailsForm = document.querySelector("#embed-details");
const codeForm = document.querySelector("#embed-code");
const enterForm = document.querySelector("#embed-enter");
const status = document.querySelector("#embed-status");
const nameInput = document.querySelector("#embed-name");
const phoneInput = document.querySelector("#embed-phone");
const otpInput = document.querySelector("#embed-otp");
const resendButton = document.querySelector("#embed-resend");
const restartButton = document.querySelector("#embed-restart");
const handoffInput = enterForm.elements.namedItem("handoff");

let challengeId = "";
let busy = false;
let handoffDeadline = 0;

function setBusy(value) {
  busy = value;
  panel.setAttribute("aria-busy", String(value));
  for (const control of [nameInput, phoneInput, detailsForm.querySelector("button"), otpInput, resendButton]) {
    control.disabled = value;
  }
}

async function send(operation, body) {
  const response = await fetch(`${panel.dataset.api}/${operation}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "omit",
    cache: "no-store",
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error("O pedido não pôde ser concluído.");
  return response.json();
}

function mobilePhone(value) {
  const digits = value.replace(/\D/g, "");
  const local = digits.length === 13 && digits.startsWith("55") ? digits.slice(2) : digits;
  return /^\d{2}9\d{8}$/.test(local) ? `+55${local}` : null;
}

async function requestOtp() {
  if (busy) return;
  const fullName = nameInput.value.trim();
  const phone = mobilePhone(phoneInput.value);
  if (fullName.length < 3 || !phone) {
    detailsForm.hidden = false;
    restartButton.hidden = true;
    status.textContent = !phone ? "Informe o DDD e o celular com nove dígitos." : "Informe o nome completo.";
    (phone ? nameInput : phoneInput).focus();
    return;
  }
  status.textContent = "Solicitando código…";
  setBusy(true);
  try {
    const result = await send("challenge", { full_name: fullName, phone });
    if (typeof result.challenge_id !== "string" || !result.challenge_id) throw new Error();
    challengeId = result.challenge_id;
    detailsForm.hidden = true;
    restartButton.hidden = true;
    codeForm.hidden = false;
    otpInput.value = "";
    status.textContent = "Se os dados puderem receber acesso, enviaremos um código pelo WhatsApp.";
  } catch {
    status.textContent = "Não foi possível solicitar o código. Tente novamente ou abra a galeria pelo link direto.";
  } finally {
    setBusy(false);
    if (!codeForm.hidden) otpInput.focus();
  }
}

function showExpired() {
  enterForm.hidden = true;
  handoffInput.disabled = true;
  handoffInput.value = "";
  handoffDeadline = 0;
  restartButton.hidden = false;
  status.textContent = "O tempo para continuar expirou. Solicite um novo código ou abra a galeria pelo link direto.";
}

async function verifyOtp() {
  if (busy || codeForm.hidden || !/^\d{6}$/.test(otpInput.value)) return;
  status.textContent = "Validando código…";
  setBusy(true);
  try {
    const result = await send("verify", { challenge_id: challengeId, code: otpInput.value });
    if (typeof result.handoff !== "string" || !result.handoff
      || !Number.isFinite(result.expires_in) || result.expires_in <= 0) throw new Error();
    otpInput.value = "";
    codeForm.hidden = true;
    handoffInput.value = result.handoff;
    handoffInput.disabled = false;
    handoffDeadline = Date.now() + result.expires_in * 1000;
    enterForm.hidden = false;
    status.textContent = "Código validado. Toque em Continuar para a galeria se ela não abrir.";
    window.setTimeout(showExpired, result.expires_in * 1000);
    try {
      enterForm.requestSubmit();
    } catch {
      // Mesmo se a navegação automática falhar, o botão permite tentar com um gesto explícito.
    }
  } catch {
    otpInput.value = "";
    status.textContent = "O código expirou ou não pôde ser validado. Confira o código ou solicite outro.";
  } finally {
    setBusy(false);
    if (!codeForm.hidden) otpInput.focus();
  }
}

async function resendOtp() {
  if (busy || codeForm.hidden) return;
  setBusy(true);
  status.textContent = "Solicitando novo código…";
  try {
    await send("resend", { challenge_id: challengeId });
    otpInput.value = "";
    status.textContent = "Se os dados puderem receber acesso, enviaremos um novo código pelo WhatsApp.";
  } catch {
    status.textContent = "Não foi possível reenviar o código agora. Tente novamente mais tarde.";
  } finally {
    setBusy(false);
    otpInput.focus();
  }
}

detailsForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void requestOtp();
});
codeForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void verifyOtp();
});
otpInput.addEventListener("input", () => {
  otpInput.value = otpInput.value.replace(/\D/g, "").slice(0, 6);
  void verifyOtp();
});
resendButton.addEventListener("click", () => void resendOtp());
restartButton.addEventListener("click", () => void requestOtp());
enterForm.addEventListener("submit", (event) => {
  if (!handoffDeadline || Date.now() >= handoffDeadline) {
    event.preventDefault();
    showExpired();
  }
});
detailsForm.hidden = false;
