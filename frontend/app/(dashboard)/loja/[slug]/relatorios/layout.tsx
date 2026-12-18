'use client';

import { ClinicaBelezaLojaLayout } from '@/components/clinica-beleza/ClinicaBelezaLojaLayout';
import { EfeitosDaClinica } from '@/components/clinica-beleza/EfeitosDaClinica';

export default function RelatoriosLayout({ children }: { children: React.ReactNode }) {
  return (
    <ClinicaBelezaLojaLayout>
      <EfeitosDaClinica />
      {children}
    </ClinicaBelezaLojaLayout>
  );
}
