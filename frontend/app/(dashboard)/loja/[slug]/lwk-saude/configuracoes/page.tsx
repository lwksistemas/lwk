"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import {
  BellRing,
  CalendarClock,
  CircleHelp,
  CreditCard,
  KeyRound,
  LifeBuoy,
  Mail,
  MessageCircle,
  ShieldCheck,
  SlidersHorizontal,
  Smartphone,
  type LucideIcon,
} from "lucide-react";
import { ComoFunciona } from "@/components/lwk-saude/ComoFunciona";
import { Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";

type Item = { icone: LucideIcon; titulo: string; texto: string; href?: string; acao?: () => void; emBreve?: boolean };

function CardItem({ item }: { item: Item }) {
  const { icone: Icone, titulo, texto, emBreve } = item;
  const conteudo = (
    <Cartao className={`h-full p-4 transition ${emBreve ? "opacity-70" : "hover:shadow-md"}`}>
      <div className="flex items-start justify-between gap-2">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#CCFBF1] text-[#0F766E]"><Icone size={20} /></span>
        {emBreve ? <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-600">Em breve</span> : null}
      </div>
      <p className="mt-3 font-semibold">{titulo}</p>
      <p className="text-sm text-gray-500">{texto}</p>
    </Cartao>
  );
  if (emBreve) return <div aria-disabled="true">{conteudo}</div>;
  if (item.acao) return <button type="button" onClick={item.acao} className="text-left">{conteudo}</button>;
  return <Link href={item.href ?? "#"}>{conteudo}</Link>;
}

export default function ConfiguracoesSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [ajuda, setAjuda] = useState(false);
  const grupos: { nome: string; itens: Item[] }[] = [
    {
      nome: "Alertas e comunicação",
      itens: [
        { href: `/loja/${slug}/configuracoes/whatsapp`, icone: MessageCircle, titulo: "WhatsApp", texto: "Conectar o número que envia os alertas (QR code)." },
        { icone: Mail, titulo: "E-mail", texto: "Remetente e assinatura dos e-mails de alerta e relatório.", emBreve: true },
        { href: `${base}/contatos`, icone: BellRing, titulo: "Contatos de alerta", texto: "Quem recebe os alertas por WhatsApp e e-mail." },
        { icone: CalendarClock, titulo: "Relatórios automáticos", texto: "Envio diário, semanal ou mensal para os contatos.", emBreve: true },
        { icone: SlidersHorizontal, titulo: "Preferências de notificação", texto: "Horário de silêncio e tipos de aviso por contato.", emBreve: true },
      ],
    },
    {
      nome: "Monitoramento",
      itens: [
        { href: `${base}/pessoas`, icone: SlidersHorizontal, titulo: "Limites de alerta", texto: "FC, SpO2, pressão, bateria e horas sem medir, em cada pessoa (Editar)." },
        { href: `${base}/dispositivos`, icone: Smartphone, titulo: "Dispositivos", texto: "Celulares pareados e situação dos relógios." },
      ],
    },
    {
      nome: "Conta e segurança",
      itens: [
        { icone: ShieldCheck, titulo: "Privacidade e autorizações", texto: "Consentimento da pessoa monitorada e o que cada contato pode receber.", emBreve: true },
        { icone: KeyRound, titulo: "Gerenciamento de acessos", texto: "Acompanhantes com login e permissões por pessoa.", emBreve: true },
        { href: `/loja/${slug}/assinatura`, icone: CreditCard, titulo: "Assinatura", texto: "Plano, vencimento e pagamento." },
      ],
    },
    {
      nome: "Ajuda",
      itens: [
        { acao: () => setAjuda(true), icone: CircleHelp, titulo: "Como funciona", texto: "Como as medições chegam do relógio, do medidor de pressão e do registro manual." },
        { href: `/loja/${slug}/suporte`, icone: LifeBuoy, titulo: "Suporte", texto: "Falar com a equipe LWK." },
      ],
    },
  ];
  return (
    <>
      <Titulo titulo="Configurações" subtitulo="Ajustes da conta LWK Saúde." />
      <div className="space-y-5">
        {grupos.map((g) => (
          <section key={g.nome}>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">{g.nome}</h2>
            <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
              {g.itens.map((item) => <CardItem key={item.titulo} item={item} />)}
            </div>
          </section>
        ))}
      </div>
      {ajuda ? <ComoFunciona aoFechar={() => setAjuda(false)} /> : null}
    </>
  );
}
