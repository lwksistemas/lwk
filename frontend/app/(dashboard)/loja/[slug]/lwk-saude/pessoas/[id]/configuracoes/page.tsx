"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BellRing, CalendarClock, MapPin, ShieldCheck, SlidersHorizontal, Smartphone, VolumeX } from "lucide-react";
import { GruposConfiguracao, type GrupoConfiguracao } from "@/components/lwk-saude/CardsConfiguracao";
import { Titulo } from "@/components/lwk-saude/SaudeShell";
import { SaudeAPI } from "@/lib/lwk-saude-api";

/** Configurações de uma pessoa monitorada (cada pessoa tem as suas). */
export default function ConfiguracoesPessoaPage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [nome, setNome] = useState("");

  useEffect(() => {
    SaudeAPI.pessoa(Number(id))
      .then((p) => setNome(p.nome))
      .catch(() => setNome(""));
  }, [id]);

  const grupos: GrupoConfiguracao[] = [
    {
      nome: "Alertas",
      itens: [
        { href: `${base}/pessoas/${id}/editar`, icone: SlidersHorizontal, titulo: "Limites de alerta", texto: "FC, SpO2, pressão, bateria e horas sem medir." },
        { href: `${base}/contatos`, icone: BellRing, titulo: "Contatos de alerta", texto: "Quem recebe os alertas desta pessoa por WhatsApp e e-mail." },
        { icone: VolumeX, titulo: "Preferências de notificação", texto: "Horário de silêncio e tipos de aviso por contato.", emBreve: true },
        { href: `${base}/relatorios`, icone: CalendarClock, titulo: "Relatórios automáticos", texto: "Envio diário, semanal ou mensal para os contatos desta pessoa." },
      ],
    },
    {
      nome: "Monitoramento",
      itens: [
        { href: `${base}/dispositivos`, icone: Smartphone, titulo: "Dispositivos", texto: "Celular e relógio pareados com esta pessoa." },
        { href: `${base}/localizacao`, icone: MapPin, titulo: "Localização e áreas seguras", texto: "Autorização, casa, escola e o raio de cada área." },
      ],
    },
    {
      nome: "Privacidade",
      itens: [
        { icone: ShieldCheck, titulo: "Privacidade e autorizações", texto: "Consentimento desta pessoa e o que cada contato pode receber.", emBreve: true },
      ],
    },
  ];

  return (
    <>
      <Titulo titulo="Configurações da pessoa" subtitulo={nome ? `Valem só para ${nome}.` : "Valem só para esta pessoa."} />
      <GruposConfiguracao grupos={grupos} />
    </>
  );
}
