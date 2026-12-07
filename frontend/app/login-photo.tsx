import styles from "./login-photo.module.css";

export function LoginPhoto({ url, preview = false }: { url?: string | null; preview?: boolean }) {
  const src = url && /^\/branding\/login-photo(?:\?|$)/.test(url) ? `/api${url}` : "/login-editorial.webp";
  return <picture className={`${styles.photo} ${preview ? "" : styles.entry}`}>
    <source media={preview ? undefined : "(min-width: 721px) and (min-height: 600px)"} srcSet={src} />
    <img alt="" />
  </picture>;
}
