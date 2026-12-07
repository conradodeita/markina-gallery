const paths = {
  profile: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  bell: "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4",
  logout: "M10 17l5-5-5-5m5 5H3m9-8h7a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-7",
  light: "M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19",
  dark: "M20.9 13.3A9 9 0 0 1 10.7 3.1a9 9 0 1 0 10.2 10.2Z",
  gallery: "M4 4h16v16H4z M4 16l5-5 4 4 2-2 5 5 M16 8h.01",
  cart: "M2 3h3l3 12h10l3-8H6 M9 20h.01 M18 20h.01",
  purchases: "M5 8h14l1 13H4L5 8Z M9 10V6a3 3 0 0 1 6 0v4",
};

export function ClientIcon({ name }: { name: keyof typeof paths }) {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    <path d={paths[name]} />
  </svg>;
}
