export async function requestPhotographerEmailRecovery(email: string): Promise<string> {
  const response = await fetch("/api/auth/photographer-signup/recovery/email-link", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify({ email }),
  });
  if (!response.ok) throw new Error("Recuperação indisponível.");
  const result = await response.json();
  return result.message;
}
