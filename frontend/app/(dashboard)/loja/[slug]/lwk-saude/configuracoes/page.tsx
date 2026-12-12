"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { BellRing, CreditCard, LifeBuoy, MessageCircle, SlidersHorizontal, Smartphone } from "lucide-react";
import { Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";

export default function ConfiguracoesSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const itens = [
    { href: `/loja/${slug}/configuracoes/whatsapp`, icone: MessageCircle, titulo: "WhatsApp", texto: "Conectar o número que envia os alertas (QR code)." },
    { href: `${base}/pessoas`, icone: SlidersHorizontal, titulo: "Limites de alerta", texto: "FC, SpO2, bateria e horas sem medir são definidos em cada pessoa monitorada (Editar)." },
    { href: `${base}/contatos`, icone: BellRing, titulo: "Contatos de alerta", texto: "Quem recebe os alertas por WhatsApp e e-mail." },
    { href: `${base}/dispositivos`, icone: Smartphone, titulo: "Dispositivos", texto: "Celulares pareados e situação dos relógios." },
    { href: `/loja/${slug}/assinatura`, icone: CreditCard, titulo: "Assinatura", texto: "Plano, vencimento e pagamento." },
    { href: `/loja/${slug}/suporte`, icone: LifeBuoy, titulo: "Suporte", texto: "Falar com a equipe LWK." },
  ];
  return (
    <>
      <Titulo titulo="Configurações" subtitulo="Ajustes da conta LWK Saúde." />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {itens.map(({ href, icone: Icone, titulo, texto }) => (
          <Link key={titulo} href={href}>
            <Cartao className="h-full transition hover:shadow-md">
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#CCFBF1] text-[#0F766E]"><Icone size={20} /></span>
              <p className="mt-3 font-semibold">{titulo}</p>
              <p className="text-sm text-gray-500">{texto}</p>
            </Cartao>
          </Link>
        ))}
      </div>
    </>
  );
}
