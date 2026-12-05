import { CalendarDays, Check, DollarSign, Package, Users } from "lucide-react";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { Indicador } from "./PdvPecas";

export function PdvIndicadores({
  agendamentos,
  presentes,
  aReceber,
  recebidoHoje,
  vendasProdutos,
}: {
  agendamentos: number;
  presentes: number;
  aReceber: number;
  recebidoHoje: number;
  vendasProdutos: number;
}) {
  return (
    <div className="flex shrink-0 gap-2 overflow-x-auto lg:grid lg:grid-cols-5 lg:overflow-visible">
      <Indicador
        icone={<CalendarDays size={15} />}
        cor=""
        titulo="Agendamentos hoje"
        valor={String(agendamentos)}
        estiloIcone={{ color: "var(--cb-primary, #8B3D52)", backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 14%, transparent)" }}
      />
      <Indicador icone={<Users size={15} />} cor="bg-sky-50 text-sky-600 dark:bg-sky-950/40 dark:text-sky-300" titulo="Presentes" valor={String(presentes)} />
      <Indicador icone={<DollarSign size={15} />} cor="bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300" titulo="A receber" valor={formatCurrency(aReceber)} />
      <Indicador icone={<Check size={15} />} cor="bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" titulo="Recebido hoje" valor={formatCurrency(recebidoHoje)} />
      <Indicador icone={<Package size={15} />} cor="bg-violet-50 text-violet-700 dark:bg-violet-950/40 dark:text-violet-300" titulo="Vendas de produtos" valor={formatCurrency(vendasProdutos)} />
    </div>
  );
}
