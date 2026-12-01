"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { MarkinaButton, PageHeading, StatusBadge, SurfaceCard, SystemState } from "../../ui-kit";
import { useConsoleAccess } from "./use-console-access";
import { PhotographerTotpSupport, supportReasonLabel } from "./photographer-totp-support";
import { PhotographerAccessRecovery } from "./photographer-access-recovery";
import { PhotographerTermsEditor } from "./photographer-terms-editor";
import { PhotographerTermsHistory } from "./photographer-terms-history";
import { TenantClosureConsole } from "./tenant-closure-console";
import { GoogleDriveConnectForm } from "./google-drive-connect";
import styles from "./platform-console.module.css";

type Tenant = { tenant_id: string; status: string; lifecycle: string; canonical_host: string | null; canonical_host_status: "reserved" | "ready" | null; photographer_name?: string | null; admin_email: string | null };
type Detail = Omit<Tenant, "admin_email"> & { gallery_count: number; photo_count: number; observed_at: string };
type Page = { items: Tenant[]; has_more: boolean; observed_at: string };
type Mode = "" | "all" | "alphabetical" | "recent";
type Audit = { id: string; action: string; result: string; created_at: string; reason_code?: string; evidence_sha256?: string };
const EXPECTED_SOURCE_KEYS = ["backup", "drive", "archive", "restore", "postgres_restore"] as const;
const GLOBAL_BACKUP_OPERATIONS_PATH = "/api/admin/platform/console/global-postgresql-backup/operations";
const GLOBAL_BACKUP_ACTIONS = ["create_backup", "verify_latest", "prepare_restore"] as const;

type GlobalBackupAction = typeof GLOBAL_BACKUP_ACTIONS[number];
type GlobalBackupOperationStatus = "requested" | "running" | "validated" | "failed" | "unknown" | "unavailable";
type GlobalBackupOperation = {
  id: string;
  action: GlobalBackupAction;
  status: GlobalBackupOperationStatus;
  previous_operation_id: string | null;
  backup_run_id: string | null;
  error_code: string | null;
  requested_at: string;
  started_at: string | null;
  finished_at: string | null;
};
type GlobalBackupActionSelection = {
  action: GlobalBackupAction;
  previousOperationId: string | null;
  requestId: string;
  idempotencyKey: string;
};

type Source = {
  key: string;
  state: string;
  availability: string;
  source: string | null;
  scope: string;
  observed_at: string | null;
  connection_updated_at?: string | null;
  quota_limit?: string | null;
  quota_usage?: string | null;
  quota_observed_at?: string | null;
  latest_run_status?: string | null;
  latest_attempt_day?: string | null;
  last_validated_day?: string | null;
  last_validated_at?: string | null;
  snapshot_id?: string | null;
  dump_size_bytes?: number | null;
  duration_ms?: number | null;
  retention_status?: "unknown" | "pending" | "complete" | "failed";
};

function formatBytes(value: string | number | null | undefined) {
  if (value == null || !/^\d+$/.test(String(value))) return "não informado";
  const bytes = Number(value);
  if (!Number.isSafeInteger(bytes)) return `${value} B`;
  const units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"];
  let divisor = 1;
  let unit = 0;
  while (unit < units.length - 1 && bytes >= divisor * 1024) { divisor *= 1024; unit++; }
  if (unit === 0) return `${value} B`;
  return `${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format(bytes / divisor)} ${units[unit]}`;
}

function formatDuration(value: number | null | undefined) {
  if (value == null || !Number.isSafeInteger(value) || value < 0) return "não informado";
  return `${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format(value / 1000)} s`;
}

function backupStateLabel(source: Source) {
  if (source.state === "current") return "Cópia global validada hoje";
  if (source.state === "stale") return "A última cópia validada está desatualizada";
  if (source.state === "unavailable") return "Estado do backup indisponível";
  if (source.latest_run_status === "failed") return "A última tentativa falhou; nenhuma cópia atual foi validada";
  if (source.latest_run_status === "running") return "Cópia em andamento; validação ainda não concluída";
  return "Estado desconhecido; nenhuma cópia validada foi confirmada";
}

function backupStateTone(source: Source): "success" | "warning" | "neutral" {
  if (source.state === "current") return "success";
  if (source.state === "stale" || source.state === "unavailable") return "warning";
  return "neutral";
}

function backupRetentionLabel(source: Source) {
  if (source.retention_status === "complete") return "Concluída no recibo local; a disponibilidade remota atual não foi consultada.";
  if (source.retention_status === "pending") return "Pendente; a confirmação da retenção ainda não foi registrada.";
  if (source.retention_status === "failed") return "Falhou ou não pôde ser confirmada; a disponibilidade remota atual não foi consultada.";
  return "Desconhecida para este recibo.";
}

function globalBackupActionLabel(action: GlobalBackupAction) {
  if (action === "create_backup") return "Cópia global";
  if (action === "verify_latest") return "Verificação da última cópia";
  return "Preparação de restauração isolada";
}

function globalBackupOperationStatusLabel(status: GlobalBackupOperationStatus) {
  const labels: Record<GlobalBackupOperationStatus, string> = {
    requested: "Solicitada; aguardando o worker",
    running: "Em andamento",
    validated: "Concluída e validada",
    failed: "Falhou",
    unknown: "Resultado desconhecido; exige reconciliação",
    unavailable: "Indisponível",
  };
  return labels[status];
}

