import { describe, expect, it } from "vitest";
import {
  contagemSelecao,
  disponibilidadeImportacao,
  filtrarCategorias,
  idsExpandidosPelaBusca,
  indicadoresDe,
  nomeCategoria,
  resumoImportacao,
  selecaoInicial,
  type CategoriaFinanceira,
  type SugestaoCategoria,
} from "@/lib/categoria-financeira";

const moradia = {
  id: 1,
  nome: "Moradia",
  tipo: "despesa",
  tipo_rotulo: "Despesa",
  cor: "#7C3AED",
  icone: "casa",
  descricao: "",
  ativa: true,
  pai_id: null,
  pode_excluir: false,
  pode_mudar_tipo: true,
  motivo_bloqueio: "",
  subcategorias: [
    { id: 2, nome: "Aluguel", tipo: "despesa", tipo_rotulo: "Despesa", cor: "#7C3AED", icone: "doc", descricao: "", ativa: true, pai_id: 1, pode_excluir: true, motivo_bloqueio: "" },
  ],
} as CategoriaFinanceira;

describe("categorias financeiras", () => {
  it("conta só as categorias principais", () => {
    const lazer = { ...moradia, id: 3, nome: "Lazer", ativa: false, subcategorias: [] };
    const salario = { ...moradia, id: 4, nome: "Salários", tipo: "receita" as const, subcategorias: [] };
    const numeros = indicadoresDe([moradia, lazer, salario]);
    expect(numeros).toEqual({ total: 3, receitas: 1, despesas: 1, inativas: 1 });
  });

  it("encontra a subcategoria e ignora maiúsculas", () => {
    expect(nomeCategoria("  IPTU   anual ")).toBe("IPTU anual");
    expect(filtrarCategorias([moradia], "ALUGUEL", "", "todas")).toHaveLength(1);
    expect(filtrarCategorias([moradia], "aluguel", "receita", "todas")).toHaveLength(0);
    expect(idsExpandidosPelaBusca([moradia], "aluguel")).toEqual([1]);
    expect(idsExpandidosPelaBusca([moradia], "moradia")).toEqual([]);
  });

  it("importa categoria nova e só a subcategoria que falta", () => {
    const sugestoes: SugestaoCategoria[] = [
      {
        chave: "moradia", nome: "Moradia", tipo: "despesa", cor: "#7C3AED", icone: "casa", existente: true, categoria_id: 1,
        subcategorias: [
          { chave: "aluguel", nome: "Aluguel", existente: true },
          { chave: "iptu", nome: "IPTU", existente: false },
        ],
      },
      {
        chave: "alimentacao", nome: "Alimentação", tipo: "despesa", cor: "#16A34A", icone: "compras", existente: false, categoria_id: null,
        subcategorias: [{ chave: "supermercado", nome: "Supermercado", existente: false }],
      },
    ];
    const selecao = selecaoInicial(sugestoes);
    expect(selecao.moradia).toEqual(["iptu"]);
    expect(selecao.alimentacao).toEqual(["supermercado"]);
    const resumo = resumoImportacao(sugestoes, selecao);
    expect(resumo.categoriasNovas).toEqual(["Alimentação"]);
    expect(resumo.subcategoriasNovas.map((item) => item.nome)).toEqual(["IPTU", "Supermercado"]);
    expect(resumo.preservadas).toContain("Moradia");
    expect(resumo.total).toBe(3);
    expect(contagemSelecao(sugestoes, selecao)).toEqual({ categorias: 1, subcategorias: 2 });
    expect(contagemSelecao(sugestoes, {})).toEqual({ categorias: 0, subcategorias: 0 });
    expect(disponibilidadeImportacao(sugestoes).completa).toBe(false);
    expect(disponibilidadeImportacao([{ ...sugestoes[0], existente: true, subcategorias: sugestoes[0].subcategorias.map((sub) => ({ ...sub, existente: true })) }]).completa).toBe(true);
  });
});
