import { EfeitosDaClinica } from '@/components/clinica-beleza/EfeitosDaClinica';

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      <EfeitosDaClinica />
      {children}
    </>
  );
}
