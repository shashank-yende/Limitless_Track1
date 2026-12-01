// Shared brand components

export function Logo({ size = "md" }) {
  const big = size === "lg";
  return (
    <span className="inline-flex items-center gap-2.5">
      <span className={`grid place-items-center rounded-xl bg-brand text-white ${big ? "h-10 w-10" : "h-8 w-8"}`}>
        <svg viewBox="0 0 24 24" className={big ? "h-5 w-5" : "h-4 w-4"} fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
          <circle cx="7" cy="12" r="3" /><circle cx="17" cy="7" r="2.4" /><circle cx="17" cy="17" r="2.4" />
          <path d="M9.6 10.8 14.8 8M9.6 13.2l5.2 2.8" />
        </svg>
      </span>
      <span className={`font-extrabold tracking-tight text-ink ${big ? "text-xl" : "text-lg"}`}>Sahakarya</span>
    </span>
  );
}

export function PageHeader({ eyebrow, title, accent, subtitle, children }) {
  return (
    <div className="relative overflow-hidden rounded-3xl border border-line bg-white px-8 py-9 shadow-[0_8px_30px_-18px_rgba(29,33,51,0.18)]">
      <div className="rings -right-24 -top-28 h-80 w-80" />
      <div className="relative flex flex-wrap items-end justify-between gap-6">
        <div className="max-w-2xl">
          <div className="eyebrow"><span className="eyebrow-dot" />{eyebrow}</div>
          <h1 className="mt-3 text-3xl font-extrabold leading-tight tracking-tight text-ink md:text-4xl">
            {title} {accent && <span className="text-brand">{accent}</span>}
          </h1>
          {subtitle && <p className="mt-3 text-[15px] leading-relaxed text-body">{subtitle}</p>}
        </div>
        {children && <div className="flex flex-wrap gap-2">{children}</div>}
      </div>
    </div>
  );
}

