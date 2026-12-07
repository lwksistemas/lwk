"use client";

import { createContext, useContext, useState, type ReactNode } from "react";

const ProntuarioFiltrosElContext = createContext<HTMLDivElement | null>(null);
const ProntuarioFiltrosSetContext = createContext<(el: HTMLDivElement | null) => void>(() => {});

export function ProntuarioFiltrosSlotProvider({ children }: { children: ReactNode }) {
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  return (
    <ProntuarioFiltrosSetContext.Provider value={setEl}>
      <ProntuarioFiltrosElContext.Provider value={el}>{children}</ProntuarioFiltrosElContext.Provider>
    </ProntuarioFiltrosSetContext.Provider>
  );
}

export function useProntuarioFiltrosEl() {
  return useContext(ProntuarioFiltrosElContext);
}

/** Ponto no fim da linha das abas, depois de Evolução. O botão Filtros entra aqui. */
export function ProntuarioFiltrosAncora() {
  const setEl = useContext(ProntuarioFiltrosSetContext);
  return <div ref={setEl} className="flex justify-end" />;
}
