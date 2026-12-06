"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

import { CreditShortfallNotice } from "./credits/credit-shortfall-notice";
import {
  MarkinaLink,
  MetricCard,
  PageHeading,
  StatusBadge,
  SurfaceCard,
  SystemState,
} from "../ui-kit";
import { OverviewIcon } from "./overview-icon";
import styles from "./overview.module.css";

type Summary = {
  storage: {
    photo_count: number;
    bytes: number | null;
    available: boolean;
  };
  counts: {
    clients: number;
    parent_galleries: number;
    derived_galleries: number;
    imports: Record<string, number>;
    folders_with_active_imports: number;
    photos_in_folders_with_active_imports: number;
    folders_preparing?: number;
    folders_released?: number;
  };
  recent_galleries: Array<{
    id: string;
    name: string;
    active: boolean;
    event_name?: string | null;
    cover_preview_url?: string | null;
  }>;
  recent_selections?: Array<{
    scope_id: string;
    client: { id: string; name: string };
    gallery: { id: string; name: string };
    parent_gallery: { id: string; name: string };
    selected_count: number;
    selection_started_at: string | null;
    last_selected_at: string;
  }>;
};

type CreditWallet = {
  mode: "finite" | "unmetered";
  available_credits: number | null;
  reserved_credits: number;
  pending_operations: number;
  recent_consumed_credits: number;
  recent_period_days: number;
  can_upload_content: boolean;
};

type CreditEntry = {
  id: string;
  type: string;
  delta: number;
  source_reference: string | null;
  description: string | null;
  created_at: string;
};

function OverviewMetric({ icon, ...metric }: Parameters<typeof MetricCard>[0] & { icon: string }) {
  return <MetricCard {...metric} icon={<OverviewIcon name={icon} />} />;
}

function RecentGalleryCover({ url, name }: { url?: string | null; name: string }) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  if (!url || state === "failed") {
    return <p><OverviewIcon name="collections" /><span>{url ? "Capa indisponível" : "Sem capa"}</span></p>;
  }
  return (
    <>
      <Image
        src={`/api${url}`}
        alt={`Capa de ${name}`}
        fill
        unoptimized
        loading="lazy"
        decoding="async"
        className={styles.galleryImage}
        onLoad={() => setState("ready")}
        onError={() => setState("failed")}
      />
      {state === "loading" && <p role="status"><OverviewIcon name="collections" /><span>Carregando capa…</span></p>}
    </>
  );
}

function creditEntryLabel(type: string): string {
  return {
    owner_grant: "Créditos concedidos",
    grant_revocation: "Créditos revogados",
    purchase: "Compra de créditos",
    upload_consumption: "Upload de foto",
    purchase_reversal: "Estorno de compra",
    correction: "Correção de saldo",
  }[type] ?? "Movimentação de créditos";
}

function formatCreditDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Data indisponível" : date.toLocaleString("pt-BR");
}

