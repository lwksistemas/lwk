export function LogoFinanceiro({
  compacto = false,
  claro = false,
}: {
  compacto?: boolean;
  claro?: boolean;
}) {
  const marca = (
    <svg viewBox="0 0 48 48" className={compacto ? "h-9 w-9 shrink-0" : "h-14 w-14 shrink-0"} aria-hidden>
      <rect width="48" height="48" rx="14" fill="#0B1F3A" />
      <path d="M10 34h28" stroke="#14532D" strokeWidth="2" strokeLinecap="round" />
      <path d="M12 30 L20 24 L26 26 L36 14" fill="none" stroke="#16A34A" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M30 14h6v6" fill="none" stroke="#4ADE80" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
  if (compacto) return marca;
  return (
    <span className={`flex items-center gap-3 ${claro ? "text-white" : "text-[#0B1F3A]"}`}>
      {marca}
      <span>
        <span className="block text-lg font-bold leading-tight">LWK Financeiro</span>
        <span className={`block text-xs ${claro ? "text-emerald-200" : "text-emerald-700"}`}>Controle financeiro inteligente</span>
      </span>
    </span>
  );
}
