"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { FormPessoa } from "@/components/lwk-saude/FormPessoa";
import { Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type DadosPessoa, type PessoaSaude } from "@/lib/lwk-saude-api";

export default function EditarPessoaPage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  const router = useRouter();
  const voltar = `/loja/${slug}/lwk-saude/pessoas/${id}`;
  const [pessoa, setPessoa] = useState<PessoaSaude | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => {
    SaudeAPI.pessoa(Number(id))
      .then(setPessoa)
      .catch((e) => setErro(mensagemErro(e, "Pessoa não encontrada.")));
  }, [id]);

  async function salvar(dados: DadosPessoa) {
    setSalvando(true);
    setErro("");
    try {
      await SaudeAPI.salvar(Number(id), dados);
      router.replace(voltar);
    } catch (e) {
      setErro(mensagemErro(e));
      setSalvando(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <Titulo titulo="Editar pessoa monitorada" />
      {pessoa ? (
        <FormPessoa inicial={pessoa} salvando={salvando} erro={erro} aoSalvar={salvar} aoCancelar={() => router.push(voltar)} />
      ) : (
        <p className="text-sm text-gray-500">{erro || "Carregando…"}</p>
      )}
    </div>
  );
}
