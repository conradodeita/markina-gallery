import styles from "./overview.module.css";

export function OverviewIcon({ name }: { name: string }) {
  // These technical routes are absent from the bundled font subset.
  if (name === "monitoring" || name === "dashboard") {
    return <svg className={styles.vectorIcon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true" focusable="false">
      {name === "monitoring" ? <><path d="M3 18h18M4 14l5-5 4 3 7-8" /><path d="M15 4h5v5" /></>
        : <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>}
    </svg>;
  }
  return <span className={styles.icon} aria-hidden="true">{name}</span>;
}
