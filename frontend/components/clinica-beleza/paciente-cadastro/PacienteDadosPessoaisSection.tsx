import { Calendar, CreditCard, Mail, Phone, User } from "lucide-react";
import type { ConvenioItem } from "@/lib/clinica-beleza-api";
import {
  CONVENIO_PARTICULAR_LABEL,
  findConvenioParticular,
  isConvenioParticularNome,
  ordenarConveniosComParticularPrimeiro,
} from "@/lib/convenio-precos";
import { apenasDigitos, cpfValido, formatCpf, formatTelefone, toUpperCase } from "@/lib/format-br";
import { calcularIdadeAnos } from "@/components/clinica-beleza/prontuario/prontuario-utils";
import { PacienteFotoCadastro } from "@/components/clinica-beleza/pacientes-page/components/PacienteFotoCadastro";
import { FieldLabel, FORM_SELECT_CLASS, IconInput, SECTION_TITLE_CLASS } from "./paciente-cadastro-ui";
import type { PacienteFormState } from "./paciente-cadastro-types";

interface PacienteDadosPessoaisSectionProps {
  form: PacienteFormState;
  convenios: ConvenioItem[];
  saving: boolean;
  accentColor: string;
  lojaSlug: string;
  onChange: (patch: Partial<PacienteFormState>) => void;
  hideConvenio?: boolean;
  patientId?: number | null;
  /** Quando true, a foto já está no cabeçalho compacto — evita duplicar bloco grande. */
  compactHeader?: boolean;
  exigirCpf?: boolean;
  podeDispensarCpf?: boolean;
  editing?: boolean;
  cpfPersistido?: string | null;
}

