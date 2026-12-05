import { date, numeric } from "./types";
import styles from "./monitor.module.css";

export function Trend({ label, points, unit = "" }: { label: string; points: { at: string; value: number | null }[]; unit?: string }) {
  const available = points.filter((point) => point.value !== null);
  if (!available.length) return <div className={styles.chart}><h3>{label}</h3><p>Não coletado neste período.</p></div>;
  const maximum = Math.max(...available.map((point) => point.value!));
  const scale = Math.max(1, maximum);
  const segments: string[] = []; let path = "";
  points.forEach((point, index) => {
    if (point.value === null) { if (path) segments.push(path); path = ""; return; }
    path += `${path ? " L" : "M"}${10 + index / Math.max(1, points.length - 1) * 580},${110 - point.value / scale * 95}`;
  });
  if (path) segments.push(path);
  return <div className={styles.chart}><h3>{label}</h3><svg viewBox="0 0 600 120" role="img" aria-label={`${label}: ${available.length} amostras; máximo ${numeric(maximum, unit)}`}>
    <line x1="10" y1="110" x2="590" y2="110" stroke="currentColor" opacity="0.2" />
    {segments.map((segment, index) => <path key={index} d={segment} fill="none" stroke="currentColor" strokeWidth="2" />)}
  </svg><small>{date(points[0]?.at)} → {date(points.at(-1)?.at)} · máximo {numeric(maximum, unit)}</small>
  <details><summary>Ver valores</summary><div className={styles.table}><table><thead><tr><th>Horário</th><th>{label}</th></tr></thead><tbody>{points.map((point, index) => <tr key={index}><td>{date(point.at)}</td><td>{numeric(point.value, unit)}</td></tr>)}</tbody></table></div></details></div>;
}
