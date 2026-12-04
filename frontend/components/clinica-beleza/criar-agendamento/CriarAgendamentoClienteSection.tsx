import { UserRound } from "lucide-react";
import { PatientQuickRegisterField } from "@/components/clinica-beleza/patient-quick-register/PatientQuickRegisterField";
import type { PatientQuickOption } from "@/components/clinica-beleza/patient-quick-register/patient-quick-register-types";
import { rotuloIntervaloProtocolo } from "@/components/clinica-beleza/protocolos-page/protocolos-page-utils";
import { CRIAR_AGENDAMENTO_INPUT_CLASS } from "@/components/clinica-beleza/criar-agendamento/criar-agendamento-utils";
import type { UseCriarAgendamentoReturn } from "@/hooks/clinica-beleza/useCriarAgendamento";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { AgendamentoSectionCard } from "./AgendamentoSectionCard";
import { CriarAgendamentoProtocoloEscolha, ProtocoloCobrancaBox } from "./CriarAgendamentoAgendaSection";

type Props = Pick<
  UseCriarAgendamentoReturn,
  | "patients"
  | "patientId"
  | "setPatientId"
  | "aplicarConvenioDoPaciente"
  | "createLoading"
  | "handleCreatePatient"
  | "onPatientsChange"
  | "protocoloCliente"
  | "protocoloSelecionado"
  | "agendaEhProtocolo"
  | "agendaEhPacote"
  | "procedimentosVisita"
  | "setProcedimentosVisita"
  | "valorProtocolo"
  | "formaCobranca"
  | "setFormaCobranca"
  | "isConsulta"
  | "totalEstimado"
  | "protocolosClienteCarregando"
  | "protocolosDaCliente"
  | "protocolos"
  | "protocoloClienteId"
  | "setProtocoloClienteId"
  | "protocoloModeloId"
  | "setProtocoloModeloId"
  | "setSelectedProcedures"
> & {
  onSearchPatients?: (query: string) => Promise<PatientQuickOption[]>;
};

