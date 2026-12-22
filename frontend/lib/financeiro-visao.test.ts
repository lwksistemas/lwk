import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { gravarVisao, idOpcao, lerVisao, limparVisao, paramsVisao } from "./financeiro-visao";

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
});
