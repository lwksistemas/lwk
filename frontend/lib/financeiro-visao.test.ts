import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { combinaFiltroResponsavel, gravarVisao, idOpcao, lerVisao, limparVisao, opcoesCadastroResponsavel, opcoesFiltroResponsavel, paramsVisao, sugerirTitular } from "./financeiro-visao";

const memoria = new Map<string, string>();

beforeEach(() => {
  memoria.clear();
  const sessionStorage = {
    getItem: (chave: string) => memoria.get(chave) ?? null,
    setItem: (chave: string, valor: string) => { memoria.set(chave, valor); },
    removeItem: (chave: string) => { memoria.delete(chave); },
  };
  Object.defineProperty(globalThis, "sessionStorage", { value: sessionStorage, configurable: true });
  Object.defineProperty(globalThis, "window", {
    value: { sessionStorage, dispatchEvent: () => true },
    configurable: true,
  });
});

afterEach(() => {
  memoria.clear();
});

describe("visão financeira 4H", () => {
  it("usa Minha visão como padrão", () => {
    expect(lerVisao()).toEqual({ visao: "minha" });
    expect(paramsVisao()).toEqual({ visao: "minha" });
  });

  it("grava a visão Global e devolve os parâmetros da API", () => {
    gravarVisao({ visao: "global" });
    expect(lerVisao()).toEqual({ visao: "global" });
    expect(paramsVisao()).toEqual({ visao: "global" });
    expect(idOpcao(lerVisao())).toBe("global");
  });

  it("persiste outro responsável durante a navegação da sessão", () => {
    gravarVisao({ visao: "outro", responsavel_id: "2" });
    expect(paramsVisao()).toEqual({ visao: "outro", responsavel_id: "2" });
    expect(idOpcao(lerVisao())).toBe("outro:2");
  });

  it("volta para Minha visão depois de limpar a sessão", () => {
    gravarVisao({ visao: "global" });
    limparVisao();
    expect(lerVisao()).toEqual({ visao: "minha" });
    expect(paramsVisao()).toEqual({ visao: "minha" });
  });

  it("não reabre a visão compartilhada antiga no seletor principal", () => {
    gravarVisao({ visao: "compartilhada" });
    expect(lerVisao()).toEqual({ visao: "minha" });
    expect(paramsVisao()).toEqual({ visao: "minha" });
  });

  it("filtra registros compartilhados nas páginas sem misturar a visão individual", () => {
    const itens = [
      { responsavel_usuario_id: 1, compartilhado: false, responsavel: "Luiz" },
      { responsavel_usuario_id: null, compartilhado: true, responsavel: "Compartilhada" },
    ];
    expect(opcoesFiltroResponsavel(itens).map((item) => item.valor)).toEqual(["", "1", "compartilhada"]);
    expect(itens.filter((item) => combinaFiltroResponsavel("compartilhada", item))).toHaveLength(1);
    expect(itens.filter((item) => combinaFiltroResponsavel("1", item))).toHaveLength(1);
  });
});

describe("responsável financeiro 4J", () => {
  const pessoas = [
    { id: 1, nome: "Felix", ativo: true },
    { id: 2, nome: "Marina", ativo: true },
    { id: 9, nome: "Antigo", ativo: false },
  ];
  const gestor = { editar_outros: true, ver_compartilhados: true, gerenciar_adequacao: true };
  const operador = { editar_outros: false, ver_compartilhados: false, gerenciar_adequacao: false };

  it("mostra o usuário conectado uma vez, com (Eu), e sem Global", () => {
    const opcoes = opcoesCadastroResponsavel({ usuarioId: 1, nomeUsuario: "Felix", pessoas, permissoes: gestor });
    expect(opcoes.map((item) => item.rotulo)).toEqual(["Felix (Eu)", "Marina", "Compartilhada — Família"]);
    expect(opcoes.some((item) => item.rotulo.includes("Global"))).toBe(false);
    expect(opcoes.filter((item) => item.valor === "1")).toHaveLength(1);
  });

  it("não lista outro responsável sem autorização e preserva o inativo na edição", () => {
    expect(opcoesCadastroResponsavel({ usuarioId: 1, nomeUsuario: "Felix", pessoas, permissoes: operador }).map((item) => item.valor)).toEqual(["1"]);
    expect(opcoesCadastroResponsavel({
      usuarioId: 1, nomeUsuario: "Felix", pessoas, permissoes: gestor, atualId: "9",
    }).map((item) => item.rotulo)).toContain("Antigo (inativo)");
  });

  it("sugere o titular só quando o campo está vazio e não foi preenchido à mão", () => {
    expect(sugerirTitular("", false, false, "Felix")).toBe("Felix");
    expect(sugerirTitular("Titular manual", true, false, "Felix")).toBe("Titular manual");
    expect(sugerirTitular("", false, true, "Felix")).toBe("");
    expect(sugerirTitular("Luiz OCR", false, false, "Felix")).toBe("Luiz OCR");
  });
});