function isGlobalBackupOperation(value: unknown): value is GlobalBackupOperation {
  if (typeof value !== "object" || value === null) return false;
  const item = value as Record<string, unknown>;
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  const timestamp = (field: unknown) => typeof field === "string" && Number.isFinite(Date.parse(field));
  return typeof item.id === "string" && uuid.test(item.id)
    && GLOBAL_BACKUP_ACTIONS.includes(item.action as GlobalBackupAction)
    && ["requested", "running", "validated", "failed", "unknown", "unavailable"].includes(String(item.status))
    && (item.previous_operation_id === null || (typeof item.previous_operation_id === "string" && uuid.test(item.previous_operation_id)))
    && (item.backup_run_id === null || (typeof item.backup_run_id === "string" && uuid.test(item.backup_run_id)))
    && (item.error_code === null || typeof item.error_code === "string")
    && timestamp(item.requested_at)
    && (item.started_at === null || timestamp(item.started_at))
    && (item.finished_at === null || timestamp(item.finished_at));
}

function sourceStateLabel(source: Source | undefined, subject: string) {
  if (source?.state === "current") return `${subject}: estado atual registrado`;
  if (source?.state === "stale") return `${subject}: estado desatualizado`;
  if (source?.state === "unavailable") return `${subject}: estado indisponível`;
  return `${subject}: estado desconhecido`;
}

function sourceStateTone(source: Source | undefined): "success" | "warning" | "neutral" {
  if (source?.state === "current") return "success";
  if (source?.state === "stale" || source?.state === "unavailable") return "warning";
  return "neutral";
}

function sourceOriginLabel(source: Source | undefined) {
  if (!source?.source) return "Origem não registrada";
  if (source.key === "archive") return "Origem: catálogo local do arquivo frio";
  if (source.key === "restore") return "Origem: registros locais de recuperação";
  return "Origem: registro local do serviço";
}

function sourceEvidenceDateLabel(source: Source | undefined) {
  const timestamp = source?.last_validated_at ?? source?.observed_at;
  if (typeof timestamp !== "string") return "Idade e evidência não informadas";
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return "Idade e evidência não informadas";
  return `${source?.last_validated_at ? "Última evidência" : "Estado observado"} em ${date.toLocaleString("pt-BR")}`;
}

function mediaRestoreOperationLabel(source: Source | undefined) {
  const labels: Record<string, string> = {
    queued: "aguardando processamento",
    processing: "em processamento",
    failed: "falha",
    reconciliation_required: "reconciliação necessária",
    completed: "concluída",
    cancelled: "cancelada",
  };
  if (!source?.latest_run_status) return null;
  return labels[source.latest_run_status] ?? "desconhecida";
}

function mediaArchiveCycleLabel(source: Source | undefined) {
  const labels: Record<string, string> = {
    local: "local",
    archiving: "em arquivamento",
    archived: "arquivado",
    restoring: "em recuperação",
    reconciliation_required: "reconciliação necessária",
    deleting: "em exclusão",
    deleted: "excluído",
  };
  if (!source?.latest_run_status) return null;
  return labels[source.latest_run_status] ?? "desconhecido";
}

function driveStateLabel(source: Source) {
  if (source.availability === "authorization_recorded") return "Autorização registrada";
  if (source.availability === "revoked") return "Autorização revogada";
  if (source.availability === "reauthorization_required") return "Nova autorização necessária";
  return "Nenhuma conexão registrada";
}

function lifecycleLabel(value: string) {
  if (value === "open") return "Aberta";
  if (value === "closing") return "Encerrando";
  if (value === "closed") return "Encerrada";
  return "Estado indisponível";
}

function auditActionLabel(action: string) {
  const labels: Record<string, string> = {
    "tenant.suspend": "Suspensão de conta", "tenant.activate": "Reativação de conta",
    "tenant.host_ready": "Liberação de endereço", "photographer.totp_revoked": "Revogação de autenticador",
    "tenant.reopened": "Reabertura de conta", "tenant.media_deletion_requested": "Exclusão de mídia",
    "tenant.media_deletion_retry": "Nova tentativa de exclusão de mídia",
    "tenant.profile_reduced": "Redução de CPF e endereço",
    "console.access_denied": "Acesso recusado", "tenant.status_denied": "Alteração recusada",
  };
  return labels[action] ?? "Ação administrativa";
}

export default function PlatformConsole() {
  const { access, revalidating } = useConsoleAccess();
  if (access === false) return <SystemState tone="error" title="Console indisponível" detail="É necessário acesso de proprietário da plataforma." />;
  return <>
    {access === null || revalidating ? <SystemState tone="loading" title="Verificando acesso" detail="Aguarde a confirmação da sua sessão." /> : null}
    {access === true ? <div hidden={revalidating} inert={revalidating}><ConsoleContent /></div> : null}
  </>;
}

