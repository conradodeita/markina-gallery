"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { ConfirmDialog, MarkinaButton } from "../../ui-kit";

type Preview = { client: string; selected_count: number; intent_id: string; fingerprint: string;
  channels: Array<{ channel: string; available: boolean; title: string; body: string }> };
type Receipt = { event_id: string; deliveries: Array<{ channel: string; status: string }> };
const statuses: Record<string, string> = { queued: "Na fila", processing: "Em processamento",
  accepted: "Aceito pelo canal", cancelled: "Cancelado", failed: "Falhou", expired: "Expirado", unknown: "Resultado incerto" };

export function SelectionReminder({ clientId, galleryId }: { clientId: string; galleryId: string }) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const guard = useRef(false);
  const path = `/api/admin/clients/${encodeURIComponent(clientId)}/selections/${encodeURIComponent(galleryId)}/reminder`;

  async function request(kind: "preview" | "confirm" | "status") {
    if (guard.current) return;
    if (kind === "preview" && uncertain && preview) { setReviewOpen(true); return; }
    guard.current = true; setBusy(true); setMessage("");
    let definitiveRefusal = false;
    try {
      const response = await fetch(kind === "status" ? `${path}?event_id=${encodeURIComponent(receipt!.event_id)}` : path, {
        method: kind === "confirm" ? "POST" : "GET", credentials: "same-origin", cache: "no-store",
        headers: kind === "confirm" ? { "Content-Type": "application/json" } : undefined,
        body: kind === "confirm" ? JSON.stringify({ intent_id: preview!.intent_id, fingerprint: preview!.fingerprint }) : undefined,
      });
      const data = await response.json();
      if (!response.ok) {
        if (response.status === 409) {
          definitiveRefusal = true; setPreview(null); setReviewOpen(false); setUncertain(false);
        }
        throw new Error(typeof data.detail === "string" ? data.detail : "Não foi possível consultar o lembrete.");
      }
      if (kind === "preview") { setPreview(data); setReviewOpen(true); setUncertain(false); }
      else { setReceipt(data); setPreview(null); setReviewOpen(false); setUncertain(false); }
    } catch (error) {
      if (kind === "confirm" && !definitiveRefusal) setUncertain(true);
      setMessage(error instanceof Error ? error.message : "Resposta não confirmada. Consulte novamente usando a mesma solicitação.");
    } finally { guard.current = false; setBusy(false); }
  }
  const available = preview?.channels.filter((c) => c.available) ?? [];
  return <div className="dashboard-actions">
    <MarkinaButton variant="secondary" disabled={busy || (!!preview && reviewOpen)} onClick={() => void request("preview")}>{uncertain ? "Retomar solicitação" : "Enviar lembrete"}</MarkinaButton>
    {preview && !available.length ? <div role="status">Nenhum canal habilitado e disponível para este cliente. <Link href="/admin/notifications#open_selection_reminder">Configurar lembrete em Notificações</Link><MarkinaButton variant="secondary" onClick={() => setPreview(null)}>Fechar</MarkinaButton></div> : null}
    <ConfirmDialog open={!!preview && reviewOpen && available.length > 0} title="Enviar lembrete de seleção?"
      detail={preview ? `${preview.client} · ${preview.selected_count} foto(s). ${preview.channels.map((c) => c.available
        ? `${c.channel === "push" ? "Push" : "WhatsApp"}: ${c.title} ${c.body}`
        : `${c.channel === "push" ? "Push" : "WhatsApp"}: indisponível, não será enviado.`).join(" ")}` : ""}
      confirmLabel={busy ? "Registrando…" : "Confirmar envio"} onConfirm={() => void request("confirm")}
      onCancel={() => { if (!guard.current) { setReviewOpen(false); if (!uncertain) setPreview(null); } }} />
    {receipt ? <div role="status"><p>Solicitação registrada. {receipt.deliveries.map((d, i) => <span key={`${d.channel}-${i}`}>{d.channel === "push" ? "Push" : "WhatsApp"}: {statuses[d.status] ?? "Estado desconhecido"}. </span>)}</p><MarkinaButton variant="secondary" disabled={busy} onClick={() => void request("status")}>Atualizar estado do lembrete</MarkinaButton></div> : null}
    {message ? <p role="alert">{message}</p> : null}
  </div>;
}
