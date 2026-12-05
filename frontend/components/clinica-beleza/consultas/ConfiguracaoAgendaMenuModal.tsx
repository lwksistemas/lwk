"use client";

import { BadgeDollarSign, CalendarDays, FileText, MapPin, MessageCircle, RotateCcw } from "lucide-react";
import { ClinicaBelezaPortraitModal } from "@/components/clinica-beleza/ClinicaBelezaPortraitModal";

interface ConfiguracaoAgendaMenuModalProps {
  open: boolean;
  onClose: () => void;
  onLocais: () => void;
  onNomesAgenda: () => void;
  onTaxaAvaliacao: () => void;
  onMensagensWhatsApp: () => void;
  onNovoConvenio: () => void;
  onRetorno: () => void;
}

const OPTIONS = [
  {
    id: "locais",
    label: "Locais de Atendimento",
    description: "Onde o atendimento acontece. A clínica escolhe os nomes e o local padrão",
    icon: MapPin,
  },
  {
    id: "nomes",
    label: "Tipos de agenda",
    description: "Consulta, Retorno, Protocolo e Pacote já vêm no sistema. Outros tipos continuam livres",
    icon: CalendarDays,
  },
  {
    id: "taxa",
    label: "Taxa de avaliação",
    description: "Valor comercial da avaliação, separado do local físico",
    icon: BadgeDollarSign,
  },
  {
    id: "retorno",
    label: "Retorno gratuito",
    description: "Retorno da avaliação ou do procedimento — prazo definido pelo administrador",
    icon: RotateCcw,
  },
  {
    id: "whatsapp",
    label: "Mensagem WhatsApp",
    description: "Texto personalizado enviado com o link de confirmação do agendamento",
    icon: MessageCircle,
  },
  {
    id: "convenio",
    label: "Convênios",
    description: "Gerenciar convênios da clínica — cadastre, visualize e exclua",
    icon: FileText,
  },
] as const;

export function ConfiguracaoAgendaMenuModal({
  open,
  onClose,
  onLocais,
  onNomesAgenda,
  onTaxaAvaliacao,
  onMensagensWhatsApp,
  onNovoConvenio,
  onRetorno,
}: ConfiguracaoAgendaMenuModalProps) {
  const handlers: Record<(typeof OPTIONS)[number]["id"], () => void> = {
    locais: onLocais,
    nomes: onNomesAgenda,
    taxa: onTaxaAvaliacao,
    whatsapp: onMensagensWhatsApp,
    retorno: onRetorno,
    convenio: onNovoConvenio,
  };

  const handleSelect = (id: (typeof OPTIONS)[number]["id"]) => {
    onClose();
    handlers[id]();
  };

  return (
    <ClinicaBelezaPortraitModal
      open={open}
      layout="landscape"
      onClose={onClose}
      title="Configuração da Agenda"
      subtitle="Escolha o que deseja configurar"
    >
      <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {OPTIONS.map((opt) => {
          const Icon = opt.icon;
          return (
            <li key={opt.id}>
              <button
                type="button"
                onClick={() => handleSelect(opt.id)}
                className="w-full h-full flex items-center gap-3 p-3.5 rounded-xl text-left border border-gray-100 dark:border-neutral-800 hover:bg-gray-50 dark:hover:bg-neutral-800 transition-colors hover:border-[color:var(--cb-primary,#8B3D52)]"
              >
                <span
                  className="flex w-11 h-11 shrink-0 items-center justify-center rounded-xl"
                  style={{ backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 9%, transparent)" }}
                >
                  <Icon size={22} style={{ color: "var(--cb-primary, #8B3D52)" }} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold text-gray-900 dark:text-gray-100">
                    {opt.label}
                  </span>
                  <span className="block text-xs text-gray-500 dark:text-gray-400 mt-1 leading-snug">
                    {opt.description}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </ClinicaBelezaPortraitModal>
  );
}
