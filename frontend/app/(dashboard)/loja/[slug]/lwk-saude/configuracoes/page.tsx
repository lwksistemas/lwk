"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { CircleHelp, CreditCard, KeyRound, LifeBuoy, Mail, MessageCircle, MessageSquare, Users } from "lucide-react";
import { ComoFunciona } from "@/components/lwk-saude/ComoFunciona";
import { GruposConfiguracao, type GrupoConfiguracao } from "@/components/lwk-saude/CardsConfiguracao";
import { Titulo } from "@/components/lwk-saude/SaudeShell";

/** Só o que vale para a conta toda. O que é de cada pessoa fica em Pessoa > Configurações. */
export default function ConfiguracoesSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [ajuda, setAjuda] = useState(false);
  const grupos: GrupoConfiguracao[] = [
    {
      nome: "Envio dos alertas",
      itens: [
        { href: `/loja/${slug}/configuracoes/whatsapp`, icone: MessageCircle, titulo: "WhatsApp", texto: "O número que envia os alertas de todas as pessoas (QR code)." },
        { href: `${base}/configuracoes/mensagens`, icone: MessageSquare, titulo: "Mensagens do WhatsApp", texto: "Botões, banner institucional e teste do canal." },
        { icone: Mail, titulo: "E-mail", texto: "Remetente e assinatura dos e-mails de alerta e relatório.", emBreve: true },
      ],
    },
    {
      nome: "Conta e segurança",
      itens: [
        { icone: KeyRound, titulo: "Gerenciamento de acessos", texto: "Acompanhantes com login e quais pessoas cada um vê.", emBreve: true },
        { href: `/loja/${slug}/assinatura`, icone: CreditCard, titulo: "Assinatura", texto: "Plano, vencimento e pagamento." },
      ],
    },
    {
      nome: "Cada pessoa monitorada",
      itens: [
        {
          href: `${base}/pessoas`,
          icone: Users,
          titulo: "Configurações por pessoa",
          texto: "Contatos de alerta, limites, dispositivos e localização ficam em cada pessoa. Abra a pessoa e toque em Configurações.",
        },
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
      <Titulo titulo="Configurações da conta" subtitulo="Valem para todas as pessoas monitoradas." />
      <GruposConfiguracao grupos={grupos} />
      {ajuda ? <ComoFunciona aoFechar={() => setAjuda(false)} /> : null}
    </>
  );
}
