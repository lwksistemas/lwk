import type { Dispatch, SetStateAction } from "react";
import type { Consulta, ConsultaProcedimento } from "@/components/clinica-beleza/consultas/consultas-types";
import type { AgendaEventData } from "@/lib/clinica-beleza-agenda-types";
import { Stethoscope } from "lucide-react";
import { PdvAbaServico } from "./PdvAbaServico";
import { PdvAbaVenda } from "./PdvAbaVenda";
import { painelPdv, rosa, type ProdutoLinha, type ProdutoOpcao, type VendaLinha } from "./pdv-tipos";

export function PdvColunaMeio({
  aba,
  onAba,
  erro,
  servico,
  venda,
}: {
  aba: "servico" | "venda";
  onAba: (aba: "servico" | "venda") => void;
  erro: string;
  servico: {
    selecionado: AgendaEventData | null;
    onLimparCliente: () => void;
    procedimentos: ConsultaProcedimento[];
    alteraServico: boolean;
    consulta: Consulta | null;
    onRemoverServico: (consultaId: number, procedimentoId: number) => void;
    produtosConsulta: ProdutoLinha[];
    consultaFinalizada: boolean;
    onRecarregarProdutos: (consultaId: number) => void;
    incluindo: "produto" | "servico" | null;
    escolha: string;
    onEscolha: (valor: string) => void;
    salvando: boolean;
    catalogo: ProdutoOpcao[];
    procedimentosCat: { id: number; nome: string }[];
    onIncluirProduto: () => void;
    onIncluirServico: () => void;
    onIncluir: (tipo: "produto" | "servico") => void;
    observacao: string;
    onObservacao: (valor: string) => void;
  };
  venda: {
    onAlternarNovoCliente: () => void;
    buscaCliente: string;
    onBuscaCliente: (valor: string) => void;
    pacienteVenda: number | "";
    clientes: { id: number; nome: string; telefone?: string; email?: string }[];
    onEscolherCliente: (cliente: { id: number; nome: string; telefone?: string; email?: string }) => void;
    telefoneRecibo: string;
    onTelefoneRecibo: (valor: string) => void;
    emailRecibo: string;
    onEmailRecibo: (valor: string) => void;
    novoCliente: boolean;
    nomeNovo: string;
    onNomeNovo: (valor: string) => void;
    telefoneNovo: string;
    onTelefoneNovo: (valor: string) => void;
    cpfNovo: string;
    onCpfNovo: (valor: string) => void;
    onClienteCriado: (id: number, nome: string, telefone: string) => void;
    buscaProduto: string;
    onBuscaProduto: (valor: string) => void;
    onEnterProduto: () => void;
    sugestoes: ProdutoOpcao[];
    onAdicionarProduto: (produto: ProdutoOpcao) => void;
    produtosConsultados: boolean;
    linhasVenda: VendaLinha[];
    setLinhasVenda: Dispatch<SetStateAction<VendaLinha[]>>;
  };
}) {
  return (
    <section className={`${painelPdv} h-full min-h-0`}>
      <div className="shrink-0 border-b border-[#f0e4e6] px-3 py-3 dark:border-gray-700">
        <div className="mb-2 flex items-center gap-2">
          <Stethoscope size={16} style={{ color: rosa }} />
          <h2 className="font-semibold text-gray-900 dark:text-gray-100">Atendimento / Venda</h2>
        </div>
        <div className="flex gap-2">
        <button type="button" onClick={() => onAba("servico")} className={aba === "servico" ? "rounded-full px-4 py-2 text-sm font-medium text-white" : "rounded-full px-4 py-2 text-sm font-medium text-gray-500 dark:text-gray-300"} style={aba === "servico" ? { backgroundColor: rosa } : undefined}>Serviço do atendimento</button>
        <button type="button" onClick={() => onAba("venda")} className={aba === "venda" ? "rounded-full px-4 py-2 text-sm font-medium text-white" : "rounded-full px-4 py-2 text-sm font-medium text-gray-500 dark:text-gray-300"} style={aba === "venda" ? { backgroundColor: rosa } : undefined}>Venda de produtos</button>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-3 sm:p-4">
        {aba === "servico" ? <PdvAbaServico {...servico} /> : <PdvAbaVenda {...venda} />}
        {erro && <p className="mt-3 text-sm text-red-600">{erro}</p>}
      </div>
    </section>
  );
}
