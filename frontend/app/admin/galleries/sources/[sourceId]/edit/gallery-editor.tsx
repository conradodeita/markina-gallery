"use client";
import { confirmDuplicateJpegs, isJpegFilename, jpegStorageKey, UploadJpegError, uploadJpeg } from "../../../../../upload-jpeg";
import {
  notifyPhotographerOnboardingGate,
  photographerOnboardingSettingsHref,
} from "../../../../../photographer-onboarding-gate";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ChangeEvent, type FormEvent, type MouseEvent, useEffect, useMemo, useRef, useState } from "react";

import { MarkinaButton, StatusBadge, SystemState } from "../../../../../ui-kit";
import {
  ClientCreateForm,
  type ClientDirectoryItem,
  ClientEditorDialog,
} from "../../../../clients/client-controls";
import { ClientGalleryCard, type ClientGalleryRow } from "../../../client-gallery-card";
import { FolderUploadProgress, type FolderUpload } from "../../../folder-upload-progress";
import { FolderDeadlineFields } from "../../../folder-deadline-fields";
import { folderAccessStatusLabel, mediaArchiveStatusLabel, type MediaArchiveStatus } from "../../../../../media-archive-status";
import { useFolderAccessClock } from "../../../../../use-folder-access-clock";
import { FolderProcessingPanel } from "../../../folder-processing-panel";
import { isDefinitiveUploadRejection, useCreditUploadStatus } from "../../../../credits/credit-upload-status";
import { GlobalPixSummary, type GlobalPix } from "../../../../settings/pix-panel";
import { formatBrazilianCurrency, maskBrazilianCurrencyInput, parseBrazilianCurrency, type PriceTier } from "../../../pricing-rules";
import {
  PhotographerUploadTermsDialog,
  type PhotographerUploadTermsDialogView,
  type PhotographerUploadTermsDocument,
} from "../../../../photographer-upload-terms-dialog";

type StepId = "ajustes" | "vendas" | "detalhes" | "imagens" | "clientes";
type EditorStep = { id: StepId; label: string; status: "complete" | "pending" | "unavailable"; available: boolean };
type CoverReadiness = { status: "missing" | "processing" | "failed" | "ready"; message: string };
type Editor = { cover_readiness?: CoverReadiness; gallery: { id: string; name: string; event_name: string; description: string; active: boolean; access_mode: "standard" | "invite_only" | "collective_protected"; unlisted_link: string | null; public_link?: { status: string; capability_id: string | null; expires_at: string | null; secret_available: boolean }; cover_photo_id: string | null; cover_preview_url: string | null; folder_display_mode: string; cover_title_font: string; cover_title_color: string; cover_title_size: number; cover_title_position: string }; steps: EditorStep[]; counts: { folders: number; registrations: number; derived_galleries: number }; capabilities: Record<string, boolean>; actions: { can_create_folder: boolean; can_upload: boolean; can_complete?: boolean } };
type PublicationCounts = { published: number; ready_to_publish: number; processing: number; failed: number };
type Folder = { can_renew_deadline?: boolean; audience_scope?: "all" | "selected"; client_names?: string[]; id: string; name: string; status: string; position: number; photo_count: number; preview_url: string | null; media_state?: MediaArchiveStatus; released_at: string | null; access_duration_days?: number | null; access_expires_at?: string | null; publication_counts?: PublicationCounts };
type Photo = { id: string; name: string; preview_url: string | null; status: string; publication_state?: "published" | "ready_to_publish" | "processing" | "failed"; available?: boolean; width?: number | null; height?: number | null; error: string | null; can_delete: boolean; is_cover: boolean };
type ClientRow = ClientGalleryRow;
type ClientOption = ClientDirectoryItem;
type PricingMode = "fixed" | "progressive" | "legacy_volume";
type PricingPreset = { id: string; code: string; name: string; label: string; version: number; active: boolean; tiers: PriceTier[] };
type PricingQuote = { quantity: number; parcels: Array<PriceTier & { quantity: number; subtotal_cents: number }>; base_total_cents: number; savings_cents: number; total_cents: number };
type SalesData = { payment_methods?: { available: boolean; pix_available: boolean; card_available: boolean }; payment_required?: boolean; available: boolean; reason?: string; capabilities: string[]; pricing_mode: PricingMode; fixed_unit_price_cents: number | null; progressive_pricing_preset_id: string | null; pricing_snapshot: Record<string, unknown> | null; pricing_review_required: boolean; tiers: PriceTier[]; pix: GlobalPix; sales_message: string; favorites_enabled: boolean; comments_enabled: boolean };
type GalleryLink = { status: "active" | "unavailable" | "legacy_unrecoverable"; capability_id: string | null; expires_at: string | null; secret_available: boolean; link: string | null };
type FontOption = { token: string; label: string; category: "sans" | "editorial" | "handwritten"; css_family: string };
type CoverOption = { id: string; name: string; source: "content" | "cover_assets"; status: "ready" | "processing" | "failed"; preview_url: string | null; width: number | null; height: number | null; error?: string | null };
type DetailsData = { cover_readiness?: CoverReadiness; available: boolean; capabilities: string[]; font_options: FontOption[]; cover_options: CoverOption[]; settings: { cover_photo_id: string | null; cover_preview_url: string | null; cover_title_font: string; cover_title_color: string; cover_title_size: number; cover_title_position: string } };
type VisualPreview = { folder_display_mode: string; cover_title_font: string; cover_title_color: string; cover_title_size: number; cover_title_position: string };
type UnlinkPreview = { operation_type: "unlink_client"; target: { parent_gallery_id: string; parent_gallery_name: string; client_id: string; client_name: string }; inventory: { remove: Record<string, number>; preserve: Record<string, number | Record<string, number>> }; consequences: { gallery_relationship_removed: boolean; private_gallery_removed: boolean; client_preserved: boolean; commercial_history_preserved: boolean; other_gallery_relationships_preserved: boolean; restoration_available_after_start: boolean } };
type LifecycleOperation = { operation_id: string; status: string; status_url: string; last_error: string | null; progress: { label: string; percent: number; failed_step: string | null }; actions: { can_cancel: boolean; can_retry: boolean; should_poll: boolean; poll_after_ms: number | null } };
type PhotoBulkDeleteResult = { deleted_ids?: string[]; blocked_ids?: string[]; missing_ids?: string[] };
type PhotographerOnboardingUploadStatus = { profile_complete: boolean; terms_accepted: boolean; terms_available: boolean };
type PhotographerOnboardingGateDetail = { code: "photographer_onboarding_required"; settings_url?: string; profile_complete?: boolean; terms_accepted?: boolean };

class PhotographerOnboardingGateError extends Error {
  constructor(readonly detail: PhotographerOnboardingGateDetail) {
    super("O upload precisa de uma etapa de onboarding.");
    this.name = "PhotographerOnboardingGateError";
  }
}

const PHOTO_BULK_DELETE_BATCH_SIZE = 100;

export function photoBulkDeleteBatches(photoIds: string[]) {
  const uniquePhotoIds = [...new Set(photoIds)];
  return Array.from(
    { length: Math.ceil(uniquePhotoIds.length / PHOTO_BULK_DELETE_BATCH_SIZE) },
    (_, index) => uniquePhotoIds.slice(
      index * PHOTO_BULK_DELETE_BATCH_SIZE,
      (index + 1) * PHOTO_BULK_DELETE_BATCH_SIZE,
    ),
  );
}

function bulkDeleteMessage(result: Required<PhotoBulkDeleteResult>) {
  const parts = [`${result.deleted_ids.length} foto(s) excluída(s)`];
  if (result.blocked_ids.length) parts.push(`${result.blocked_ids.length} protegida(s) por regra comercial`);
  if (result.missing_ids.length) parts.push(`${result.missing_ids.length} já ausente(s)`);
  return `${parts.join("; ")}.`;
}

const stepOrder: StepId[] = ["ajustes", "vendas", "detalhes", "imagens", "clientes"];
function folderPublicationClass(folder: Folder) {
  if (folder.publication_counts?.failed) return "has-failures";
  if (folder.publication_counts?.processing) return "is-processing";
  if (folder.publication_counts?.ready_to_publish) return "is-ready";
  if (folder.publication_counts?.published) return "is-published";
  return "is-empty";
}

function FolderPublicationSummary({ folder, at }: { folder: Folder; at: number }) {
  if (folder.media_state && folder.media_state !== "available") return <span className="folder-publication-summary"><small>Seleções e histórico preservados</small></span>;
  const counts = folder.publication_counts ?? { published: folder.status === "released" ? folder.photo_count : 0, ready_to_publish: 0, processing: 0, failed: 0 };
  const expired = folder.access_expires_at && Date.parse(folder.access_expires_at) <= at;
  return <span className="folder-publication-summary" aria-label={`Publicação de ${folder.name}`}>
    <small className="is-published">{counts.published} {expired ? "prévias prontas" : "disponíveis"}</small>
    <small className="is-ready">{counts.ready_to_publish} aguardando liberação automática</small>
    <small className="is-processing">{counts.processing} preparando prévia</small>
    <small className="has-failures">{counts.failed} falhas</small>
  </span>;
}

async function jsonRequest(path: string, init?: RequestInit, options: { notifyOnboardingGate?: boolean } = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...init });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    if (detail?.code === "photographer_onboarding_required") {
      if (options.notifyOnboardingGate !== false) notifyPhotographerOnboardingGate(detail);
      throw new PhotographerOnboardingGateError(detail as PhotographerOnboardingGateDetail);
    }
    notifyPhotographerOnboardingGate(detail);
    throw new Error(typeof detail === "string" ? detail : detail?.message ?? "Não foi possível concluir a operação.");
  }
  return response.status === 204 ? { cleanup_pending: response.headers.get("X-Asset-Cleanup") === "failed" } : response.json();
}

async function responseJson(response: Response): Promise<unknown> {
  return response.json().catch(() => null);
}

function isPhotographerOnboardingUploadStatus(value: unknown): value is PhotographerOnboardingUploadStatus {
  if (!value || typeof value !== "object") return false;
  const status = value as Record<string, unknown>;
  return typeof status.profile_complete === "boolean"
    && typeof status.terms_accepted === "boolean"
    && typeof status.terms_available === "boolean";
}

function isPhotographerUploadTermsDocument(value: unknown): value is PhotographerUploadTermsDocument {
  if (!value || typeof value !== "object") return false;
  const terms = value as Record<string, unknown>;
  return typeof terms.version === "string" && terms.version.trim().length > 0
    && typeof terms.text === "string" && terms.text.trim().length > 0
    && (terms.test_only === undefined || typeof terms.test_only === "boolean");
}