function ConsoleContent() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<Mode>("");
  const [page, setPage] = useState<Page | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sources, setSources] = useState<Source[] | null>(null);
  const [sourcesFailed, setSourcesFailed] = useState(false);
  const [globalBackupOperations, setGlobalBackupOperations] = useState<GlobalBackupOperation[] | null>(null);
  const [globalBackupOperationsFailed, setGlobalBackupOperationsFailed] = useState(false);
  const [globalBackupOperationsLoading, setGlobalBackupOperationsLoading] = useState(true);
  const [globalBackupOperationNotice, setGlobalBackupOperationNotice] = useState("");
  const [globalBackupOperationError, setGlobalBackupOperationError] = useState("");
  const [globalBackupAction, setGlobalBackupAction] = useState<GlobalBackupActionSelection | null>(null);
  const [globalBackupPassword, setGlobalBackupPassword] = useState("");
  const [globalBackupTotp, setGlobalBackupTotp] = useState("");
  const [globalBackupSubmitting, setGlobalBackupSubmitting] = useState(false);
  const [audit, setAudit] = useState<Audit[] | null>(null);
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [hostnameHash, setHostnameHash] = useState("");
  const [hostnameConfirmed, setHostnameConfirmed] = useState(false);
  const [hostnamePassword, setHostnamePassword] = useState("");
  const [hostnameTotp, setHostnameTotp] = useState("");
  const pendingStatus = useRef<{ tenantId: string; status: string; expectedStatus: string; requestId: string } | null>(null);
  const pendingHostname = useRef<{ tenantId: string; hostname: string; hash: string; requestId: string } | null>(null);
  const request = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const applied = useRef({ query: "", mode: "" as Mode });

  const refreshGlobalBackupOperations = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await fetch(GLOBAL_BACKUP_OPERATIONS_PATH, {
        cache: "no-store", credentials: "same-origin", ...(signal ? { signal } : {}),
      });
      if (!response.ok) throw new Error();
      const result: unknown = await response.json();
      if (typeof result !== "object" || result === null || !Array.isArray((result as { items?: unknown }).items)
        || !(result as { items: unknown[] }).items.every(isGlobalBackupOperation)) throw new Error();
      setGlobalBackupOperations((result as { items: GlobalBackupOperation[] }).items);
      setGlobalBackupOperationsFailed(false);
    } catch {
      if (!signal?.aborted) {
        setGlobalBackupOperations(null);
        setGlobalBackupOperationsFailed(true);
      }
    } finally {
      if (!signal?.aborted) setGlobalBackupOperationsLoading(false);
    }
  }, []);

  useEffect(() => {
    const operationsController = new AbortController();
    void fetch(GLOBAL_BACKUP_OPERATIONS_PATH, {
      cache: "no-store", credentials: "same-origin", signal: operationsController.signal,
    }).then(async (response) => {
      if (!response.ok) throw new Error();
      const result: unknown = await response.json();
      if (typeof result !== "object" || result === null || !Array.isArray((result as { items?: unknown }).items)
        || !(result as { items: unknown[] }).items.every(isGlobalBackupOperation)) throw new Error();
      if (!operationsController.signal.aborted) {
        setGlobalBackupOperations((result as { items: GlobalBackupOperation[] }).items);
        setGlobalBackupOperationsFailed(false);
      }
    }).catch(() => {
      if (!operationsController.signal.aborted) {
        setGlobalBackupOperations(null);
        setGlobalBackupOperationsFailed(true);
      }
    }).finally(() => {
      if (!operationsController.signal.aborted) setGlobalBackupOperationsLoading(false);
    });
    return () => operationsController.abort();
  }, []);

  useEffect(() => {
    const sourceController = new AbortController();
    const invalidate = () => { request.current++; controller.current?.abort(); };
    void fetch("/api/admin/platform/console/sources", {
      cache: "no-store", credentials: "same-origin", signal: sourceController.signal,
    }).then(async (response) => {
      if (!response.ok) throw new Error();
      const result = await response.json();
      if (!sourceController.signal.aborted) {
        const hasExpectedSources = Array.isArray(result.items)
          && result.items.length === EXPECTED_SOURCE_KEYS.length
          && EXPECTED_SOURCE_KEYS.every((key) => result.items.some((item: { key?: unknown }) => item?.key === key));
        if (hasExpectedSources) setSources(result.items as Source[]);
        else setSourcesFailed(true);
      }
    }).catch(() => { if (!sourceController.signal.aborted) setSourcesFailed(true); });
    return () => { sourceController.abort(); invalidate(); };
  }, []);

  async function load<T>(path: string, onData: (data: T) => void, init?: RequestInit) {
    const current = ++request.current;
    controller.current?.abort();
    controller.current = new AbortController();
    setBusy(true); setError(""); setDetail(null); setAudit(null);
    try {
      const response = await fetch(path, { ...init, credentials: "same-origin", cache: "no-store", signal: controller.current.signal });
      if (!response.ok) throw new Error(response.status === 403 || response.status === 401 ? "Acesso não autorizado. Atualize a página para verificar sua sessão." : response.status === 409 ? "O estado da conta mudou ou a operação não é permitida. Consulte novamente." : "Consulta indisponível. Tente novamente.");
      const result = await response.json();
      if (current === request.current) onData(result as T);
    } catch (failure) {
      if (current === request.current) {
        setPage(null); setDetail(null);
        setError(failure instanceof Error ? failure.message : "Consulta indisponível.");
      }
    } finally { if (current === request.current) setBusy(false); }
  }

  function clearConfirmationInputs() {
    setPassword(""); setTotp(""); setHostnameHash(""); setHostnameConfirmed(false);
    setHostnamePassword(""); setHostnameTotp("");
  }

  function beginGlobalBackupAction(action: GlobalBackupAction, previousOperationId: string | null = null) {
    setGlobalBackupOperationNotice("");
    setGlobalBackupOperationError("");
    setGlobalBackupPassword("");
    setGlobalBackupTotp("");
    setGlobalBackupAction({
      action,
      previousOperationId,
      requestId: crypto.randomUUID(),
      idempotencyKey: crypto.randomUUID(),
    });
  }

  function cancelGlobalBackupAction() {
    setGlobalBackupAction(null);
    setGlobalBackupPassword("");
    setGlobalBackupTotp("");
    setGlobalBackupOperationError("");
  }

  async function submitGlobalBackupAction(event: FormEvent) {
    event.preventDefault();
    if (!globalBackupAction || globalBackupSubmitting || !globalBackupPassword || !/^\d{6}$/.test(globalBackupTotp)) return;
    const selected = globalBackupAction;
    setGlobalBackupSubmitting(true);
    setGlobalBackupOperationNotice("");
    setGlobalBackupOperationError("");
    const body = JSON.stringify({
      request_id: selected.requestId,
      idempotency_key: selected.idempotencyKey,
      action: selected.action,
      previous_operation_id: selected.previousOperationId,
      current_password: globalBackupPassword,
      totp_code: globalBackupTotp,
    });
    setGlobalBackupPassword("");
    setGlobalBackupTotp("");
    try {
      const response = await fetch(GLOBAL_BACKUP_OPERATIONS_PATH, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        cache: "no-store",
        body,
      });
      if (!response.ok) throw new Error();
      const result: unknown = await response.json();
      if (!isGlobalBackupOperation(result)) throw new Error();
      setGlobalBackupOperations((current) => current ? [result, ...current.filter((item) => item.id !== result.id)].slice(0, 20) : [result]);
      setGlobalBackupAction(null);
      setGlobalBackupOperationNotice(result.status === "requested"
        ? "Solicitação registrada para processamento. Isso ainda não confirma a execução nem a disponibilidade do destino."
        : `Estado do ledger recuperado: ${globalBackupOperationStatusLabel(result.status)}. A resposta não iniciou uma nova execução.`);
      await refreshGlobalBackupOperations();
    } catch {
      setGlobalBackupOperationError("Não foi possível confirmar o recebimento. Atualize o ledger antes de decidir uma nova ação; nenhuma repetição automática foi feita.");
      void refreshGlobalBackupOperations();
    } finally {
      setGlobalBackupSubmitting(false);
    }
  }

  function consultTenant(tenantId: string) {
    clearConfirmationInputs();
    void load<Detail>(`/api/admin/platform/console/tenants/${tenantId}`, setDetail);
  }

  function search(nextOffset: number, submitted = false) {
    clearConfirmationInputs();
    if (submitted) applied.current = { query: query.trim(), mode };
    const filters = applied.current;
    setPage(null); setOffset(nextOffset);
    const params = new URLSearchParams({ q: filters.query, offset: String(nextOffset), limit: "10" });
    if (filters.mode) params.set("mode", filters.mode);
    void load(`/api/admin/platform/console/tenants?${params}`, setPage);
  }

  function submit(event: FormEvent) { event.preventDefault(); search(0, true); }

  function changeStatus(event: FormEvent) {
    event.preventDefault();
    if (!detail) return;
    const status = detail.status === "active" ? "suspended" : "active";
    const pending = pendingStatus.current;
    if (!pending || pending.tenantId !== detail.tenant_id || pending.expectedStatus !== detail.status || pending.status !== status) {
      pendingStatus.current = { tenantId: detail.tenant_id, expectedStatus: detail.status, status, requestId: crypto.randomUUID() };
    }
    const intent = pendingStatus.current!;
    const body = JSON.stringify({ request_id: intent.requestId, expected_status: intent.expectedStatus, status,
      current_password: password, totp_code: totp });
    setPassword(""); setTotp("");
    void load<{ status: string }>(`/api/admin/platform/console/tenants/${detail.tenant_id}/status`, () => {
      setPage(null); pendingStatus.current = null;
      void load<Detail>(`/api/admin/platform/console/tenants/${detail.tenant_id}`, setDetail);
    }, { method: "POST", headers: { "Content-Type": "application/json" }, body });
  }

  function activateHostname(event: FormEvent) {
    event.preventDefault();
    if (!detail?.canonical_host || detail.canonical_host_status !== "reserved") return;
    const hash = hostnameHash.trim().toLowerCase();
    const pending = pendingHostname.current;
    if (!pending || pending.tenantId !== detail.tenant_id || pending.hostname !== detail.canonical_host || pending.hash !== hash) {
      pendingHostname.current = { tenantId: detail.tenant_id, hostname: detail.canonical_host, hash, requestId: crypto.randomUUID() };
    }
    const intent = pendingHostname.current!;
    const body = JSON.stringify({ request_id: intent.requestId, expected_hostname: intent.hostname,
      expected_status: "reserved", evidence_sha256: intent.hash, confirm_readiness: hostnameConfirmed,
      current_password: hostnamePassword, totp_code: hostnameTotp });
    setHostnamePassword(""); setHostnameTotp("");
    void load<{ canonical_host_status: "ready" }>(`/api/admin/platform/console/tenants/${detail.tenant_id}/hostname/activate`, () => {
      pendingHostname.current = null; setHostnameHash(""); setHostnameConfirmed(false);
      void load<Detail>(`/api/admin/platform/console/tenants/${detail.tenant_id}`, setDetail);
    }, { method: "POST", headers: { "Content-Type": "application/json" }, body });
  }

  const drive = sources?.find((item) => item.key === "drive");
  const backup = sources?.find((item) => item.key === "backup");
  const postgresRestore = sources?.find((item) => item.key === "postgres_restore");
  const archive = sources?.find((item) => item.key === "archive");
  const mediaRestore = sources?.find((item) => item.key === "restore");
  const latestGlobalBackupOperationByAction = new Map<GlobalBackupAction, GlobalBackupOperation>();
  for (const operation of globalBackupOperations ?? []) {
    if (!latestGlobalBackupOperationByAction.has(operation.action)) {
      latestGlobalBackupOperationByAction.set(operation.action, operation);
    }
  }
  const hasActiveGlobalBackupOperation = (globalBackupOperations ?? []).some((operation) => operation.status === "requested" || operation.status === "running");
  const globalBackupActionsReady = globalBackupOperations !== null
    && !globalBackupOperationsFailed
    && !globalBackupOperationsLoading
    && !hasActiveGlobalBackupOperation
    && !globalBackupAction
    && !globalBackupSubmitting;

  return <div className={`mk-stack ${styles.console}`}>
    <div className={styles.heading}><PageHeading eyebrow="Área do proprietário" title="Plataforma" detail="Consulte contas de fotógrafos e acompanhe a operação." /></div>
    <SurfaceCard className={styles.directory}><h2 id="platform-directory">Fotógrafos</h2>
      <form className={styles.filters} onSubmit={submit}>
        <label>Nome ou e-mail do fotógrafo<input type="search" maxLength={320} value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <label>Organização<select value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
          <option value="">Pesquisar por nome ou e-mail</option><option value="all">Todos</option>
          <option value="alphabetical">Ordem alfabética</option><option value="recent">Mais recentes</option>
        </select></label>
        <MarkinaButton disabled={busy || (!mode && query.trim().length < 2)}>Pesquisar</MarkinaButton>
      </form>
      {!page && !busy && !error ? <p className={styles.hint}>Pesquise um nome ou e-mail ou escolha uma organização para consultar as contas.</p> : null}
      {busy ? <p className={styles.hint} role="status">Consultando contas…</p> : null}
      {error ? <p className={styles.error} role="alert">{error}</p> : null}
      {page ? <><p className={styles.observed}>Consulta em <time dateTime={page.observed_at}>{new Date(page.observed_at).toLocaleString("pt-BR")}</time></p>
        {page.items.length === 0 ? <p className={styles.hint}>Nenhuma conta encontrada.</p> : <ul className={styles.results}>{page.items.map((item) => <li key={item.tenant_id}>
          <div className={styles.identity}>
            <strong>{item.photographer_name || item.admin_email || "E-mail indisponível"}</strong>
            {item.photographer_name && item.admin_email ? <span>{item.admin_email}</span> : null}
          </div>
          <div className={styles.states}>
            <StatusBadge tone={item.status === "active" ? "success" : "neutral"}>Disponibilidade: {item.status === "active" ? "Ativa" : "Suspensa"}</StatusBadge>
            <StatusBadge tone={item.lifecycle === "closing" ? "warning" : "neutral"}>Encerramento: {lifecycleLabel(item.lifecycle)}</StatusBadge>
          </div>
          <MarkinaButton variant="secondary" className={styles.consult} aria-label={`Consultar ${item.admin_email || "conta"}`} disabled={busy} onClick={() => consultTenant(item.tenant_id)}>Consultar</MarkinaButton>
        </li>)}</ul>}
        <div className={styles.pagination} aria-label="Páginas de fotógrafos" role="group">
          <MarkinaButton variant="secondary" disabled={busy || offset === 0} onClick={() => search(Math.max(0, offset - 10))}>Anterior</MarkinaButton>
          <MarkinaButton variant="secondary" disabled={busy || !page.has_more} onClick={() => search(offset + 10)}>Próxima</MarkinaButton>
        </div>
      </> : null}
    </SurfaceCard>
    {detail ? <SurfaceCard><div className={styles.summary}>
      <h2>Resumo da conta</h2>
      <p className={styles.accountName}><strong>{detail.photographer_name || detail.tenant_id}</strong></p>
      <div className={styles.summaryFacts}>
        <p>Disponibilidade: {detail.status === "active" ? "Ativa" : "Suspensa"}</p>
        <p>Encerramento: {lifecycleLabel(detail.lifecycle)}</p>
        <p>Galerias: {detail.gallery_count} · Fotografias: {detail.photo_count}</p>
        <p>Endereço do fotógrafo: {detail.canonical_host || "Não selecionado"}</p>
        {detail.canonical_host ? <p>Status do endereço: {detail.canonical_host_status === "ready" ? "Pronto para uso" : detail.canonical_host_status === "reserved" ? "Reservado; aguardando liberação" : "Endereço legado"}</p> : null}
      </div>
      <small className={styles.observed}>Banco da aplicação · consulta da conta em <time dateTime={detail.observed_at}>{new Date(detail.observed_at).toLocaleString("pt-BR")}</time></small>
    </div>
      <TenantClosureConsole key={`closure:${detail.tenant_id}`} tenantId={detail.tenant_id} onUpdated={() => consultTenant(detail.tenant_id)} />
      <div className={styles.tenantOperations}>
      {detail.canonical_host && detail.canonical_host_status === "reserved" ? <form className={styles.formPanel} aria-label="Liberação de endereço" onSubmit={activateHostname}>
        <h3>Liberar endereço do fotógrafo</h3>
        <p>Revise o relatório de DNS, certificado e rota antes de liberar. Informe o SHA-256 do relatório revisado. O hash identifica o arquivo; ele não comprova sozinho o conteúdo.</p>
        <label>SHA-256 do relatório operacional<input type="text" inputMode="text" autoComplete="off" spellCheck={false} required minLength={64} maxLength={64} pattern="[0-9a-f]{64}" value={hostnameHash} onChange={(event) => setHostnameHash(event.target.value.toLowerCase())} /></label>
        <label className={styles.check}><input type="checkbox" required checked={hostnameConfirmed} onChange={(event) => setHostnameConfirmed(event.target.checked)} />Confirmo que revisei o relatório para este endereço</label>
        <div className={styles.formFields}>
          <label>Senha do proprietário para esta liberação<input type="password" autoComplete="current-password" required maxLength={128} value={hostnamePassword} onChange={(event) => setHostnamePassword(event.target.value)} /></label>
          <label>Código do autenticador para esta liberação<input inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}" maxLength={6} value={hostnameTotp} onChange={(event) => setHostnameTotp(event.target.value)} /></label>
        </div>
        <MarkinaButton disabled={busy || !/^[0-9a-f]{64}$/.test(hostnameHash)}>Confirmar liberação do endereço</MarkinaButton>
      </form> : null}
      {detail.canonical_host && detail.canonical_host_status === "ready" ? <p className={styles.hint}>Este endereço está liberado para uso.</p> : null}
      {detail.lifecycle !== "closed" ? <form className={styles.formPanel} aria-label="Disponibilidade da conta" onSubmit={changeStatus}>
        <h3>{detail.status === "active" ? "Suspender conta" : "Reativar conta"}</h3>
        <p>Suspender bloqueia acessos, uploads, processamento e mensagens. Os dados e a conciliação de pagamentos já iniciados são preservados.</p>
        <div className={styles.formFields}>
          <label>Senha atual<input type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <label>Código do autenticador<input inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}" maxLength={6} value={totp} onChange={(event) => setTotp(event.target.value)} /></label>
        </div>
        <label className={styles.check}><input type="checkbox" required />Confirmo a alteração do estado desta conta</label>
        <MarkinaButton disabled={busy}>{detail.status === "active" ? "Confirmar suspensão" : "Confirmar reativação"}</MarkinaButton>
      </form> : <p className={styles.hint}>A conta encerrada não pode ser ativada pelo controle comum de disponibilidade. Use o fluxo de recuperação e reabertura acima.</p>}
      </div>
      <PhotographerTotpSupport key={`totp-support:${detail.tenant_id}`} tenantId={detail.tenant_id} />
      <PhotographerAccessRecovery key={`access-recovery:${detail.tenant_id}`} tenantId={detail.tenant_id} />
    </SurfaceCard> : null}
    {detail ? <PhotographerTermsHistory key={detail.tenant_id} tenantId={detail.tenant_id} /> : null}
    <SurfaceCard className={styles.panel}>
      <header className={styles.panelHeader}>
        <h2>Auditoria administrativa</h2>
        <MarkinaButton variant="secondary" disabled={busy} onClick={() => void load<{ items: Audit[] }>("/api/admin/platform/console/audit", (result) => setAudit(result.items))}>Consultar ações recentes</MarkinaButton>
      </header>
      {audit ? audit.length ? <ul className={styles.auditList}>{audit.map((item) => <li key={item.id}>
        <div className={styles.panelHeader}>
          <strong>{auditActionLabel(item.action)}</strong>
          <StatusBadge tone={item.result === "success" ? "success" : "warning"}>{item.result === "success" ? "Concluída" : "Recusada"}</StatusBadge>
        </div>
        <time className={styles.observed} dateTime={item.created_at}>{new Date(item.created_at).toLocaleString("pt-BR")}</time>
        {item.reason_code ? <p>{supportReasonLabel(item.reason_code)}</p> : null}
        {item.evidence_sha256 ? <p>SHA-256 <code>{item.evidence_sha256}</code></p> : null}
      </li>)}</ul> : <p className={styles.hint}>Nenhuma ação registrada.</p> : null}
    </SurfaceCard>
    <SurfaceCard><h2>Créditos e compras</h2><p>Pacotes, carteiras e histórico de compras estão na área de créditos.</p><Link href="/admin/credits">Administrar créditos</Link></SurfaceCard>
    <PhotographerTermsEditor />
    <SurfaceCard className={styles.panel}><h2>Armazenamento externo e recuperação</h2>
      {sourcesFailed ? <p className={styles.error} role="alert">Não foi possível consultar as fontes de acompanhamento.</p> : null}
      {!sources && !sourcesFailed ? <p className={styles.hint} role="status">Consultando registros de armazenamento…</p> : null}
      {sources ? <>
        {drive ? <article className={styles.sourceCard}>
            <header className={styles.panelHeader}>
              <h3>Google Drive</h3>
              <StatusBadge tone={drive.availability === "authorization_recorded" ? "success" : "neutral"}>{driveStateLabel(drive)}</StatusBadge>
            </header>
            {drive.availability === "authorization_recorded"
              ? <p>Há uma autorização registrada. A disponibilidade atual do Drive não foi verificada.</p>
              : drive.availability === "revoked"
                ? <p>O registro informa que a autorização foi revogada. A disponibilidade atual do Drive não foi verificada.</p>
                : drive.availability === "reauthorization_required"
                  ? <p>O registro informa que é necessária uma nova autorização. A disponibilidade atual do Drive não foi verificada.</p>
                  : <p>Sem registro de conexão; quota desconhecida. A disponibilidade atual do Drive não foi verificada.</p>}
            <div className={styles.sourceQuota}>
              {drive.quota_observed_at ? <p>Última quota registrada: {formatBytes(drive.quota_usage)} usados de {formatBytes(drive.quota_limit)} · consulta em {new Date(drive.quota_observed_at).toLocaleString("pt-BR")}</p> : <p>Quota ainda não observada.</p>}
              <small className={styles.observed}>{drive.connection_updated_at ? `Estado salvo em ${new Date(drive.connection_updated_at).toLocaleString("pt-BR")} · ` : ""}Registro consultado em {drive.observed_at ? new Date(drive.observed_at).toLocaleString("pt-BR") : "instante desconhecido"}</small>
            </div>
            {drive.availability !== "authorization_recorded" ? <GoogleDriveConnectForm /> : null}
          </article> : <p className={styles.hint}>Registro do Google Drive indisponível.</p>}
        {backup ? <article className={styles.sourceCard}>
          <header className={styles.panelHeader}>
            <h3>Backup global do PostgreSQL</h3>
            <StatusBadge tone={backupStateTone(backup)}>{backupStateLabel(backup)}</StatusBadge>
          </header>
          {backup.last_validated_at ? <p>Último recibo validado: {backup.last_validated_day} · {new Date(backup.last_validated_at).toLocaleString("pt-BR")} · {formatBytes(backup.dump_size_bytes)} · {formatDuration(backup.duration_ms)}{backup.snapshot_id ? ` · Snapshot ${backup.snapshot_id.slice(0, 12)}` : ""}</p> : null}
          {backup.last_validated_at || backup.retention_status === "failed" ? <p>Retenção da cópia global: {backupRetentionLabel(backup)}</p> : null}
          {backup.latest_run_status && backup.latest_run_status !== "validated" ? <p>Estado da tentativa mais recente: {backup.latest_run_status === "failed" ? "falha" : backup.latest_run_status === "running" ? "em andamento" : "desconhecido"}{backup.latest_attempt_day ? ` · ${backup.latest_attempt_day}` : ""}</p> : null}
          <small className={styles.observed}>Origem: recibos locais no PostgreSQL · estado observado em {backup.observed_at ? new Date(backup.observed_at).toLocaleString("pt-BR") : "instante desconhecido"}. Esta leitura não consulta a disponibilidade atual do destino remoto.</small>
        </article> : <p className={styles.hint}>Estado do backup global desconhecido.</p>}
        <article className={styles.sourceCard} aria-labelledby="global-backup-operations-title">
          <header className={styles.panelHeader}>
            <h3 id="global-backup-operations-title">Ações manuais do backup global</h3>
            <StatusBadge tone={hasActiveGlobalBackupOperation ? "warning" : "neutral"}>
              {hasActiveGlobalBackupOperation ? "Solicitação em processamento" : "Worker existente"}
            </StatusBadge>
          </header>
          <p>Somente solicitações fixas aparecem aqui. A confirmação registra a intenção; o worker executa depois. A leitura deste ledger consulta apenas o PostgreSQL local.</p>
          {globalBackupOperationsLoading && !globalBackupOperations ? <p className={styles.hint} role="status">Consultando solicitações locais…</p> : null}
          {globalBackupOperationsFailed ? <p className={styles.error} role="alert">Não foi possível consultar o ledger local. As ações permanecem desabilitadas.</p> : null}
          {globalBackupOperationNotice ? <p className={styles.hint} role="status">{globalBackupOperationNotice}</p> : null}
          {globalBackupOperationError ? <p className={styles.error} role="alert">{globalBackupOperationError}</p> : null}
          {globalBackupOperations && globalBackupOperations.length === 0 ? <p className={styles.hint}>Nenhuma solicitação manual registrada.</p> : null}
          {globalBackupOperations && globalBackupOperations.length > 0 ? <ul className={styles.backupOperations} aria-label="Histórico de operações do backup global">
            {globalBackupOperations.map((operation) => {
              const isLatestForAction = latestGlobalBackupOperationByAction.get(operation.action)?.id === operation.id;
              const canRetryExplicitly = isLatestForAction && ["failed", "unknown", "unavailable"].includes(operation.status);
              const tone = operation.status === "validated" ? "success"
                : ["failed", "unknown", "unavailable"].includes(operation.status) ? "warning" : "neutral";
              return <li key={operation.id}>
                <div className={styles.backupOperationHeading}>
                  <strong>{globalBackupActionLabel(operation.action)}</strong>
                  <StatusBadge tone={tone}>{globalBackupOperationStatusLabel(operation.status)}</StatusBadge>
                </div>
                <small className={styles.observed}>Solicitada em {new Date(operation.requested_at).toLocaleString("pt-BR")}
                  {operation.previous_operation_id ? " · nova tentativa vinculada à anterior" : ""}
                  {operation.started_at ? ` · iniciada em ${new Date(operation.started_at).toLocaleString("pt-BR")}` : ""}
                  {operation.finished_at ? ` · encerrada em ${new Date(operation.finished_at).toLocaleString("pt-BR")}` : ""}</small>
                {canRetryExplicitly ? <MarkinaButton variant="secondary" disabled={!globalBackupOperations || hasActiveGlobalBackupOperation || globalBackupSubmitting || Boolean(globalBackupAction)}
                  onClick={() => beginGlobalBackupAction(operation.action, operation.id)}>Nova tentativa vinculada</MarkinaButton> : null}
              </li>;
            })}
          </ul> : null}
          <div className={styles.backupActionButtons} role="group" aria-label="Solicitar operação global">
            {GLOBAL_BACKUP_ACTIONS.map((action) => {
              const latest = latestGlobalBackupOperationByAction.get(action);
              const needsLinkedRetry = latest && ["failed", "unknown", "unavailable"].includes(latest.status);
              return <MarkinaButton key={action} variant="secondary"
                disabled={!globalBackupActionsReady || Boolean(needsLinkedRetry)}
                onClick={() => beginGlobalBackupAction(action)}>
                {action === "create_backup" ? "Solicitar cópia global"
                  : action === "verify_latest" ? "Verificar última cópia" : "Preparar restauração isolada"}
              </MarkinaButton>;
            })}
            <MarkinaButton variant="secondary" disabled={globalBackupOperationsLoading}
              onClick={() => { setGlobalBackupOperationsLoading(true); void refreshGlobalBackupOperations(); }}>Atualizar ledger</MarkinaButton>
          </div>
          {globalBackupAction ? <form className={styles.formPanel} aria-label="Confirmar ação de backup global" onSubmit={submitGlobalBackupAction}>
            <h4>Confirmar: {globalBackupActionLabel(globalBackupAction.action)}</h4>
            <p>{globalBackupAction.action === "prepare_restore"
              ? "A solicitação considera somente a última cópia validada e um alvo isolado fixo. O banco ativo não será substituído."
              : "O formulário registra apenas a ação fixa; não define destino, caminho, snapshot, comando ou credencial de armazenamento."}</p>
            <div className={styles.formFields}>
              <label>Senha do proprietário para ação do backup global<input type="password" autoComplete="current-password" value={globalBackupPassword}
                onChange={(event) => setGlobalBackupPassword(event.target.value)} required /></label>
              <label>Código do autenticador para ação do backup global<input type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}"
                maxLength={6} value={globalBackupTotp} onChange={(event) => setGlobalBackupTotp(event.target.value.replace(/\D/g, "").slice(0, 6))} required /></label>
            </div>
            <small className={styles.observed}>Senha e código são enviados somente para reautenticação e não são exibidos no ledger.</small>
            <div className={styles.backupActionButtons}>
              <MarkinaButton type="submit" disabled={globalBackupSubmitting || !globalBackupPassword || !/^\d{6}$/.test(globalBackupTotp)}>
                {globalBackupSubmitting ? "Registrando…" : "Confirmar e registrar solicitação"}
              </MarkinaButton>
              <MarkinaButton type="button" variant="secondary" disabled={globalBackupSubmitting} onClick={cancelGlobalBackupAction}>Cancelar</MarkinaButton>
            </div>
          </form> : null}
          <small className={styles.observed}>Estados desconhecidos não são repetidos automaticamente. Uma tentativa nova exige ação explícita e mantém vínculo com o recibo anterior.</small>
        </article>
        <article className={styles.sourceCard}>
          <header className={styles.panelHeader}>
            <h3>Recuperação global do PostgreSQL</h3>
            <StatusBadge tone={sourceStateTone(postgresRestore)}>{sourceStateLabel(postgresRestore, "Recuperação global do PostgreSQL")}</StatusBadge>
          </header>
          <p>{sourceOriginLabel(postgresRestore)}</p>
          <small className={styles.observed}>{sourceEvidenceDateLabel(postgresRestore)}. Nenhum restore é iniciado nesta consulta.</small>
        </article>
        <article className={styles.sourceCard}>
          <header className={styles.panelHeader}>
            <h3>Arquivo frio de mídia</h3>
            <StatusBadge tone={sourceStateTone(archive)}>{sourceStateLabel(archive, "Arquivo frio de mídia")}</StatusBadge>
          </header>
          {mediaArchiveCycleLabel(archive) ? <p>Último estado do ciclo registrado: {mediaArchiveCycleLabel(archive)}</p> : null}
          <p>{sourceOriginLabel(archive)}</p>
          <small className={styles.observed}>{sourceEvidenceDateLabel(archive)}. O catálogo local não confirma disponibilidade remota.</small>
        </article>
        <article className={styles.sourceCard}>
          <header className={styles.panelHeader}>
            <h3>Recuperação de mídia</h3>
            <StatusBadge tone={sourceStateTone(mediaRestore)}>{sourceStateLabel(mediaRestore, "Recuperação de mídia")}</StatusBadge>
          </header>
          {mediaRestoreOperationLabel(mediaRestore) ? <p>Operação de recuperação registrada: {mediaRestoreOperationLabel(mediaRestore)}</p> : null}
          <p>{sourceOriginLabel(mediaRestore)}</p>
          <small className={styles.observed}>{sourceEvidenceDateLabel(mediaRestore)}. O registro local não confirma disponibilidade remota da mídia.</small>
        </article>
      </> : null}
    </SurfaceCard>
  </div>;
}
