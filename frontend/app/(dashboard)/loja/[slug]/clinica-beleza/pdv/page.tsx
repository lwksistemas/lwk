"use client";

import { ConsultasOperacionalGate } from "@/components/clinica-beleza/ConsultasOperacionalGate";
import { PdvPageContent } from "@/components/clinica-beleza/pdv/PdvPageContent";

export default function PdvPage() {
  return (
    <div className="flex h-full min-h-0 flex-1 flex-col overflow-hidden">
      <ConsultasOperacionalGate>
        <PdvPageContent />
      </ConsultasOperacionalGate>
    </div>
  );
}