async function readFolderSummaries(sourceId: string) {
  const folders: Folder[] = [];
  let offset = 0;
  while (true) {
    const page = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/folders?include_restricted=true&limit=100&offset=${offset}`);
    const batch: Folder[] = page.folders ?? [];
    folders.push(...batch);
    offset += batch.length;
    if (!batch.length || offset >= (page.total ?? offset)) return { folders };
  }
}

export default function GalleryEditor({ sourceId, step, initialFolderId = "" }: { sourceId: string; step: string; initialFolderId?: string }) {
  const router = useRouter();
  const currentStep = step as StepId;
  const [editor, setEditor] = useState<Editor | null>(null);
  const [folders, setFolders] = useState<Folder[]>([]);
  const observedAt = useFolderAccessClock(folders);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [selectedPhotoIds, setSelectedPhotoIds] = useState<string[]>([]);
  const [expandedPhoto, setExpandedPhoto] = useState<Photo | null>(null);
  const [openFolderId, setOpenFolderId] = useState("");
  const [linkedClients, setLinkedClients] = useState<ClientRow[]>([]);
  const [clientOptions, setClientOptions] = useState<ClientOption[]>([]);
  const [clientQuery, setClientQuery] = useState("");
  const [clientEditTarget, setClientEditTarget] = useState<ClientOption | null>(null);
  const [sales, setSales] = useState<SalesData | null>(null);
  const [salesError, setSalesError] = useState("");
  const [pricingPresets, setPricingPresets] = useState<PricingPreset[]>([]);
  const [fixedPriceInput, setFixedPriceInput] = useState("R$ 0,00");
  const [quoteQuantity, setQuoteQuantity] = useState(60);
  const [pricingQuote, setPricingQuote] = useState<PricingQuote | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [confirmLegacyConversion, setConfirmLegacyConversion] = useState(false);
  const [publicLink, setPublicLink] = useState<GalleryLink | null>(null);
  const [accessBusy, setAccessBusy] = useState("");
  const [dirty, setDirty] = useState(false);
  const [savingStep, setSavingStep] = useState(false);
  const [details, setDetails] = useState<DetailsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [uploadTermsDialog, setUploadTermsDialog] = useState<PhotographerUploadTermsDialogView | null>(null);
  const [uploadTermsAccepted, setUploadTermsAccepted] = useState(false);
  const [uploadTermsAccepting, setUploadTermsAccepting] = useState(false);
  const [uploadTermsAcceptanceConfirmed, setUploadTermsAcceptanceConfirmed] = useState(false);
  const [uploadTermsAcceptanceError, setUploadTermsAcceptanceError] = useState("");
  const [uploadPreflightBusy, setUploadPreflightBusy] = useState(false);
  const [bulkDeleteBusy, setBulkDeleteBusy] = useState(false);
  const [folderDeleteBusy, setFolderDeleteBusy] = useState(false);
  const [folderRenameBusy, setFolderRenameBusy] = useState(false);
  const [uploads, setUploads] = useState<Record<string, FolderUpload>>({});
  const creditUpload = useCreditUploadStatus(currentStep === "imagens");
  const uploading = Object.values(uploads).some((upload) => upload.phase === "uploading");
  const selectedFolderId = useRef("");
  const photoRequestVersion = useRef(0);

  const [failed, setFailed] = useState(false);
  const [visualPreview, setVisualPreview] = useState<VisualPreview | null>(null);
  const [unlinkPreview, setUnlinkPreview] = useState<UnlinkPreview | null>(null);
  const [unlinkOperation, setUnlinkOperation] = useState<LifecycleOperation | null>(null);
  const [unlinkBusy, setUnlinkBusy] = useState(false);
  const [unlinkTarget, setUnlinkTarget] = useState<{ clientId: string; name: string } | null>(null);
  const [unlinkError, setUnlinkError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [detailsPollingError, setDetailsPollingError] = useState("");
  const [detailsPollingRetry, setDetailsPollingRetry] = useState(0);
  const previewDialog = useRef<HTMLDivElement>(null);
  const uploadInput = useRef<HTMLInputElement>(null);
  const coverUploadInput = useRef<HTMLInputElement>(null);
  const uploadForm = useRef<HTMLFormElement>(null);
  const uploadPreflightBusyRef = useRef(false);
  const unlinkIdempotencyKey = useRef("");
  const loadedStep = useRef<StepId | null>(null);

  useEffect(() => {
    if (currentStep !== "clientes") return;
    let active = true;
    const refreshClients = () => {
      void jsonRequest(`/api/admin/parent-galleries/${sourceId}/clients`)
        .then((result) => { if (active) setLinkedClients(result.clients ?? []); })
        .catch(() => { if (active) setMessage("Não foi possível atualizar os pagamentos. Tente novamente."); });
    };
    window.addEventListener("focus", refreshClients);
    return () => { active = false; window.removeEventListener("focus", refreshClients); };
  }, [currentStep, sourceId]);

  useEffect(() => {
    if (expandedPhoto) previewDialog.current?.focus();
  }, [expandedPhoto]);

  useEffect(() => {
    if (!dirty) return;
    const warnBeforeUnload = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener("beforeunload", warnBeforeUnload);
    return () => window.removeEventListener("beforeunload", warnBeforeUnload);
  }, [dirty]);

  useEffect(() => {
    if (currentStep !== "detalhes" || !details?.cover_options?.some((option) => option.status === "processing")) return;
    let active = true;
    const timer = window.setTimeout(async () => {
      try {
        const nextDetails = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/details`) as DetailsData;
        if (!active) return;
        setDetails(nextDetails);
        setDetailsPollingError("");
      } catch (error) {
        if (!active) return;
        setDetailsPollingError(error instanceof Error ? error.message : "Não foi possível atualizar o estado da capa.");
      }
    }, 1500);
    return () => { active = false; window.clearTimeout(timer); };
  }, [currentStep, details, detailsPollingRetry, sourceId]);

  const pendingPublication = folders.some((folder) => folder.publication_counts?.processing);
  useEffect(() => {
    if (currentStep !== "imagens" || (!pendingPublication && !uploading)) return;
    let active = true;
    let inFlight = false;
    const timer = window.setInterval(async () => {
      if (inFlight) return;
      inFlight = true;
      const folderId = selectedFolderId.current;
      const version = photoRequestVersion.current;
      try {
        const [folderData, photoData] = await Promise.all([
          readFolderSummaries(sourceId),
          folderId ? jsonRequest(`/api/admin/photo-folders/${folderId}/photos`) : Promise.resolve(null),
        ]);
        if (!active) return;
        setFolders(folderData.folders ?? []);
        if (photoData && selectedFolderId.current === folderId && photoRequestVersion.current === version) {
          const nextPhotos: Photo[] = photoData.photos ?? [];
          setPhotos(nextPhotos);
          setSelectedPhotoIds((current) => current.filter((id) => nextPhotos.some((photo) => photo.id === id)));
        }
      } catch (error) {
        if (active) setMessage(error instanceof Error ? error.message : "Não foi possível atualizar o progresso.");
      } finally { inFlight = false; }
    }, 1500);
    return () => { active = false; window.clearInterval(timer); };
  }, [currentStep, pendingPublication, uploading, sourceId]);

  useEffect(() => {
    if (!unlinkOperation?.actions.should_poll) return;
    const timer = window.setTimeout(async () => {
      try {
        const nextOperation = await jsonRequest(`/api${unlinkOperation.status_url}`) as LifecycleOperation;
        setUnlinkOperation(nextOperation);
        if (nextOperation.status === "completed") setRefresh((value) => value + 1);
      } catch (error) {
        setUnlinkError(error instanceof Error ? error.message : "Não foi possível atualizar a desvinculação.");
      }
    }, unlinkOperation.actions.poll_after_ms ?? 1000);
    return () => window.clearTimeout(timer);
  }, [unlinkOperation]);

  useEffect(() => {
    let active = true;
    const isInitialStepLoad = loadedStep.current !== currentStep;
    queueMicrotask(() => {
      if (!active) return;
      if (isInitialStepLoad) setLoading(true);
      setFailed(false);
    });
    const editorRequest = jsonRequest(`/api/admin/parent-galleries/${sourceId}/editor`);
    let sectionRequest: Promise<unknown> = Promise.resolve(null);
    if (currentStep === "ajustes") sectionRequest = jsonRequest(`/api/admin/parent-galleries/${sourceId}/settings`);
    if (currentStep === "vendas") sectionRequest = Promise.all([
      jsonRequest(`/api/admin/parent-galleries/${sourceId}/sales`),
      jsonRequest("/api/admin/pricing-presets"),
    ]);
    if (currentStep === "detalhes") sectionRequest = jsonRequest(`/api/admin/parent-galleries/${sourceId}/details`);
    if (currentStep === "imagens") sectionRequest = readFolderSummaries(sourceId);
    if (currentStep === "clientes") sectionRequest = Promise.all([
      jsonRequest(`/api/admin/parent-galleries/${sourceId}/clients`),
      jsonRequest(`/api/admin/clients${clientQuery ? `?query=${encodeURIComponent(clientQuery)}` : ""}`),
      jsonRequest(`/api/admin/parent-galleries/${sourceId}/public-link`),
    ]);
    Promise.all([editorRequest, sectionRequest])
      .then(([editorData, sectionData]) => {
        if (!active) return;
        setEditor(editorData as Editor);
        const visual = (editorData as Editor).gallery;
        setVisualPreview((current) => current ?? { folder_display_mode: visual.folder_display_mode ?? "individual", cover_title_font: visual.cover_title_font ?? "system-sans", cover_title_color: visual.cover_title_color ?? "#FFFFFF", cover_title_size: visual.cover_title_size ?? 32, cover_title_position: visual.cover_title_position ?? "bottom-left" });
        if (currentStep === "vendas") {
          const [salesData, presetData] = sectionData as [SalesData, { presets: PricingPreset[] }];
          setSales(salesData);
          setSalesError("");
          setPricingPresets(presetData.presets ?? []);
          setFixedPriceInput(formatBrazilianCurrency(salesData.fixed_unit_price_cents ?? salesData.tiers?.[0]?.unit_price_cents ?? 0));
          setConfirmLegacyConversion(false);
          setPricingQuote(null);
        }
        if (currentStep === "detalhes") {
          setDetails(sectionData as DetailsData);
          setDetailsPollingError("");
        }
        if (currentStep === "imagens") {
          const folderData = sectionData as { folders: Folder[] };
          setFolders(folderData.folders ?? []);
          const currentFolderId = selectedFolderId.current;
          const requested = currentFolderId && folderData.folders?.some((folder) => folder.id === currentFolderId)
            ? currentFolderId : initialFolderId && folderData.folders?.some((folder) => folder.id === initialFolderId) ? initialFolderId : "";
          if (requested) queueMicrotask(() => inspectFolder(requested));
        }
        if (currentStep === "clientes") {
          const [clientData, optionData, linkData] = sectionData as [{ clients: ClientRow[] }, { clients: ClientOption[] }, GalleryLink];
          setLinkedClients(clientData.clients ?? []);
          setClientOptions(optionData.clients ?? []);
          setPublicLink(linkData);
        }
        loadedStep.current = currentStep;
      })
      .catch(() => { if (active) { if (isInitialStepLoad) setFailed(true); else setMessage("Não foi possível atualizar a galeria. Tente novamente."); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [clientQuery, currentStep, initialFolderId, refresh, sourceId]);

  const currentIndex = stepOrder.indexOf(currentStep);
  const previous = currentIndex > 0 ? stepOrder[currentIndex - 1] : null;
  const next = currentIndex < stepOrder.length - 1 ? stepOrder[currentIndex + 1] : null;
  const selectedFolder = useMemo(
    () => folders.find((folder) => folder.id === openFolderId) ?? null,
    [folders, openFolderId],
  );
  const currentCover = details?.cover_options?.find((option) => option.id === details.settings?.cover_photo_id) ?? details?.cover_options?.[0] ?? null;
  const coverPreviewUrl = currentCover?.preview_url ?? details?.settings?.cover_preview_url ?? editor?.gallery.cover_preview_url ?? null;
  const coverReadiness = details?.cover_readiness ?? editor?.cover_readiness;
  const coverReady = coverReadiness?.status === "ready" && !detailsPollingError;
  const coverRequiredMessage = coverReadiness?.message ?? "Defina uma imagem de capa para salvar Detalhes e concluir a galeria.";
  const titleFontFamily = details?.font_options?.find((option) => option.token === visualPreview?.cover_title_font)?.css_family ?? "var(--font-system-sans)";
  const activeEditableForm = currentStep === "ajustes" ? "gallery-settings-step" : currentStep === "vendas" ? "gallery-sales-step" : currentStep === "detalhes" ? "gallery-details-step" : null;

  function confirmDiscard(event: MouseEvent<HTMLAnchorElement>) {
    if (!dirty) return;
    if (!window.confirm("Descartar as alterações ainda não salvas desta etapa?")) {
      event.preventDefault();
      return;
    }
    setDirty(false);
  }

  function advanceAfterSave() {
    setDirty(false);
    if (next) router.push(`/admin/galleries/sources/${sourceId}/edit/${next}`);
  }

  async function mutate(path: string, method: string, body?: object) {
    try {
      const data = await jsonRequest(path, {
        method,
        headers: body ? { "content-type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      setMessage("Alteração salva com sucesso.");
      setRefresh((value) => value + 1);
      return data;
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível concluir a operação.");
      return null;
    }
  }

  async function renameFolder(folder: Folder) {
    if (folderRenameBusy || folderDeleteBusy || bulkDeleteBusy || uploading) return;
    const proposedName = window.prompt("Novo nome da pasta", folder.name);
    if (proposedName === null) return;
    const name = proposedName.trim();
    if (!name) { setMessage("Informe um nome para a pasta."); return; }
    setFolderRenameBusy(true);
    try {
      const result = await jsonRequest(`/api/admin/photo-folders/${folder.id}`, {
        method: "PATCH",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ name }),
      });
      setFolders((current) => current.map((item) => item.id === folder.id
        ? { ...item, name: result.name ?? name } : item));
      setMessage("Nome da pasta atualizado.");
      setRefresh((value) => value + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível renomear a pasta.");
    } finally { setFolderRenameBusy(false); }
  }

  async function inspectFolder(folderId: string) {
    if (selectedFolderId.current !== folderId) { setPhotos([]); setSelectedPhotoIds([]); }
    selectedFolderId.current = folderId;
    setOpenFolderId(folderId);
    const version = ++photoRequestVersion.current;
    if (!folderId) return;
    try {
      const data = await jsonRequest(`/api/admin/photo-folders/${folderId}/photos`);
      if (selectedFolderId.current === folderId && photoRequestVersion.current === version) setPhotos(data.photos ?? []);
    } catch (error) {
      if (selectedFolderId.current === folderId && photoRequestVersion.current === version) setMessage(error instanceof Error ? error.message : "Não foi possível abrir a pasta.");
    }
  }

  async function deleteFolder(folder: Folder) {
    if (folderDeleteBusy || !window.confirm(`Excluir a pasta “${folder.name}” e suas ${folder.photo_count} foto(s)? As fotos serão removidas também das galerias que as utilizam. Nomes das fotos, seleções e todos os estados financeiros permanecem no histórico, sem imagens. Esta ação não pode ser desfeita.`)) return;
    setFolderDeleteBusy(true);
    try {
      const result = await jsonRequest(`/api/admin/photo-folders/${folder.id}`, { method: "DELETE" });
      if (openFolderId === folder.id) { selectedFolderId.current = ""; ++photoRequestVersion.current; setOpenFolderId(""); setPhotos([]); setSelectedPhotoIds([]); setExpandedPhoto(null); }
      setFolders((current) => current.filter((item) => item.id !== folder.id));
      setMessage(result?.cleanup_pending ? "Pasta removida. A limpeza dos arquivos continuará em segundo plano." : "Pasta e fotos excluídas.");
      setRefresh((value) => value + 1);
    } catch (error) { setMessage(error instanceof Error ? error.message : "Não foi possível excluir a pasta."); }
    finally { setFolderDeleteBusy(false); }
  }

  async function deletePhoto(photo: Photo) {
    if (!window.confirm(`Excluir ${photo.name}? Esta ação não pode ser desfeita.`)) return;
    try {
      const result = await jsonRequest(`/api/admin/photo-folders/${openFolderId}/photos/${photo.id}`, { method: "DELETE" });
      setMessage(result?.cleanup_pending ? "Foto removida. A limpeza do arquivo continuará em segundo plano." : "Foto excluída da pasta.");
      setExpandedPhoto(null);
      await inspectFolder(openFolderId);
      setRefresh((value) => value + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível excluir a foto.");
    }
  }

  async function deleteSelectedPhotos() {
    if (bulkDeleteBusy) return;
    const batches = photoBulkDeleteBatches(selectedPhotoIds);
    const uniquePhotoIds = batches.flat();
    const selectedSet = new Set(uniquePhotoIds);
    const eligible = photos.filter((photo) => selectedSet.has(photo.id) && photo.can_delete);
    if (!eligible.length) return;
    if (!window.confirm(`Excluir ${eligible.length} foto(s) selecionada(s)? Esta ação não pode ser desfeita.`)) return;
    const result: Required<PhotoBulkDeleteResult> = { deleted_ids: [], blocked_ids: [], missing_ids: [] };
    let completedBatches = 0;
    let finalMessage = "";
    setBulkDeleteBusy(true);
    try {
      for (const batch of batches) {
        const batchResult = await jsonRequest(`/api/admin/photo-folders/${openFolderId}/photos`, {
          method: "DELETE",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ photo_ids: batch }),
        }) as PhotoBulkDeleteResult;
        result.deleted_ids.push(...(Array.isArray(batchResult?.deleted_ids) ? batchResult.deleted_ids : []));
        result.blocked_ids.push(...(Array.isArray(batchResult?.blocked_ids) ? batchResult.blocked_ids : []));
        result.missing_ids.push(...(Array.isArray(batchResult?.missing_ids) ? batchResult.missing_ids : []));
        completedBatches += 1;
      }
      finalMessage = bulkDeleteMessage(result);
    } catch (error) {
      const reason = error instanceof Error ? error.message : "Não foi possível excluir as fotos.";
      finalMessage = completedBatches
        ? `Resultado parcial: ${bulkDeleteMessage(result)} A exclusão não foi concluída: ${reason}`
        : reason;
    } finally {
      await inspectFolder(openFolderId);
      setRefresh((value) => value + 1);
      setMessage(finalMessage);
      setBulkDeleteBusy(false);
    }
  }

  async function saveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (savingStep) return;
    setSavingStep(true);
    const form = new FormData(event.currentTarget);
    const saved = await mutate(`/api/admin/parent-galleries/${sourceId}/settings`, "PATCH", {
      name: form.get("name"),
      event_name: form.get("event_name"),
      description: form.get("description"),
      active: form.get("active") === "on",
      ...(form.get("access_mode") ? { access_mode: form.get("access_mode") } : {}),
    });
    if (saved) advanceAfterSave();
    setSavingStep(false);
  }

  async function saveVisualSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (savingStep) return;
    if (!coverReady) {
      setMessage(detailsPollingError || coverRequiredMessage);
      return;
    }
    setSavingStep(true);
    const form = new FormData(event.currentTarget);
    const saved = await mutate(`/api/admin/parent-galleries/${sourceId}/settings`, "PATCH", {
      cover_title_font: form.get("cover_title_font"), cover_title_color: form.get("cover_title_color"),
      cover_title_size: Number(form.get("cover_title_size")), cover_title_position: form.get("cover_title_position"),
    });
    if (saved) advanceAfterSave();
    setSavingStep(false);
  }

  function updateVisualPreview(event: FormEvent<HTMLFormElement>) {
    const form = new FormData(event.currentTarget);
    setVisualPreview({ folder_display_mode: visualPreview?.folder_display_mode ?? editor?.gallery.folder_display_mode ?? "individual", cover_title_font: String(form.get("cover_title_font") ?? "system-sans"), cover_title_color: String(form.get("cover_title_color") ?? "#FFFFFF"), cover_title_size: Number(form.get("cover_title_size") ?? 32), cover_title_position: String(form.get("cover_title_position") ?? "bottom-left") });
  }

  async function completeGallery() {
    if (savingStep) return;
    setSavingStep(true);
    try {
      const latest = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/editor`) as Editor;
      setEditor(latest);
      if (latest.actions.can_complete !== true || latest.cover_readiness?.status !== "ready") {
        setMessage(latest.cover_readiness?.message ?? coverRequiredMessage);
        return;
      }
      setDirty(false);
      router.push(`/admin/galleries/sources/${sourceId}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível verificar a capa. Tente novamente.");
    } finally {
      setSavingStep(false);
    }
  }

  async function saveSales(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sales || savingStep) return;
    setSalesError("");
    if (sales.payment_required !== false && sales.pricing_mode === "legacy_volume") {
      setSalesError("Escolha preço fixo ou uma tabela progressiva para converter a configuração legada.");
      return;
    }
    const fixedUnitPriceCents = sales.pricing_mode === "fixed"
      ? parseBrazilianCurrency(fixedPriceInput)
      : null;
    if (sales.payment_required !== false && sales.pricing_mode === "fixed" && (fixedUnitPriceCents === null || fixedUnitPriceCents <= 0)) {
      setSalesError("Informe o valor unitário como moeda brasileira, por exemplo R$ 7,00.");
      return;
    }
    if (sales.payment_required !== false && sales.pricing_mode === "progressive" && !sales.progressive_pricing_preset_id) {
      setSalesError("Escolha uma tabela de preço progressivo da sua conta.");
      return;
    }
    if (sales.payment_required !== false && !(sales.payment_methods?.available ?? sales.pix.checkout_available)) {
      setSalesError("Pagamento obrigatório exige ao menos uma forma de pagamento disponível. Configure o PIX ou habilite cartão em Configurações.");
      return;
    }
    setSavingStep(true);
    try {
      const saved = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/sales`, {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          payment_required: sales.payment_required !== false,
          pricing_mode: sales.payment_required !== false ? sales.pricing_mode : null,
          fixed_unit_price_cents: sales.payment_required !== false ? fixedUnitPriceCents : null,
          progressive_pricing_preset_id: sales.payment_required !== false && sales.pricing_mode === "progressive" ? sales.progressive_pricing_preset_id : null,
          confirm_legacy_conversion: confirmLegacyConversion,
          sales_message: sales.sales_message,
          favorites_enabled: sales.favorites_enabled,
          comments_enabled: sales.comments_enabled,
        }),
      }) as SalesData;
      setSales(saved);
      setFixedPriceInput(formatBrazilianCurrency(saved.fixed_unit_price_cents ?? saved.tiers?.[0]?.unit_price_cents ?? 0));
      setConfirmLegacyConversion(false);
      setMessage("Configuração de Vendas salva.");
      setRefresh((value) => value + 1);
      advanceAfterSave();
    } catch (error) {
      setSalesError(error instanceof Error ? error.message : "Não foi possível salvar a configuração de Vendas.");
    } finally {
      setSavingStep(false);
    }
  }

  async function simulatePricing() {
    if (!sales?.progressive_pricing_preset_id || quoteLoading) return;
    setQuoteLoading(true);
    setPricingQuote(null);
    try {
      const result = await jsonRequest(`/api/admin/pricing-presets/${sales.progressive_pricing_preset_id}/quote?quantity=${quoteQuantity}`) as PricingQuote;
      setPricingQuote(result);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível simular o valor.");
    } finally {
      setQuoteLoading(false);
    }
  }

  async function copyAccessLink(link: string | null, label: string) {
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link);
      setMessage(`${label} copiado.`);
    } catch {
      setMessage("Não foi possível copiar automaticamente. Selecione o endereço exibido.");
    }
  }

  async function createPublicLink() {
    if (accessBusy) return;
    setAccessBusy("public-create");
    try {
      const result = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/public-link`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: "{}",
      }) as GalleryLink;
      setPublicLink(result);
      setMessage("Link permanente da Galeria pública criado.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível atualizar o link público.");
    } finally {
      setAccessBusy("");
    }
  }

  async function saveFolderOrganization(event: ChangeEvent<HTMLSelectElement>) {
    const mode = event.target.value;
    const saved = await mutate(`/api/admin/parent-galleries/${sourceId}/settings`, "PATCH", { folder_display_mode: mode });
    if (saved) setVisualPreview((current) => current ? { ...current, folder_display_mode: mode } : current);
  }

  async function uploadCover(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      if (!isJpegFilename(file.name)) throw new Error("Envie uma capa em JPEG.");
      const registered = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/cover-photos`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ filename: file.name, display_name: file.name, idempotency_key: crypto.randomUUID() }),
      });
      await uploadJpeg(`/api${registered.upload_url}`, file);
      setMessage("Capa definida e enviada para processamento. A prévia será atualizada automaticamente.");
      setRefresh((value) => value + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível enviar a capa.");
    } finally {
      event.target.value = "";
    }
  }

  async function saveImagesAndAdvance() {
    if (savingStep) return;
    setSavingStep(true);
    try {
      const processing = folders.reduce((total, folder) => total + (folder.publication_counts?.processing ?? 0), 0);
      const failed = folders.reduce((total, folder) => total + (folder.publication_counts?.failed ?? 0), 0);
      setMessage(processing || failed
        ? `Organização salva. ${processing} foto(s) ainda preparando prévia e ${failed} com falha; as concluídas aparecem automaticamente.`
        : "Organização salva. As fotos processadas já estão disponíveis automaticamente.");
      advanceAfterSave();
    } finally {
      setSavingStep(false);
    }
  }

  async function createFolder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const created = await mutate(`/api/admin/parent-galleries/${sourceId}/folders`, "POST", {
      name: form.get("name"),
      access_duration_days: Number(form.get("access_duration_days")),
    });
    if (created) formElement.reset();
  }

  async function configureFolderDeadline(folder: Folder, event: FormEvent<HTMLFormElement>, renew = false) {
    event.preventDefault();
    if (savingStep) return;
    const form = event.currentTarget;
    const accessDurationDays = Number(new FormData(form).get("access_duration_days"));
    setSavingStep(true);
    try {
      await jsonRequest(`/api/admin/photo-folders/${folder.id}/${renew ? "renew-deadline" : "deadline"}`, {
        method: "PATCH",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ access_duration_days: accessDurationDays }),
      });
      setMessage(renew ? "Prazo renovado para todos os clientes autorizados da pasta. A contagem começa agora." : folder.released_at
        ? "Prazo configurado. A contagem começa agora."
        : "Prazo atualizado. A contagem começa quando você liberar a pasta.");
      setRefresh((value) => value + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Não foi possível configurar o prazo da pasta.");
    } finally {
      setSavingStep(false);
    }
  }

  function closeUploadTermsDialog() {
    setUploadTermsDialog(null);
    setUploadTermsAccepted(false);
    setUploadTermsAcceptanceConfirmed(false);
    setUploadTermsAcceptanceError("");
    window.setTimeout(() => uploadForm.current?.focus(), 0);
  }

  async function loadUploadTermsDialog(source: "preflight" | "fallback" | "refresh", notice = ""):
    Promise<"ready" | "blocked" | "legacy" | "other-gate"> {
    setUploadTermsDialog({ phase: "loading", message: "Validando os Termos de uso antes do upload…" });
    setUploadTermsAccepted(false);
    setUploadTermsAcceptanceConfirmed(false);
    setUploadTermsAcceptanceError("");
    try {
      const statusResponse = await fetch("/api/admin/onboarding", {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (statusResponse.status === 403 && source === "preflight") {
        // A rota exige cadastro ativo de fotógrafo SaaS. Contas legadas continuam sob o gate de upload existente.
        setUploadTermsDialog(null);
        return "legacy";
      }
      if (!statusResponse.ok) {
        setUploadTermsDialog({ phase: "blocked", message: "Não foi possível validar seu perfil e o aceite dos Termos. O upload continua bloqueado. Tente novamente ou confira Configurações." });
        return "blocked";
      }
      const statusPayload = await responseJson(statusResponse);
      if (!isPhotographerOnboardingUploadStatus(statusPayload)) {
        setUploadTermsDialog({ phase: "blocked", message: "A resposta de onboarding está indisponível ou incompleta. O upload continua bloqueado; confira Configurações." });
        return "blocked";
      }
      if (!statusPayload.profile_complete) {
        setUploadTermsDialog({ phase: "blocked", message: "Complete o perfil do fotógrafo em Configurações antes de aceitar os Termos de uso e enviar fotos." });
        return "blocked";
      }
      if (!statusPayload.terms_available) {
        setUploadTermsDialog({ phase: "blocked", message: "Os Termos de uso não estão disponíveis nesta configuração. O upload continua bloqueado; confira Configurações." });
        return "blocked";
      }
      if (statusPayload.terms_accepted) {
        if (source === "preflight") {
          setUploadTermsDialog(null);
          return "ready";
        }
        setUploadTermsDialog({ phase: "complete", message: "O servidor confirmou o aceite vigente dos Termos, mas esta tentativa de upload continua interrompida por outra etapa. Confira Configurações e inicie um novo upload manualmente." });
        return "other-gate";
      }

      const termsResponse = await fetch("/api/admin/onboarding/terms", {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!termsResponse.ok) {
        setUploadTermsDialog({ phase: "blocked", message: "Não foi possível carregar os Termos de uso vigentes. O upload continua bloqueado; tente novamente ou confira Configurações." });
        return "blocked";
      }
      const termsPayload = await responseJson(termsResponse);
      if (!isPhotographerUploadTermsDocument(termsPayload)) {
        setUploadTermsDialog({ phase: "blocked", message: "O documento vigente não pôde ser validado. O upload continua bloqueado; confira Configurações." });
        return "blocked";
      }
      const document: PhotographerUploadTermsDocument = {
        version: termsPayload.version,
        text: termsPayload.text,
        test_only: termsPayload.test_only === true,
      };
      setUploadTermsDialog({ phase: "terms", document, ...(notice ? { notice } : {}) });
      return "blocked";
    } catch {
      setUploadTermsDialog({ phase: "blocked", message: "Não foi possível validar os Termos de uso por uma falha de conexão. O upload continua bloqueado; tente novamente ou confira Configurações." });
      return "blocked";
    }
  }

  async function acceptUploadTerms() {
    if (uploadTermsDialog?.phase !== "terms" || !uploadTermsAccepted || uploadTermsAccepting) return;
    const { document } = uploadTermsDialog;
    setUploadTermsAccepting(true);
    setUploadTermsAcceptanceError("");
    try {
      const response = await fetch(document.test_only
        ? "/api/admin/onboarding/terms/test-acceptance"
        : "/api/admin/onboarding/terms/accept", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(document.test_only
          ? { accepted: true }
          : { version: document.version, accepted: true }),
      });
      const payload = await responseJson(response) as { terms_accepted?: unknown; version?: unknown; test_only?: unknown } | null;
      if (response.status === 409) {
        await loadUploadTermsDialog("refresh", "Os Termos ou o perfil mudaram durante a leitura. Confira a informação atualizada antes de confirmar novamente.");
        return;
      }
      if (!response.ok || payload?.terms_accepted !== true
        || (document.test_only ? payload.test_only !== true : payload.version !== document.version)) {
        setUploadTermsAcceptanceError("O aceite não foi confirmado. Seu upload continua bloqueado. Tente novamente ou confira Configurações.");
        return;
      }
      setUploadTermsAcceptanceConfirmed(true);
      setMessage("Termos aceitos. Nenhuma foto foi enviada automaticamente; retome o upload manualmente.");
    } catch {
      setUploadTermsAcceptanceError("Não foi possível confirmar o aceite. Seu upload continua bloqueado. Tente novamente ou confira Configurações.");
    } finally {
      setUploadTermsAccepting(false);
    }
  }

  async function uploadPhotos(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const folderField = formElement.elements.namedItem("folder") as HTMLInputElement | null;
    const folderId = folderField?.value ?? "";
    const input = formElement.elements.namedItem("jpeg") as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (!folderId || !files.length || uploading || uploadPreflightBusyRef.current) return;
    if (files.some((file) => !isJpegFilename(file.name))) {
      setMessage("Envie somente arquivos JPEG. Nenhum arquivo foi registrado.");
      input.value = "";
      return;
    }
    uploadPreflightBusyRef.current = true;
    setUploadPreflightBusy(true);
    let uploadTermsResult: "ready" | "blocked" | "legacy" | "other-gate" = "blocked";
    uploadTermsResult = await loadUploadTermsDialog("preflight");
    if (uploadTermsResult !== "ready" && uploadTermsResult !== "legacy") {
      uploadPreflightBusyRef.current = false;
      setUploadPreflightBusy(false);
      return;
    }

    const folderName = folders.find((folder) => folder.id === folderId)?.name ?? "Pasta";
    function updateUpload(value: Omit<FolderUpload, "folderId" | "folderName">) {
      setUploads((current) => ({ ...current, [folderId]: { folderId, folderName, ...value } }));
    }
    updateUpload({ phase: "uploading", current: 0, progress: 0, total: files.length });
    uploadPreflightBusyRef.current = false;
    setUploadPreflightBusy(false);
    let batchId: string | null = null;
    let firstFailure: { error: unknown; file: File; index: number } | null = null;
    let closeFailure: unknown = null;
    let onboardingGateFailure = false;
    let uploadFiles = files;
    let skippedDuplicates = 0;
    let duplicateIndexes = new Set<number>();
    try {
      const folderPhotos = await jsonRequest(`/api/admin/photo-folders/${folderId}/photos`) as {
        photos: Array<{ content_fingerprint?: string | null }>;
      };
      const review = await confirmDuplicateJpegs(files, (file) => file,
        folderPhotos.photos.map((photo) => photo.content_fingerprint));
      uploadFiles = review.items;
      skippedDuplicates = review.skippedCount;
      duplicateIndexes = new Set(review.confirmed ? review.duplicateIndexes : []);
      if (!uploadFiles.length) {
        updateUpload({ phase: "success", current: files.length, progress: files.length,
          total: files.length });
        setMessage(`${skippedDuplicates} foto(s) repetida(s) ignorada(s). Nenhuma foto nova para enviar.`);
        formElement.reset();
        return;
      }
      updateUpload({ phase: "uploading", current: 0, progress: 0, total: uploadFiles.length });
      if (folders.find((folder) => folder.id === folderId)?.audience_scope === "selected") {
        const batch = await jsonRequest(`/api/admin/photo-folders/${folderId}/upload-batches`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: "{}",
        });
        batchId = batch.id;
      }
      try {
        for (const [index, file] of uploadFiles.entries()) {
          updateUpload({ phase: "uploading", current: index + 1, progress: index, total: uploadFiles.length, filename: file.name });
          let photoId: string | null = null;
          try {
            const storageKey = await jpegStorageKey(sourceId, folderId, file);
            const photo = await jsonRequest(`/api/admin/photo-folders/${folderId}/photos`, {
              method: "POST",
              headers: { "content-type": "application/json" },
              body: JSON.stringify({ filename: file.name, storage_key: storageKey,
                allow_duplicate_content: duplicateIndexes.has(index),
                ...(batchId ? { upload_batch_id: batchId } : {}) }),
            }, { notifyOnboardingGate: false });
            const registeredPhotoId = typeof photo.id === "string" ? photo.id : "";
            if (!registeredPhotoId) throw new Error("O servidor não confirmou o cadastro da foto.");
            photoId = registeredPhotoId;
            creditUpload.startPhoto(registeredPhotoId, file.name);
            await uploadJpeg(`/api/admin/photo-assets/${registeredPhotoId}/source`, file, () => updateUpload({ phase: "uploading", current: index + 1, progress: index, total: uploadFiles.length, filename: file.name, waiting: true }),
              (loaded, total) => updateUpload({ phase: "uploading", current: index + 1, progress: index + loaded / Math.max(total, 1), total: uploadFiles.length, filename: file.name }),
              { notifyOnboardingGate: false });
            await creditUpload.refreshPhoto(registeredPhotoId, file.name);
          } catch (error) {
            if (photoId) {
              void creditUpload.refreshPhoto(photoId, file.name, isDefinitiveUploadRejection(error));
            }
            firstFailure ??= { error, file, index };
            if (error instanceof PhotographerOnboardingGateError
              || (error instanceof UploadJpegError && error.onboardingGate)) {
              onboardingGateFailure = true;
              break;
            }
          }
        }
      } finally {
        if (batchId) {
          try {
            await jsonRequest(`/api/admin/photo-folders/${folderId}/upload-batches/${batchId}/close`, {
              method: "POST",
              headers: { "content-type": "application/json" },
              body: "{}",
            });
          } catch (error) {
            closeFailure = error;
          }
        }
      }
    } catch (error) {
      firstFailure ??= { error, file: files[0], index: 0 };
      if (error instanceof PhotographerOnboardingGateError
        || (error instanceof UploadJpegError && error.onboardingGate)) onboardingGateFailure = true;
    }
    if (onboardingGateFailure) {
      updateUpload({ phase: "error", current: firstFailure?.index ?? 0, total: uploadFiles.length,
        filename: firstFailure?.file.name ?? uploadFiles[0]?.name });
      const closeNotice = closeFailure ? " O lote parcial também não pôde ser encerrado; confira Configurações antes de uma nova tentativa." : "";
      setMessage(`O servidor interrompeu o upload por uma etapa de onboarding. Nenhuma próxima foto foi iniciada.${closeNotice}`);
      setRefresh((value) => value + 1);
      if (selectedFolderId.current === folderId) await inspectFolder(folderId);
      formElement.reset();
      await loadUploadTermsDialog("fallback");
      return;
    }
    if (closeFailure) {
      const error = closeFailure instanceof Error ? closeFailure.message : "Não foi possível encerrar o lote de upload.";
      updateUpload({ phase: "error", current: uploadFiles.length, total: uploadFiles.length, filename: firstFailure?.file.name ?? uploadFiles.at(-1)?.name });
      setMessage(firstFailure ? `${firstFailure.error instanceof Error ? firstFailure.error.message : `Falha ao enviar ${firstFailure.file.name}.`} ${error}` : error);
      return;
    }
    if (firstFailure) {
      updateUpload({ phase: "error", current: firstFailure.index, total: uploadFiles.length, filename: firstFailure.file.name });
      setMessage(firstFailure.error instanceof Error ? firstFailure.error.message : `Falha ao enviar ${firstFailure.file.name}.`);
    } else {
      updateUpload({ phase: "success", current: uploadFiles.length, total: uploadFiles.length });
      const skippedNote = skippedDuplicates ? `${skippedDuplicates} repetida(s) ignorada(s). ` : "";
      setMessage(`${skippedNote}${uploadFiles.length} foto(s) enviada(s). As prévias serão preparadas e disponibilizadas automaticamente.`);
    }
    setRefresh((value) => value + 1);
    if (selectedFolderId.current === folderId) await inspectFolder(folderId);
    formElement.reset();
  }

  async function bindClient(clientId: string, name: string) {
    const linked = await mutate(`/api/admin/parent-galleries/${sourceId}/clients/${clientId}`, "PUT", {});
    if (linked) setMessage(`${name} vinculada à galeria.`);
  }

  async function openUnlinkConfirmation(person: ClientRow) {
    setUnlinkBusy(true);
    setUnlinkTarget({ clientId: person.client_id, name: person.name });
    setUnlinkOperation(null);
    setUnlinkError("");
    try {
      const preview = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/clients/${person.client_id}/unlink-inventory`) as UnlinkPreview;
      unlinkIdempotencyKey.current = crypto.randomUUID();
      setUnlinkPreview(preview);
    } catch (error) {
      setUnlinkError(error instanceof Error ? error.message : "Não foi possível preparar a desvinculação.");
    } finally {
      setUnlinkBusy(false);
    }
  }

  async function confirmUnlink() {
    if (!unlinkPreview || unlinkBusy) return;
    setUnlinkBusy(true);
    setUnlinkError("");
    try {
      const operation = await jsonRequest(`/api/admin/parent-galleries/${sourceId}/clients/${unlinkPreview.target.client_id}`, {
        method: "DELETE",
        headers: { "Idempotency-Key": unlinkIdempotencyKey.current },
      }) as LifecycleOperation;
      setUnlinkOperation(operation);
      setUnlinkPreview(null);
    } catch (error) {
      setUnlinkError(error instanceof Error ? error.message : "Não foi possível iniciar a desvinculação.");
    } finally {
      setUnlinkBusy(false);
    }
  }

  async function unlinkOperationAction(action: "cancel" | "retry") {
    if (!unlinkOperation || unlinkBusy) return;
    setUnlinkBusy(true);
    setUnlinkError("");
    try {
      const operation = await jsonRequest(`/api/admin/gallery-lifecycle-operations/${unlinkOperation.operation_id}/${action}`, { method: "POST" }) as LifecycleOperation;
      setUnlinkOperation(operation);
      if (operation.status === "cancelled") setRefresh((value) => value + 1);
    } catch (error) {
      setUnlinkError(error instanceof Error ? error.message : "Não foi possível atualizar a desvinculação.");
    } finally {
      setUnlinkBusy(false);
    }
  }

  if (failed) return <SystemState tone="error" title="Galeria indisponível" detail="Não foi possível carregar o editor. Atualize a página ou entre novamente." />;
  if (loading || !editor) return <SystemState tone="loading" title="Abrindo a galeria" detail="Consultando etapas, permissões e conteúdo." />;

  return (
    <main className="admin-shell gallery-editor-shell">
      <div className="gallery-editor-heading">
        <div>
          <Link href="/admin/galleries" onClick={confirmDiscard}>← Galerias</Link>
          <p className="eyebrow">Galeria do evento · link não listado</p>
          <h1>{editor.gallery.name}</h1>
          <p className="intro">Organize as pastas, revise as fotos e vincule clientes sem sair desta galeria.</p>
        </div>
        <StatusBadge tone={editor.gallery.active ? "success" : "danger"}>{editor.gallery.active ? "Ativa" : "Bloqueada"}</StatusBadge>
      </div>
      <nav className="gallery-stepper" aria-label="Etapas da galeria">
        {editor.steps.map((item, index) => (
          <Link key={item.id} href={`/admin/galleries/sources/${sourceId}/edit/${item.id}`} onClick={item.id === currentStep ? undefined : confirmDiscard} aria-current={item.id === currentStep ? "step" : undefined} className={item.id === currentStep ? "is-current" : ""}>
            <span>{index + 1}</span><strong>{item.label}</strong><small>{item.status === "complete" ? "Concluída" : item.status === "unavailable" ? "Em breve" : "Pendente"}</small>
          </Link>
        ))}
      </nav>

      {currentStep === "ajustes" ? (
        <form id="gallery-settings-step" className="gallery-editor-panel gallery-settings-form" onSubmit={saveSettings} onChange={() => setDirty(true)}>
          <div className="section-heading"><div><p className="eyebrow">Etapa 1</p><h2>Ajustes da galeria</h2></div></div>
          <label>Título da galeria<input name="name" defaultValue={editor.gallery.name} required /></label>
          <label>Evento<input name="event_name" defaultValue={editor.gallery.event_name} /></label>
          <label>Descrição administrativa<textarea name="description" defaultValue={editor.gallery.description} rows={4} /><small className="field-hint">Uso interno do fotógrafo para registrar contexto, observações e pendências desta galeria.</small></label>
          {editor.gallery.access_mode === "collective_protected" ? <p role="status">Modo protegido legado: o acesso continua bloqueado. Escolher outro modo altera a possibilidade de entrada e navegação, sem ativar vínculos pendentes.</p> : null}
          <label>Modo de acesso<select name="access_mode" defaultValue={editor.gallery.access_mode === "collective_protected" ? "" : editor.gallery.access_mode}>{editor.gallery.access_mode === "collective_protected" ? <option value="">Manter modo protegido legado</option> : null}<option value="standard">Padrão</option><option value="invite_only">Somente convite individual</option></select><small className="field-hint">A autorização é aplicada pelo backend; nenhuma opção libera prévias antes do login.</small></label>
          <div className="access-mode-hints" role="region" aria-label="Como funcionam os modos de acesso"><article><strong>Padrão</strong><p>Quem recebe o link válido e confirma o código no WhatsApp pode entrar, sem cadastro prévio pelo fotógrafo.</p></article><article><strong>Somente convite individual</strong><p>Só entram clientes vinculadas pelo fotógrafo ou autorizadas por convite individual. Encaminhar o link geral não dá acesso a outra pessoa.</p></article><p>Nos dois modos, cada cliente vê as pastas comuns e somente as exclusivas atribuídas a ela. Seleções e compras continuam individuais.</p></div>
          <label className="gallery-toggle"><input name="active" type="checkbox" defaultChecked={editor.gallery.active} /> Galeria ativa</label>
        </form>
      ) : null}

      {currentStep === "vendas" ? (
        <section className="gallery-editor-panel">
          <p className="eyebrow">Etapa {currentIndex + 1}</p>
          <h2>Vendas</h2>
          {!sales?.available ? <SystemState title="Configuração comercial indisponível" detail={sales?.reason ?? "O backend não habilitou esta capacidade."} /> : (
            <form id="gallery-sales-step" className="gallery-sales-editor" onSubmit={saveSales} onChange={() => { setDirty(true); setSalesError(""); }}>
              {salesError ? <p className="form-message form-message--error" role="alert">{salesError}</p> : null}
              <fieldset className="gallery-sales-section">
                <legend>Preço das fotos</legend>
                <p>Escolha um valor fixo para qualquer quantidade ou aplique uma tabela progressiva cadastrada na sua conta. Pedidos existentes não são recalculados.</p>
                {sales.pricing_review_required || sales.pricing_mode === "legacy_volume" ? <div className="notice" role="alert"><strong>Configuração legada precisa de revisão.</strong><span>As faixas antigas não serão convertidas automaticamente. Escolha um dos modos abaixo e confirme a conversão.</span></div> : null}
                <div className="gallery-pricing-mode" role="radiogroup" aria-label="Modo de preço">
                  <label><input type="radio" name="pricing_mode" value="fixed" checked={sales.pricing_mode === "fixed"} onChange={() => { setSales((current) => current ? { ...current, pricing_mode: "fixed", progressive_pricing_preset_id: null } : current); setPricingQuote(null); }} /> Preço fixo por foto</label>
                  <label><input type="radio" name="pricing_mode" value="progressive" checked={sales.pricing_mode === "progressive"} onChange={() => setSales((current) => current ? { ...current, pricing_mode: "progressive", fixed_unit_price_cents: null } : current)} /> Preço progressivo por faixas</label>
                </div>
                {sales.pricing_mode === "fixed" ? <label>Valor unitário da foto<input name="fixed_unit_price" inputMode="numeric" value={fixedPriceInput} onChange={(event) => setFixedPriceInput(maskBrazilianCurrencyInput(event.target.value))} placeholder="R$ 7,00" required={sales.payment_required !== false} /></label> : null}
                {sales.pricing_mode === "progressive" ? <div className="gallery-progressive-pricing">
                  <label>Tabela da sua conta<select name="progressive_pricing_preset_id" value={sales.progressive_pricing_preset_id ?? ""} onChange={(event) => { setSales((current) => current ? { ...current, progressive_pricing_preset_id: event.target.value || null } : current); setPricingQuote(null); }} required={sales.payment_required !== false}><option value="">Selecione código — nome</option>{pricingPresets.map((preset) => <option key={preset.id} value={preset.id}>{preset.label}</option>)}</select></label>
                  {!pricingPresets.length ? <p className="field-hint">Nenhuma tabela ativa. <Link href="/admin/pricing">Cadastre uma tabela da sua conta</Link> antes de salvar.</p> : null}
                  <div className="gallery-pricing-simulator">
                    <label>Quantidade para simular<input type="number" min={1} max={10000} value={quoteQuantity} onChange={(event) => setQuoteQuantity(Number(event.target.value))} /></label>
                    <MarkinaButton type="button" variant="secondary" disabled={!sales.progressive_pricing_preset_id || quoteLoading} onClick={simulatePricing}>{quoteLoading ? "Calculando…" : "Simular valor"}</MarkinaButton>
                  </div>
                  {pricingQuote ? <div className="gallery-pricing-quote" aria-live="polite"><strong>{pricingQuote.quantity} fotos · {formatBrazilianCurrency(pricingQuote.total_cents)}</strong><span>Economia de {formatBrazilianCurrency(pricingQuote.savings_cents)}</span><dl>{pricingQuote.parcels.map((parcel) => <div key={parcel.minimum_quantity}><dt>{parcel.quantity} foto(s) a {formatBrazilianCurrency(parcel.unit_price_cents)}</dt><dd>{formatBrazilianCurrency(parcel.subtotal_cents)}</dd></div>)}</dl></div> : null}
                </div> : null}
                {sales.pricing_review_required || sales.pricing_mode === "legacy_volume" ? <label className="gallery-toggle"><input type="checkbox" checked={confirmLegacyConversion} onChange={(event) => setConfirmLegacyConversion(event.target.checked)} /> Confirmo a substituição das faixas legadas para esta galeria</label> : null}
              </fieldset>
              <fieldset className="gallery-sales-section">
                <legend>PIX da sua conta</legend>
                <GlobalPixSummary pix={sales.pix} />
                <Link href="/admin/settings#pix">Configurar PIX em Configurações</Link>
              </fieldset>
              <fieldset className="gallery-sales-section">
                <legend>Jornada da cliente</legend>
                <label className="gallery-toggle"><input type="checkbox" checked={sales.payment_required !== false} onChange={(event) => setSales((current) => current ? { ...current, payment_required: event.target.checked } : current)} /> Pagamento obrigatório?</label>
                {sales.payment_required === false ? <p>O sistema será usado somente para seleção. A cliente finaliza sem cobrança, com preços e totais ocultos.</p> : null}
                {sales.payment_required !== false ? <>
                  <p role="status">{(sales.payment_methods?.available ?? sales.pix.checkout_available)
                    ? `Recebimento disponível: ${[(sales.payment_methods?.pix_available ?? sales.pix.checkout_available) ? "PIX (padrão)" : null, sales.payment_methods?.card_available ? "Cartão de crédito" : null].filter(Boolean).join(" e ")}.`
                    : "Configure ao menos uma forma de pagamento da sua conta para salvar esta galeria com cobrança obrigatória."}</p>
                  <Link href="/admin/settings#pix">Configurar formas de pagamento</Link>
                </> : null}
                <label>Mensagem comercial<textarea name="sales_message" rows={4} value={sales.sales_message} onChange={(event) => setSales((current) => current ? { ...current, sales_message: event.target.value } : current)} /></label>
                <p>O prazo de acesso é definido individualmente em cada pasta de fotos.</p>
                <label className="gallery-toggle"><input name="favorites_enabled" type="checkbox" checked={sales.favorites_enabled} onChange={(event) => setSales((current) => current ? { ...current, favorites_enabled: event.target.checked } : current)} /> Permitir favoritos</label>
                <label className="gallery-toggle"><input name="comments_enabled" type="checkbox" checked={sales.comments_enabled} onChange={(event) => setSales((current) => current ? { ...current, comments_enabled: event.target.checked } : current)} /> Permitir comentários</label>
              </fieldset>
            </form>
          )}
        </section>
      ) : null}

      {currentStep === "detalhes" ? (
        <section className="gallery-editor-panel">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Etapa 3</p>
              <h2>Detalhes e apresentação</h2>
              <p className="gallery-scope-note">Configure como esta galeria será apresentada. A marca-d’água vale para as galerias da sua conta e fica em Configurações.</p>
            </div>
          </div>
          <form id="gallery-details-step" className="gallery-settings-form gallery-visual-settings" onSubmit={saveVisualSettings} onChange={(event) => { setDirty(true); updateVisualPreview(event); }}>
            <div className="gallery-customization-layout">
              <div className="gallery-customization-panels">
                <fieldset className="gallery-customization-panel">
                  <legend>Capa e título</legend>
                    <p>A capa é obrigatória para salvar esta etapa e concluir a galeria. Envie um JPEG; capas devem ser horizontais.</p>
                  {!coverReady ? <p className="gallery-scope-note" role="status">{coverRequiredMessage}</p> : null}
                  <input ref={coverUploadInput} type="file" accept="image/jpeg,.jpg,.jpeg" hidden onChange={uploadCover} />
                  <MarkinaButton type="button" variant="secondary" onClick={() => coverUploadInput.current?.click()}>{currentCover ? "Substituir imagem de capa" : "Enviar imagem de capa"}</MarkinaButton>
                  {currentCover ? <div className={`cover-upload-current cover-upload-current--${currentCover.status}`} role="status"><strong>{currentCover.name}</strong><small>{currentCover.status === "ready" ? "Capa pronta para apresentação" : currentCover.status === "failed" ? currentCover.error ?? "O processamento falhou. Envie novamente esta capa ou escolha outro JPEG." : "Processando a capa"}</small></div> : <p className="gallery-scope-note">Nenhuma imagem de capa enviada ainda.</p>}
                  {detailsPollingError ? <div className="cover-upload-current cover-upload-current--failed" role="alert"><small>{detailsPollingError}</small><MarkinaButton type="button" variant="secondary" onClick={() => { setDetailsPollingError(""); setDetailsPollingRetry((value) => value + 1); }}>Atualizar estado da capa</MarkinaButton></div> : null}
                  <label>Tipografia do título<select name="cover_title_font" defaultValue={details?.settings?.cover_title_font ?? editor.gallery.cover_title_font}>{details?.font_options?.map((option) => <option key={option.token} value={option.token}>{option.label} · {option.category === "handwritten" ? "Manuscrita" : option.category === "editorial" ? "Editorial" : "Sem serifa"}</option>)}</select></label>
                  <label>Cor do título<input name="cover_title_color" type="color" defaultValue={editor.gallery.cover_title_color} /></label>
                  <label>Tamanho do título<input name="cover_title_size" type="number" min={12} max={96} defaultValue={editor.gallery.cover_title_size} /></label>
                  <label>Posição do título<select name="cover_title_position" defaultValue={editor.gallery.cover_title_position}><option value="top-left">Superior esquerdo</option><option value="top-center">Superior centro</option><option value="top-right">Superior direito</option><option value="middle-left">Centro esquerdo</option><option value="middle-center">Centro</option><option value="middle-right">Centro direito</option><option value="bottom-left">Inferior esquerdo</option><option value="bottom-center">Inferior centro</option><option value="bottom-right">Inferior direito</option></select></label>
                </fieldset>
              </div>
              <aside className="gallery-customization-preview" aria-live="polite">
                <p className="eyebrow">Prévia da capa</p>
                {coverPreviewUrl ? <div className="gallery-customization-preview-image"><img src={`/api${coverPreviewUrl}`} alt="Prévia da capa da galeria" /><strong className={`title-${visualPreview?.cover_title_position ?? "bottom-left"}`} style={{ color: visualPreview?.cover_title_color, fontFamily: titleFontFamily, fontSize: `${Math.min(visualPreview?.cover_title_size ?? 24, 34)}px` }}>{editor.gallery.name}</strong></div> : <div className="gallery-customization-preview-empty"><strong>Envie uma capa para visualizar o título</strong><span>A capa ficará sem marca-d’água e continuará fora das pastas de conteúdo.</span></div>}
              </aside>
            </div>
          </form>
        </section>
      ) : null}

      {currentStep === "imagens" ? (
        <section className="gallery-editor-panel">
          <div className="section-heading"><div><p className="eyebrow">Etapa 4</p><h2>Imagens e pastas</h2></div><StatusBadge>{folders.length} pasta(s)</StatusBadge></div>
          <p className="gallery-scope-note">Crie pastas e revise os JPEGs. Cada foto fica disponível automaticamente assim que sua prévia protegida termina de processar.</p>
          <fieldset className="gallery-organization-panel">
            <legend>Organização das pastas</legend>
            <label>Exibição das pastas<select aria-label="Exibição das pastas" value={visualPreview?.folder_display_mode ?? editor.gallery.folder_display_mode} onChange={saveFolderOrganization}><option value="individual">Pastas lado a lado</option><option value="sequential">Sequência cronológica</option></select></label>
            <div className={`gallery-organization-preview gallery-organization-preview--${visualPreview?.folder_display_mode ?? editor.gallery.folder_display_mode}`} aria-label={(visualPreview?.folder_display_mode ?? editor.gallery.folder_display_mode) === "sequential" ? "Prévia em sequência cronológica" : "Prévia com pastas lado a lado"}><span>1</span><span>2</span><span>3</span></div>
            <p>{(visualPreview?.folder_display_mode ?? editor.gallery.folder_display_mode) === "sequential" ? "A galeria percorre todas as pastas em sequência cronológica." : "A cliente escolhe uma pasta por vez para navegar."}</p>
          </fieldset>
          <form className="gallery-inline-form gallery-folder-create-form" onSubmit={createFolder}>
            <label>Nome da nova pasta<input name="name" required placeholder="Ex.: Apresentação da manhã" /></label>
            <FolderDeadlineFields mode="creation" startsAt="release" />
            <MarkinaButton disabled={!editor.actions.can_create_folder}>Criar pasta</MarkinaButton>
          </form>
          <FolderUploadProgress uploads={uploads} wallet={creditUpload.wallet} walletState={creditUpload.walletState}
            creditItems={creditUpload.items} onVerifyPending={creditUpload.verifyPending} />
          {folders.length ? <div className="gallery-folder-grid">{folders.map((folder) => { const title = folder.audience_scope === "selected" && folder.client_names?.length ? `${folder.name} — ${folder.client_names.join(", ")}` : folder.name; return <article key={folder.id} className={`${folderPublicationClass(folder)} ${folder.id === openFolderId ? "is-open" : ""}`}><button type="button" aria-label={`Abrir pasta ${title}`} disabled={folderDeleteBusy || folderRenameBusy} onClick={() => inspectFolder(folder.id)}><span className="gallery-folder-cover">{folder.preview_url ? <img src={`/api${folder.preview_url}`} alt="" /> : null}<b>{folder.photo_count ? `${folder.photo_count} fotos` : "Pasta vazia"}</b></span><strong>{title}</strong><small>{folder.audience_scope === "selected" ? "Privada · " : "Pública · "}{folderAccessStatusLabel(folder, observedAt)}</small><FolderPublicationSummary folder={folder} at={observedAt} />{uploads[folder.id] ? <small>{uploads[folder.id].current}/{uploads[folder.id].total} · {uploads[folder.id].phase === "uploading" ? "Enviando" : uploads[folder.id].phase === "success" ? "Enviado" : "Interrompido"}</small> : null}</button><div className="gallery-folder-actions"><button type="button" className="link-button" disabled={folderRenameBusy || folderDeleteBusy || bulkDeleteBusy || uploading || (folder.media_state !== undefined && folder.media_state !== "available")} onClick={() => { void renameFolder(folder); }}>Renomear</button><button type="button" className="link-button danger-action" disabled={folderDeleteBusy || bulkDeleteBusy || uploading || folderRenameBusy || (folder.media_state !== undefined && folder.media_state !== "available")} onClick={() => deleteFolder(folder)} aria-label={`Excluir pasta ${folder.name}`}>{folderDeleteBusy ? "Excluindo…" : "Excluir pasta"}</button></div><div className="gallery-folder-deadline"><strong>{folder.access_expires_at ? `Acesso até ${new Date(folder.access_expires_at).toLocaleString("pt-BR")}` : folder.access_duration_days ? `${folder.access_duration_days} dias após a liberação` : "Prazo indeterminado"}</strong>{folder.status !== "released" || (!folder.access_duration_days && !folder.access_expires_at) ? <form className="gallery-inline-form" onSubmit={(event) => { void configureFolderDeadline(folder, event); }}><FolderDeadlineFields mode="existing" startsAt={folder.released_at ? "save" : "release"} initialDays={folder.released_at ? null : folder.access_duration_days} /><MarkinaButton disabled={savingStep}>{folder.released_at ? "Definir prazo" : "Salvar prazo"}</MarkinaButton></form> : null}
            {folder.can_renew_deadline && folder.audience_scope !== "selected" ? <details className="gallery-folder-renewal">
              <summary>Renovar prazo</summary>
              <form className="gallery-inline-form" onSubmit={(event) => { void configureFolderDeadline(folder, event, true); }}>
                <p>O novo prazo começa agora e vale para todos os clientes autorizados desta pasta.</p>
                <FolderDeadlineFields mode="existing" startsAt="save" />
                <MarkinaButton disabled={savingStep}>Salvar novo prazo</MarkinaButton>
              </form>
            </details> : null}
          </div></article>; })}</div> : <SystemState title="Nenhuma pasta nesta galeria" detail="Crie a primeira pasta para iniciar o carregamento das fotos." />}
          {selectedFolder ? (
            <div className="gallery-folder-workspace">
              {selectedFolder.media_state && selectedFolder.media_state !== "available" ? <p role="status">{mediaArchiveStatusLabel(selectedFolder.media_state)}{selectedFolder.media_state === "archived" ? <>. Consulte <Link href="/admin/credits">Créditos</Link> para solicitar a recuperação.</> : "."}</p> : <FolderProcessingPanel key={selectedFolder.id} folderId={selectedFolder.id} folderName={selectedFolder.name} uploading={uploads[selectedFolder.id]?.phase === "uploading"} />}
                {photos.length ? <><div className="folder-photo-toolbar"><label><input type="checkbox" checked={photos.length > 0 && selectedPhotoIds.length === photos.length} disabled={bulkDeleteBusy} onChange={(event) => setSelectedPhotoIds(event.target.checked ? photos.map((photo) => photo.id) : [])} /> Selecionar todas</label><MarkinaButton type="button" className="mk-button--danger" disabled={bulkDeleteBusy || !selectedPhotoIds.some((id) => photos.some((photo) => photo.id === id && photo.can_delete))} onClick={deleteSelectedPhotos}>{bulkDeleteBusy ? "Excluindo…" : "Excluir selecionadas"}</MarkinaButton></div><div className="folder-photo-grid">{photos.map((photo) => <article key={photo.id} className={`photo-state-${photo.publication_state ?? "processing"}`}><label className="photo-select"><input type="checkbox" checked={selectedPhotoIds.includes(photo.id)} disabled={bulkDeleteBusy || !photo.can_delete} onChange={(event) => setSelectedPhotoIds((current) => event.target.checked ? [...current, photo.id] : current.filter((id) => id !== photo.id))} /> {photo.can_delete ? "Selecionar" : selectedFolder.media_state && selectedFolder.media_state !== "available" ? "Mídia arquivada" : "Compra confirmada"}</label>{photo.preview_url ? <button type="button" className="photo-preview-button" onClick={() => setExpandedPhoto(photo)} aria-label={`Ampliar ${photo.name}`}><img src={`/api${photo.preview_url}`} alt={`Prévia com marca d’água de ${photo.name}`} /></button> : <div className="gallery-cover">{selectedFolder.media_state && selectedFolder.media_state !== "available" ? mediaArchiveStatusLabel(selectedFolder.media_state) : "Preparando prévia"}</div>}<strong>{photo.name}</strong><small>{photo.error ?? (selectedFolder.media_state && selectedFolder.media_state !== "available" ? mediaArchiveStatusLabel(selectedFolder.media_state) : photo.publication_state === "published" ? "Disponível" : photo.publication_state === "ready_to_publish" ? "Aguardando liberação automática" : photo.publication_state === "failed" ? "Falha no processamento" : "Preparando prévia")}</small><div className="photo-card-actions"><button type="button" className="link-button danger-action" disabled={bulkDeleteBusy || !photo.can_delete} title={photo.can_delete ? "Excluir foto" : "Há uma compra confirmada para esta foto"} onClick={() => deletePhoto(photo)}>{photo.can_delete ? "Excluir" : selectedFolder.media_state && selectedFolder.media_state !== "available" ? "Indisponível" : "Compra confirmada"}</button></div></article>)}</div></> : <SystemState title="Pasta sem fotos" detail="Selecione arquivos JPEG para iniciar o processamento." />}
                <form ref={uploadForm} className="gallery-inline-form" tabIndex={-1} onSubmit={uploadPhotos}><input name="folder" type="hidden" value={selectedFolder.id} /><input ref={uploadInput} name="jpeg" type="file" accept="image/jpeg,.jpg,.jpeg" multiple required hidden onChange={() => uploadForm.current?.requestSubmit()} /><MarkinaButton type="button" disabled={!editor.actions.can_upload || uploading || uploadPreflightBusy || (selectedFolder.media_state !== undefined && selectedFolder.media_state !== "available")} onClick={() => uploadInput.current?.click()}>Carregar fotos</MarkinaButton></form>
            </div>
          ) : null}
        </section>
      ) : null}

      {currentStep === "clientes" ? (
        <section className="gallery-editor-panel">
          <div className="section-heading"><div><p className="eyebrow">Etapa 5</p><h2>Clientes e acesso</h2></div><StatusBadge>{linkedClients.length} vínculo(s)</StatusBadge></div>
          <div className="unlisted-link"><span>Link permanente da Galeria pública</span><strong>{publicLink?.status === "active" ? "Ativo" : publicLink?.status === "legacy_unrecoverable" ? "Link legado indisponível" : "Ainda não disponível"}</strong>{publicLink?.link ? <input aria-label="Link da Galeria pública" readOnly value={publicLink.link} onFocus={(event) => event.currentTarget.select()} /> : null}<small>Este endereço permanece o mesmo enquanto a galeria existir. No primeiro acesso sem sessão válida, a cliente comprova o telefone por código.</small><div className="gallery-access-actions">{publicLink?.link ? <MarkinaButton type="button" variant="secondary" onClick={() => copyAccessLink(publicLink.link, "Link público")}>Copiar link</MarkinaButton> : publicLink?.status === "legacy_unrecoverable" ? <span>Solicite reparação administrativa somente em caso de incidente.</span> : <MarkinaButton type="button" disabled={Boolean(accessBusy)} onClick={createPublicLink}>Criar link permanente</MarkinaButton>}</div></div>
          <div className="gallery-client-grid">
            <section className="gallery-client-card" aria-labelledby="linked-clients-title">
              <p className="eyebrow">Acesso atual</p>
              <h3 id="linked-clients-title">Clientes vinculadas</h3>
              <p className="gallery-scope-note">Pessoas vinculadas a esta galeria. O acervo exclusivo de cada cliente fica no próprio card.</p>
              {unlinkTarget && (unlinkOperation || (unlinkError && !unlinkPreview)) ? <section className={`unlink-progress${unlinkError || unlinkOperation?.status === "failed" ? " unlink-progress--error" : ""}`} aria-label={`Desvinculação de ${unlinkTarget.name}`} aria-live="polite"><div><strong>{unlinkOperation?.progress.label ?? "Não foi possível desvincular"}</strong>{unlinkOperation ? <span>{unlinkOperation.progress.percent}%</span> : null}</div>{unlinkOperation ? <progress value={unlinkOperation.progress.percent} max={100} /> : null}<p>{unlinkError || unlinkOperation?.last_error || (unlinkOperation?.status === "completed" ? "Cliente desvinculada. Cadastro e histórico foram preservados." : unlinkOperation?.status === "cancelled" ? "Desvinculação cancelada antes da remoção física." : "A desvinculação continua em segundo plano.")}</p><div>{unlinkOperation?.actions.can_cancel ? <MarkinaButton type="button" variant="secondary" disabled={unlinkBusy} onClick={() => unlinkOperationAction("cancel")}>Cancelar desvinculação</MarkinaButton> : null}{unlinkOperation?.actions.can_retry ? <MarkinaButton type="button" disabled={unlinkBusy} onClick={() => unlinkOperationAction("retry")}>Retomar desvinculação</MarkinaButton> : null}{!unlinkOperation?.actions.should_poll ? <MarkinaButton type="button" variant="secondary" onClick={() => { setUnlinkOperation(null); setUnlinkTarget(null); setUnlinkError(""); }}>Fechar</MarkinaButton> : null}</div></section> : null}
              {linkedClients.length ? (
                <div className="gallery-linked-clients" aria-label="Lista de clientes vinculadas">
                  {linkedClients.map((person) => <ClientGalleryCard key={person.client_id} person={person} parentGalleryId={sourceId} linkedClients={linkedClients} onRefresh={() => setRefresh((value) => value + 1)} actions={<><MarkinaButton type="button" variant="secondary" className="gallery-client-unlink" disabled={unlinkBusy || Boolean(unlinkOperation?.actions.should_poll)} onClick={() => openUnlinkConfirmation(person)}>Desvincular cliente</MarkinaButton></>} />)}
                </div>
              ) : <SystemState title="Nenhuma cliente vinculada" detail="Use a busca ou o novo cadastro para criar o primeiro vínculo." />}
            </section>
            <section className="gallery-client-card" aria-labelledby="existing-client-title">
              <p className="eyebrow">Cadastro existente</p>
              <h3 id="existing-client-title">Vincular cliente</h3>
              <label className="gallery-client-search">Buscar por nome ou WhatsApp<input value={clientQuery} onChange={(event) => setClientQuery(event.target.value)} placeholder="Ex.: Ana ou 11999999999" /></label>
              {clientOptions.length ? <div className="client-option-list">{clientOptions.map((option) => {
                const linked = linkedClients.some((person) => person.client_id === option.id);
                return <div className="client-option-row" key={option.id}><span><strong>{option.name}</strong><small>{option.phone}</small></span><div className="client-option-actions">{linked ? <StatusBadge tone="success">Já vinculada</StatusBadge> : <button type="button" className="client-option-action" aria-label={`Vincular ${option.name}`} onClick={() => bindClient(option.id, option.name)}>Vincular</button>}<button type="button" className="client-option-edit" aria-label={`Editar cadastro de ${option.name}`} onClick={() => setClientEditTarget(option)}>Editar</button></div></div>;
              })}</div> : <SystemState title="Nenhum cadastro encontrado" detail="Revise a busca ou use o bloco Novo cadastro." />}
            </section>
            <section className="gallery-client-card" aria-labelledby="new-client-title">
              <p className="eyebrow">Novo cadastro</p>
              <h3 id="new-client-title">Cadastrar e vincular</h3>
              <p className="gallery-scope-note">Crie o cadastro somente quando a cliente ainda não aparecer na busca.</p>
              <ClientCreateForm onCreated={(created) => bindClient(created.id, created.name)} />
            </section>
          </div>
        </section>
      ) : null}

      {expandedPhoto ? <div className="photo-preview-dialog" role="presentation" onMouseDown={() => setExpandedPhoto(null)}><div ref={previewDialog} role="dialog" aria-modal="true" aria-label={`Prévia ampliada de ${expandedPhoto.name}`} tabIndex={-1} onKeyDown={(event) => { if (event.key === "Escape") setExpandedPhoto(null); }} onMouseDown={(event) => event.stopPropagation()}><button type="button" className="photo-preview-close" onClick={() => setExpandedPhoto(null)}>Fechar</button><img src={`/api${expandedPhoto.preview_url}`} alt={`Prévia com marca d’água ampliada de ${expandedPhoto.name}`} /><p>{expandedPhoto.name}</p></div></div> : null}
      {clientEditTarget ? <ClientEditorDialog key={clientEditTarget.id} client={clientEditTarget} onClose={() => setClientEditTarget(null)} onUpdated={(updated) => { setClientOptions((current) => current.map((item) => item.id === updated.id ? updated : item)); setClientEditTarget(null); setMessage("Cadastro da cliente atualizado sem alterar seus vínculos ou histórico."); setRefresh((value) => value + 1); }} onDeleted={(clientId) => { setClientOptions((current) => current.filter((item) => item.id !== clientId)); setClientEditTarget(null); setMessage("Cadastro e estado operacional excluídos."); setRefresh((value) => value + 1); }} /> : null}
      {unlinkPreview ? <div className="mk-dialog-backdrop" role="presentation"><section aria-labelledby="unlink-client-title" aria-modal="true" className="mk-dialog" role="dialog"><p className="eyebrow">Desvinculação da Galeria pública</p><h2 id="unlink-client-title">Desvincular {unlinkPreview.target.client_name}?</h2><p>O acesso desta cliente será encerrado nesta Galeria pública e na privada associada. O cadastro, as outras galerias e todo histórico comercial serão preservados; o acervo privado compartilhado permanece para os demais membros.</p><div className="unlink-summary"><span><strong>{unlinkPreview.inventory.remove.memberships ?? 0}</strong> vínculo privado</span><span><strong>{unlinkPreview.inventory.remove.selections ?? 0}</strong> selecionadas removíveis</span><span><strong>{typeof unlinkPreview.inventory.preserve.orders === "number" ? unlinkPreview.inventory.preserve.orders : 0}</strong> pedidos preservados</span><span><strong>{typeof unlinkPreview.inventory.preserve.available_references === "number" ? unlinkPreview.inventory.preserve.available_references : 0}</strong> fotos preservadas</span></div><p>Um pagamento informado e ainda em análise impede a desvinculação até a decisão administrativa.</p>{unlinkError ? <p className="form-message form-message--error" role="alert">{unlinkError}</p> : null}<div className="mk-dialog__actions"><MarkinaButton type="button" variant="secondary" disabled={unlinkBusy} onClick={() => { setUnlinkPreview(null); setUnlinkTarget(null); setUnlinkError(""); }}>Cancelar</MarkinaButton><MarkinaButton type="button" className="mk-button--danger" disabled={unlinkBusy} onClick={confirmUnlink}>{unlinkBusy ? "Iniciando…" : "Confirmar desvinculação"}</MarkinaButton></div></section></div> : null}
      {uploadTermsDialog ? <PhotographerUploadTermsDialog
        view={uploadTermsDialog}
        accepted={uploadTermsAccepted}
        accepting={uploadTermsAccepting}
        acceptanceConfirmed={uploadTermsAcceptanceConfirmed}
        acceptanceError={uploadTermsAcceptanceError}
        settingsHref={photographerOnboardingSettingsHref(`/admin/galleries/sources/${sourceId}/edit/imagens`)}
        onAcceptedChange={setUploadTermsAccepted}
        onAccept={() => { void acceptUploadTerms(); }}
        onReload={() => { void loadUploadTermsDialog("refresh", "Confira a versão atual antes de confirmar o aceite."); }}
        onClose={closeUploadTermsDialog}
      /> : null}
      {message ? <p className="notice" role="status">{message}</p> : null}
      <footer className="gallery-editor-footer">
        {previous ? <Link className="mk-button mk-button--secondary" href={`/admin/galleries/sources/${sourceId}/edit/${previous}`} onClick={confirmDiscard}>← Voltar</Link> : <span />}
      {next && activeEditableForm ? <MarkinaButton type="submit" form={activeEditableForm} disabled={savingStep || (currentStep === "detalhes" && !coverReady)}>{savingStep ? "Salvando…" : "Salvar e avançar →"}</MarkinaButton> : currentStep === "imagens" ? <MarkinaButton type="button" disabled={savingStep} onClick={saveImagesAndAdvance}>{savingStep ? "Salvando…" : "Salvar e avançar →"}</MarkinaButton> : next ? <Link className="mk-button mk-button--primary" href={`/admin/galleries/sources/${sourceId}/edit/${next}`}>Avançar →</Link> : <MarkinaButton type="button" disabled={savingStep} onClick={completeGallery}>{savingStep ? "Verificando…" : "Concluir"}</MarkinaButton>}
      </footer>
    </main>
  );
}