function selectionStartedLabel(value: string | null): string {
  if (!value) return "Horário não registrado";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Horário não registrado"
    : date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function formatStorage(bytes: number | null, available: boolean) {
  if (!available || bytes === null) return "Indisponível";
  const gibibyte = 1024 ** 3;
  const unit = bytes >= gibibyte ? "GB" : "MB";
  const divisor = unit === "GB" ? gibibyte : 1024 ** 2;
  const value = bytes === 0 ? 0 : bytes / divisor;
  return `${new Intl.NumberFormat("pt-BR", {
    maximumFractionDigits: 1,
  }).format(value)} ${unit}`;
}

export default function AdminPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [failed, setFailed] = useState(false);
  const [storage, setStorage] = useState<Pick<Summary["storage"], "bytes" | "available"> | null>(null);
  const [storageState, setStorageState] = useState<"loading" | "ready" | "failed">("loading");
  const [wallet, setWallet] = useState<CreditWallet | null>(null);
  const [creditEntries, setCreditEntries] = useState<CreditEntry[]>([]);
  const [walletState, setWalletState] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/admin/validation-summary?include_storage=false", { credentials: "same-origin", signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        setSummary(await response.json());
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setFailed(true);
      });

    fetch("/api/admin/photo-storage-summary", {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const result = await response.json() as Partial<Summary["storage"]>;
        if (typeof result.available !== "boolean"
          || (result.bytes !== null && (typeof result.bytes !== "number" || !Number.isSafeInteger(result.bytes) || result.bytes < 0))) throw new Error();
        return { bytes: result.bytes, available: result.available };
      })
      .then((result) => {
        setStorage(result);
        setStorageState("ready");
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setStorageState("failed");
      });

    fetch("/api/admin/credits/wallet", {
      credentials: "same-origin",
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error();
        return response.json() as Promise<{ wallet: CreditWallet; entries: CreditEntry[] }>;
      })
      .then((result) => {
        setWallet(result.wallet);
        setCreditEntries(result.entries);
        setWalletState("ready");
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setWalletState("failed");
      });
    return () => controller.abort();
  }, []);
  if (failed)
    return (
      <SystemState
        tone="error"
        title="Acesso administrativo indisponível"
        detail="Não foi possível carregar os dados. Recarregue a página para tentar novamente."
      />
    );
  if (!summary)
    return (
      <SystemState
        tone="loading"
        title="Preparando seu painel"
        detail="Consultando suas galerias e operações."
      />
    );
  const activeImportFolders = summary.counts.folders_with_active_imports;
  const photosInActiveImportFolders =
    summary.counts.photos_in_folders_with_active_imports;
  return (
    <div className={styles.overview}>
      <div className={styles.intro}>
        <PageHeading
          eyebrow="Visão geral"
          title="Seu próximo passo está à vista."
          detail="Acompanhe as galerias, conclua as pastas que estão em preparação e mantenha cada entrega no ritmo certo."
          actions={
            <>
              <MarkinaLink href="/admin/galleries" variant="secondary">
                <OverviewIcon name="folder_open" /> Ver galerias
              </MarkinaLink>
              <MarkinaLink href="/admin/galleries/new"><OverviewIcon name="add" /> Nova galeria</MarkinaLink>
            </>
          }
        />
      </div>
      <section className={styles.metrics} aria-label="Indicadores operacionais">
        <OverviewMetric
          icon="public"
          label="Galerias públicas"
          value={summary.counts.parent_galleries}
          detail="eventos sob seu controle"
        />
        <OverviewMetric
          icon="group"
          label="Clientes"
          value={summary.counts.clients}
          detail="cadastros no sistema"
          tone="success"
        />
        <OverviewMetric
          icon="drive_folder_upload"
          label="Pastas com importação ativa"
          value={activeImportFolders}
          detail={`${photosInActiveImportFolders} ${photosInActiveImportFolders === 1 ? "foto nas" : "fotos nas"} pastas ativas`}
          tone={activeImportFolders ? "warning" : "success"}
        />
        <OverviewMetric
          icon="folder_shared"
          label="Pastas liberadas"
          value={summary.counts.folders_released ?? 0}
          detail="visíveis a clientes autorizadas"
          tone="success"
        />
        <OverviewMetric
          icon="collections"
          label="Armazenamento de fotos"
          value={storageState === "loading" ? <span role="status">Calculando…</span>
            : formatStorage(storage?.bytes ?? null, storageState === "ready" && Boolean(storage?.available))}
          detail={`${summary.storage.photo_count} ${
            summary.storage.photo_count === 1 ? "foto" : "fotos"
          }`}
          tone={storageState === "loading" || storage?.available ? "neutral" : "warning"}
        />
      </section>
      <div className={styles.operations}>
        <section className={styles.publication} aria-labelledby="overview-publication">
          <div className={styles.operationalHeading}>
            <div className={styles.sectionIcon}><OverviewIcon name="checklist_rtl" /></div>
            <div>
              <h2 id="overview-publication">Atenção agora · Ritual de publicação</h2>
              <p className="dashboard-section-detail">
                Uma ordem simples para evitar liberar fotos incompletas.
              </p>
            </div>
          </div>
          <ol className="task-steps">
            <li>
              <b>1</b>
              <div>
                <strong>Contextualize a galeria</strong>
                <small>
                  Confira identidade, prazo e mensagem antes de adicionar fotos.
                </small>
              </div>
            </li>
            <li>
              <b>2</b>
              <div>
                <strong>Prepare uma pasta completa</strong>
                <small>
                  Envie JPEGs e revise as prévias antes de disponibilizar.
                </small>
              </div>
            </li>
            <li>
              <b>3</b>
              <div>
                <strong>Libere para as clientes certas</strong>
                <small>
                  Vincule clientes e publique somente a rodada concluída.
                </small>
              </div>
            </li>
          </ol>
        </section>
        <section className={styles.recent} aria-labelledby="overview-recent">
          <div className={styles.recentHeading}>
            <div className={styles.operationalHeading}>
              <div className={styles.sectionIcon}><OverviewIcon name="history" /></div>
              <h2 id="overview-recent">Acesso recente · Galerias recentes</h2>
            </div>
            <MarkinaLink href="/admin/galleries" variant="quiet">
              Todas →
            </MarkinaLink>
          </div>
          {summary.recent_galleries.length ? (
            <div className={styles.galleryGrid}>
              {summary.recent_galleries.map((gallery) => (
                <article key={gallery.id} className={styles.galleryCard}>
                  <div className={styles.galleryPreview}>
                    <StatusBadge tone={gallery.active ? "success" : "danger"}>{gallery.active ? "Ativa" : "Bloqueada"}</StatusBadge>
                    <RecentGalleryCover key={gallery.cover_preview_url} url={gallery.cover_preview_url} name={gallery.name} />
                  </div>
                  <div className={styles.galleryDetails}>
                    <MarkinaLink href={`/admin/galleries/sources/${gallery.id}`} variant="quiet">
                      {gallery.name}<OverviewIcon name="arrow_forward" />
                    </MarkinaLink>
                    <small>{gallery.event_name || "Galeria pública"}</small>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <SystemState
              title="Ainda não há galerias"
              detail="Comece criando uma Galeria pública e vinculando uma cliente."
            />
          )}
          <div className="dashboard-open-selections">
            <div className="section-heading">
              <div>
                <h3>Clientes com seleção em andamento</h3>
                <p className="dashboard-section-detail">Horários exibidos no fuso local deste dispositivo.</p>
              </div>
            </div>
            {summary.recent_selections?.length ? (
              <div className="dashboard-recent">
                {summary.recent_selections.map((selection) => {
                  const params = new URLSearchParams({
                    client_id: selection.client.id,
                    parent_gallery_id: selection.parent_gallery.id,
                  });
                  const anchor = `open-selection-${selection.scope_id}-${selection.client.id}`;
                  return (
                    <div key={`${selection.scope_id}:${selection.client.id}`}>
                      <div>
                        <MarkinaLink
                          href={`/admin/payments?${params.toString()}#${anchor}`}
                          variant="quiet"
                        >
                          {selection.client.name}
                        </MarkinaLink>
                        <small>{selection.gallery.name} · {selection.parent_gallery.name}</small>
                        <small>{selection.selected_count} foto(s) · Iniciada em {selectionStartedLabel(selection.selection_started_at)}</small>
                      </div>
                      <StatusBadge tone="neutral">Em andamento</StatusBadge>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="dashboard-section-detail">Nenhuma cliente está selecionando fotos agora.</p>
            )}
          </div>
        </section>
      </div>
      <section className={styles.wallet} aria-labelledby="overview-wallet-title">
        <div className="section-heading">
          <div>
            <h2 id="overview-wallet-title">Carteira de créditos</h2>
            <p className="dashboard-section-detail">Saldo, uso recente e operações de upload desta conta.</p>
          </div>
          <MarkinaLink href="/admin/credits" variant="quiet">Ver carteira →</MarkinaLink>
        </div>
        {walletState === "loading" ? (
          <SystemState tone="loading" title="Consultando carteira" detail="Os dados operacionais continuam disponíveis enquanto o saldo é consultado." />
        ) : walletState === "failed" || !wallet ? (
          <SystemState tone="error" title="Saldo indisponível" detail="Não foi possível consultar a carteira. As métricas operacionais acima continuam disponíveis; o saldo não foi tratado como zero." />
        ) : (
          <>
            <div className={styles.walletMetrics}>
              <MetricCard
                label="Créditos disponíveis"
                value={wallet.mode === "unmetered" ? "Ilimitado" : wallet.available_credits ?? "Indisponível"}
                detail={wallet.mode === "unmetered" ? "Conta do proprietário sem limite" : "Saldo informado pela API da carteira"}
              />
              <MetricCard
                label={`Consumo nos últimos ${wallet.recent_period_days} dias`}
                value={wallet.recent_consumed_credits}
                detail={wallet.mode === "unmetered" ? "Sua conta não recebe débito por uploads" : "Créditos usados em novos JPEGs de conteúdo"}
              />
              <MetricCard
                label="Uploads pendentes"
                value={wallet.pending_operations}
                detail={wallet.mode === "unmetered" ? "Operações aguardando conclusão" : `${wallet.reserved_credits} crédito(s) reservado(s)`}
                tone={wallet.pending_operations ? "warning" : "neutral"}
              />
            </div>
            {wallet.mode === "finite" && !wallet.can_upload_content ? (
              <CreditShortfallNotice generic />
            ) : null}
            <SurfaceCard>
              <div className="section-heading">
                <div><p className="eyebrow">Atividade financeira</p><h3>Movimentações recentes</h3></div>
              </div>
              {creditEntries.length ? (
                <div className="dashboard-credit-entries">
                  {creditEntries.slice(0, 5).map((entry) => (
                    <div key={entry.id}>
                      <div>
                        <strong>{entry.description || creditEntryLabel(entry.type)}</strong>
                        <small>{creditEntryLabel(entry.type)} · {formatCreditDate(entry.created_at)}</small>
                        {entry.source_reference ? <small>Origem: {entry.source_reference}</small> : null}
                      </div>
                      <b className={entry.delta < 0 ? "dashboard-credit-debit" : "dashboard-credit-credit"}>
                        {entry.delta > 0 ? "+" : ""}{entry.delta}
                      </b>
                    </div>
                  ))}
                </div>
              ) : (
                <SystemState title="Nenhuma movimentação" detail="Concessões e uploads cobrados aparecerão aqui." />
              )}
            </SurfaceCard>
          </>
        )}
      </section>
    </div>
  );
}