export function PacienteDadosPessoaisSection({
  form,
  convenios,
  saving,
  accentColor,
  lojaSlug,
  onChange,
  hideConvenio = false,
  patientId,
  compactHeader = false,
  exigirCpf = false,
  podeDispensarCpf = false,
  editing = false,
  cpfPersistido = "",
}: PacienteDadosPessoaisSectionProps) {
  const cpfAtual = apenasDigitos(form.cpf);
  const cpfInvalidoSalvo = Boolean(
    editing && cpfAtual && cpfAtual === apenasDigitos(cpfPersistido) && !cpfValido(form.cpf),
  );
  const idade = calcularIdadeAnos(form.birth_date || null);

  return (
    <div className="space-y-3">
      <p className={SECTION_TITLE_CLASS}>Dados pessoais e contato</p>

      {!compactHeader ? (
        <PacienteFotoCadastro
          slug={lojaSlug}
          value={form.foto_url}
          onChange={(url) => onChange({ foto_url: url })}
          disabled={saving}
          accentColor={accentColor}
          patientId={patientId}
          patientNome={form.name}
          patientCpf={form.cpf}
        />
      ) : (
        <PacienteFotoCadastro
          slug={lojaSlug}
          value={form.foto_url}
          onChange={(url) => onChange({ foto_url: url })}
          disabled={saving}
          accentColor={accentColor}
          patientId={patientId}
          patientNome={form.name}
          patientCpf={form.cpf}
          label="Alterar foto"
        />
      )}

      <div className="grid grid-cols-12 gap-3">
        <div className="col-span-12">
          <FieldLabel>Nome completo *</FieldLabel>
          <IconInput
            icon={User}
            value={form.name}
            onChange={(e) => onChange({ name: toUpperCase(e.target.value) })}
            placeholder="Nome completo"
            autoFocus
          />
        </div>
        <div className="col-span-12 sm:col-span-5">
          <FieldLabel>Data de nascimento</FieldLabel>
          <IconInput
            icon={Calendar}
            type="date"
            value={form.birth_date}
            onChange={(e) => onChange({ birth_date: e.target.value })}
          />
        </div>
        <div className="col-span-4 sm:col-span-2">
          <FieldLabel>Idade</FieldLabel>
          <input
            readOnly
            value={idade != null ? `${idade}` : "—"}
            title={idade != null ? `${idade} anos` : undefined}
            className={`${FORM_SELECT_CLASS} bg-gray-50 dark:bg-neutral-900 text-gray-500 text-center px-2`}
          />
        </div>
        <div className="col-span-8 sm:col-span-5">
          <FieldLabel>Sexo</FieldLabel>
          <select
            value={form.sexo}
            onChange={(e) => onChange({ sexo: e.target.value as "" | "M" | "F" })}
            className={FORM_SELECT_CLASS}
          >
            <option value="">Selecione</option>
            <option value="M">Masculino</option>
            <option value="F">Feminino</option>
          </select>
        </div>
        <div className="col-span-12 sm:col-span-6">
          <FieldLabel>{exigirCpf && !editing ? "CPF *" : "CPF"}</FieldLabel>
          <IconInput
            icon={CreditCard}
            value={form.cpf}
            onChange={(e) => onChange({ cpf: formatCpf(e.target.value) })}
            placeholder="000.000.000-00"
            inputMode="numeric"
            maxLength={14}
          />
          {cpfInvalidoSalvo ? (
            <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">
              O CPF cadastrado é inválido. Confira o documento do cliente e atualize esta informação.
            </p>
          ) : null}
          {exigirCpf && !editing && podeDispensarCpf ? (
            <div className="mt-2 space-y-2">
              <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={form.cpf_dispensa}
                  onChange={(e) => onChange({ cpf_dispensa: e.target.checked })}
                />
                Cadastrar sem CPF, com justificativa
              </label>
              {form.cpf_dispensa ? (
                <textarea
                  value={form.cpf_dispensa_motivo}
                  onChange={(e) => onChange({ cpf_dispensa_motivo: e.target.value })}
                  placeholder="Motivo da exceção"
                  rows={2}
                  className="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-900 dark:border-neutral-600 dark:bg-neutral-800 dark:text-gray-100"
                />
              ) : null}
            </div>
          ) : null}
        </div>
        <div className="col-span-12 sm:col-span-6">
          <FieldLabel>Telefone</FieldLabel>
          <IconInput
            icon={Phone}
            value={form.phone}
            onChange={(e) => onChange({ phone: formatTelefone(e.target.value) })}
            placeholder="(00) 00000-0000"
            inputMode="tel"
            maxLength={20}
          />
        </div>
        <div className="col-span-12 sm:col-span-6">
          <FieldLabel>E-mail</FieldLabel>
          <IconInput
            icon={Mail}
            type="email"
            value={form.email}
            onChange={(e) => onChange({ email: e.target.value })}
            placeholder="email@exemplo.com"
          />
        </div>
        {!hideConvenio && (
          <div className="col-span-12 sm:col-span-6">
            <FieldLabel>Convênio padrão</FieldLabel>
            <select
              value={form.convenio}
              onChange={(e) =>
                onChange({ convenio: e.target.value ? Number(e.target.value) : "" })
              }
              className={FORM_SELECT_CLASS}
            >
              {!findConvenioParticular(convenios) && (
                <option value="">{CONVENIO_PARTICULAR_LABEL}</option>
              )}
              {ordenarConveniosComParticularPrimeiro(convenios).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nome}
                  {isConvenioParticularNome(c.nome) ? " (padrão)" : ""}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <label className="flex items-start gap-2.5 cursor-pointer pt-1">
        <input
          type="checkbox"
          checked={form.allow_whatsapp}
          onChange={(e) => onChange({ allow_whatsapp: e.target.checked })}
          className="mt-0.5 rounded border-gray-300"
          style={{ accentColor }}
        />
        <span className="text-[13px] text-gray-600 dark:text-gray-400 leading-snug">
          Autorizo comunicação pelo WhatsApp (lembretes e cobranças) — LGPD. Marque somente com
          consentimento do cliente.
        </span>
      </label>
    </div>
  );
}
