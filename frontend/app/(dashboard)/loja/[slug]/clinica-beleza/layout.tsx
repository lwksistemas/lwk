'use client';

import { usePathname } from 'next/navigation';
import { ClinicaBelezaLojaLayout } from '@/components/clinica-beleza/ClinicaBelezaLojaLayout';

export default function ClinicaBelezaLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || '';
  const pdv = /\/clinica-beleza\/pdv\/?$/.test(pathname);
  return (
    <ClinicaBelezaLojaLayout mainClassName={pdv ? 'overflow-hidden' : undefined}>
      {children}
    </ClinicaBelezaLojaLayout>
  );
}