export function CriarAgendamentoClienteSection({
  patients,
  patientId,
  setPatientId,
  aplicarConvenioDoPaciente,
  createLoading,
  handleCreatePatient,
  onPatientsChange,
  onSearchPatients,
  protocoloCliente,
  protocoloSelecionado,
  agendaEhProtocolo,
  agendaEhPacote,
  procedimentosVisita,
  setProcedimentosVisita,
  valorProtocolo,
  formaCobranca,
  setFormaCobranca,
  isConsulta,
  totalEstimado,
  protocolosClienteCarregando,
  protocolosDaCliente,
  protocolos,
  protocoloClienteId,
  setProtocoloClienteId,
  protocoloModeloId,
  setProtocoloModeloId,
  setSelectedProcedures,
}: Props) {
  return (
    <div className="space-y-2">
      <AgendamentoSectionCard icon={UserRound} title="Paciente">
        <PatientQuickRegisterField
          variant="agenda"
          patients={patients}
          patientId={patientId}
          onSelect={setPatientId}
          onSelectPatient={(p) => {
            const demais = patients.filter((item) => item.id !== p.id);
            onPatientsChange([...demais, p]);
            aplicarConvenioDoPaciente(p);
          }}
          onClear={() => setPatientId("")}
          onPatientCreated={(p) => onPatientsChange([...patients, p])}
          onCreatePatient={handleCreatePatient}
          onSearchPatients={onSearchPatients}
          disabled={createLoading}
        />
      </AgendamentoSectionCard>

      {agendaEhPacote && protocoloCliente?.modalidade === "pacote" ? (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-3.5 shadow-sm">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400">Pacote do paciente</p>
              <p className="mt-0.5 text-sm font-semibold text-gray-900 dark:text-gray-100">{protocoloCliente.nome}</p>
            </div>
            <button
              type="button"
              className="text-xs text-gray-500"
              onClick={() => {
                setProtocoloClienteId("");
                setProcedimentosVisita([]);
              }}
            >
              Trocar
            </button>
          </div>
          <p className="mt-2 text-sm">Valor contratado {formatCurrency(protocoloCliente.valor_total)}</p>
          <p className="mt-1 text-xs text-gray-500">
            Esta visita usa só a data informada. Os demais procedimentos podem ser feitos em outra data.
          </p>
          <div className="mt-3 space-y-1">
            {(protocoloCliente.procedimentos_disponiveis || []).map((item) => (
              <label key={item.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={procedimentosVisita.includes(item.id)}
                  onChange={(e) =>
                    setProcedimentosVisita((atual) =>
                      e.target.checked ? [...atual, item.id] : atual.filter((id) => id !== item.id),
                    )
                  }
                />
                <span>{item.nome}</span>
                <span className="text-xs text-gray-500">
                  {item.quantidade} pendente{item.quantidade === 1 ? "" : "s"}
                </span>
              </label>
            ))}
          </div>
          <p className="mt-2 text-xs text-gray-500">
            Sem marcação, a visita leva todos os pendentes. Cancelados não entram na conta. O desconto contratado e o que já foi pago evitam cobrança duplicada.
          </p>
        </div>
      ) : protocoloCliente && protocoloCliente.modalidade !== "pacote" ? (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-3.5 shadow-sm">
          <p className="text-xs font-medium text-gray-500 dark:text-gray-400">Protocolo do paciente</p>
          <p className="mt-0.5 text-sm font-semibold text-gray-900 dark:text-gray-100">{protocoloCliente.nome}</p>
          <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-gray-500">Sessões</dt>
              <dd className="font-medium">{protocoloCliente.sessoes}</dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Duração</dt>
              <dd className="font-medium">{protocoloCliente.tempo_minutos} min</dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Intervalo</dt>
              <dd className="font-medium">
                {rotuloIntervaloProtocolo(protocoloCliente.intervalo_quantidade, protocoloCliente.intervalo_unidade)}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Valor com desconto</dt>
              <dd className="font-medium">{formatCurrency(protocoloCliente.valor_total)}</dd>
            </div>
          </dl>
          <div className="mt-3 border-t border-gray-200 pt-3 dark:border-neutral-700">
            <ProtocoloCobrancaBox
              nome={protocoloCliente.nome}
              sessoes={protocoloCliente.sessoes || 1}
              intervaloQuantidade={protocoloCliente.intervalo_quantidade || 1}
              intervaloUnidade={protocoloCliente.intervalo_unidade || "dias"}
              valorPacote={Number(protocoloCliente.valor_total) || 0}
              partesComposicao={(protocoloCliente.valores_sessoes || []).map((valor) => Number(valor) || 0)}
              forma={formaCobranca}
              onForma={setFormaCobranca}
              isConsulta={isConsulta}
              totalDestaVisita={totalEstimado}
              ocultarResumo
            />
          </div>
        </div>
      ) : agendaEhProtocolo && protocoloSelecionado ? (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-3.5 shadow-sm">
          <p className="text-xs font-medium text-gray-500">Modelo da clínica</p>
          <p className="mt-0.5 text-sm font-semibold">{protocoloSelecionado.nome}</p>
          <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-gray-500">Sessões</dt>
              <dd className="font-medium">{protocoloSelecionado.sessoes || 1}</dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Duração</dt>
              <dd className="font-medium">{protocoloSelecionado.tempo_estimado} min</dd>
            </div>
          </dl>
          <div className="mt-3 border-t border-gray-200 pt-3 dark:border-neutral-700">
            <ProtocoloCobrancaBox
              nome={protocoloSelecionado.nome}
              sessoes={protocoloSelecionado.sessoes || 1}
              intervaloQuantidade={protocoloSelecionado.intervalo_quantidade || 1}
              intervaloUnidade={protocoloSelecionado.intervalo_unidade || "dias"}
              valorPacote={valorProtocolo}
              forma={formaCobranca}
              onForma={setFormaCobranca}
              isConsulta={isConsulta}
              totalDestaVisita={totalEstimado}
              ocultarResumo
            />
          </div>
        </div>
      ) : (agendaEhProtocolo || agendaEhPacote) && patientId ? (
        <CriarAgendamentoProtocoloEscolha
          inputClass={CRIAR_AGENDAMENTO_INPUT_CLASS}
          modo={agendaEhPacote ? "pacote" : "protocolo"}
          protocolosClienteCarregando={protocolosClienteCarregando}
          protocolosDaCliente={protocolosDaCliente}
          protocolos={protocolos}
          protocoloClienteId={protocoloClienteId}
          setProtocoloClienteId={setProtocoloClienteId}
          procedimentosVisita={procedimentosVisita}
          setProcedimentosVisita={setProcedimentosVisita}
          protocoloModeloId={protocoloModeloId}
          setProtocoloModeloId={setProtocoloModeloId}
          setSelectedProcedures={setSelectedProcedures}
          protocoloSelecionado={protocoloSelecionado}
        />
      ) : agendaEhProtocolo || agendaEhPacote ? (
        <p className="text-sm text-gray-500 dark:text-gray-400 px-1">
          {agendaEhPacote
            ? "Selecione a cliente para escolher o pacote."
            : "Selecione a cliente para escolher o protocolo."}
        </p>
      ) : null}
    </div>
  );
}
