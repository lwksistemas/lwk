"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { FormPessoa } from "@/components/lwk-saude/FormPessoa";
import { Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type DadosPessoa } from "@/lib/lwk-saude-api";

export default function NovaPessoaPage() {
  const { slug } = useParams<{ slug: string }>();
  const router = useRouter();
  const base = `/loja/${slug}/lwk-saude`;
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  async function salvar(dados: DadosPessoa) {
    setSalvando(true);
    setErro("");
    try {
      const pessoa = await SaudeAPI.criar(dados);
      router.replace(`${base}/pessoas/${pessoa.id}?parear=1`);
    } catch (e) {
      setErro(mensagemErro(e));
      setSalvando(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <Titulo titulo="Cadastrar pessoa monitorada" subtitulo="Depois de salvar, aparece o QR code para parear o celular dela." />
      <FormPessoa salvando={salvando} erro={erro} aoSalvar={salvar} aoCancelar={() => router.push(`${base}/pessoas`)} />
    </div>
  );
}
