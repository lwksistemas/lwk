import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { combinaFiltroResponsavel, gravarVisao, idOpcao, lerVisao, limparVisao, opcoesFiltroResponsavel, paramsVisao } from "./financeiro-visao";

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
