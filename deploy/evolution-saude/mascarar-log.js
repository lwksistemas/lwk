// Filtra o log da Evolution antes do Docker gravar.
// Corta texto de conversa, nome, telefone, mídia e chaves do protocolo.
// Lê linha a linha: o dump do Baileys quebra string longa em várias linhas.
const readline = require("readline");

const CAMPOS_TEXTO = [
  "conversation",
  "text",
  "caption",
  "contentText",
  "hydratedContentText",
  "comment",
  "description",
  "title",
  "footerText",
  "buttonText",
  "displayText",
  "pushName",
  "notifyName",
  "verifiedName",
  "notify",
];
const CAMPOS_SEGREDO = [
  "privKey",
  "rootKey",
  "chainKey",
  "baseKey",
  "pubKey",
  "messageSecret",
  "mediaKey",
  "jpegThumbnail",
  "fileSha256",
  "fileEncSha256",
  "directPath",
  "url",
  "streamingSidecar",
  "scansSidecar",
  "ephemeralKeyPair",
  "lastRemoteEphemeralKey",
  "signedIdentityKey",
  "identityKey",
];
const TEXTO = new Set(CAMPOS_TEXTO);
const SEGREDO = new Set(CAMPOS_SEGREDO);
const CAMPO = new RegExp(
  "^(\\s*(?:" + CAMPOS_TEXTO.concat(CAMPOS_SEGREDO).join("|") + "))\\s*:\\s*(.*)$"
);
const TELEFONE = [
  [/(\d{3,})(\d{4})@(s\.whatsapp\.net|lid|c\.us|g\.us)/g, "…$2@$3"],
  [/\b55\d{6,7}(\d{4})\b/g, "55…$1"],
  [/\b([1-9]\d)9\d{4}(\d{4})\b/g, "$1…$2"],
];

let pendente = null; // { tipo: "texto"|"segredo", quote?: string, linhas: number }

function mascararTelefone(linha) {
  for (const [re, troca] of TELEFONE) linha = linha.replace(re, troca);
  return linha;
}

function fechaAspas(texto, quote, inicio) {
  for (let i = inicio; i < texto.length; i += 1) {
    if (texto[i] === "\\") {
      i += 1;
      continue;
    }
    if (texto[i] === quote) return i;
  }
  return -1;
}

function pareceCampo(linha) {
  return /^\s*[A-Za-z][A-Za-z0-9_]*\s*:/.test(linha);
}

function redigirValor(prefixo, valor, campo) {
  if (TEXTO.has(campo)) {
    if (valor === "null" || valor === "undefined" || valor.startsWith("null") || valor.startsWith("undefined")) {
      return prefixo + ": " + valor;
    }
    const quote = valor[0];
    if (quote === "'" || quote === '"') {
      const fim = fechaAspas(valor, quote, 1);
      if (fim === -1) {
        pendente = { tipo: "texto", quote, linhas: 0 };
        return prefixo + ": " + quote + "[texto]" + quote;
      }
      return prefixo + ": " + quote + "[texto]" + quote + valor.slice(fim + 1);
    }
    return prefixo + ": [texto]";
  }
  if (valor === "null" || valor === "undefined" || valor.startsWith("null") || valor.startsWith("undefined")) {
    return prefixo + ": " + valor;
  }
  if (valor.startsWith("<Buffer") && !valor.includes(">")) {
    pendente = { tipo: "segredo", linhas: 0 };
  }
  return prefixo + ": [oculto]";
}

function filtrar(linha) {
  if (pendente) {
    pendente.linhas += 1;
    if (pendente.tipo === "texto") {
      if (fechaAspas(linha, pendente.quote, 0) !== -1 || pendente.linhas > 80 || pareceCampo(linha)) {
        pendente = null;
      }
      return null;
    }
    if (linha.includes(">") || pendente.linhas > 20 || pareceCampo(linha)) {
      pendente = null;
    }
    return null;
  }

  const m = linha.match(CAMPO);
  if (m) {
    const prefixo = m[1];
    const campo = prefixo.trim();
    linha = redigirValor(prefixo, m[2], campo);
  } else {
    linha = linha.replace(
      /\b(conversation|caption|pushName|text)\s*:\s*(['"])(?:\\.|(?!\2).)*\2/g,
      "$1: $2[texto]$2"
    );
  }
  return mascararTelefone(linha);
}

const rl = readline.createInterface({ input: process.stdin, terminal: false });
rl.on("line", (linha) => {
  const saida = filtrar(linha);
  if (saida !== null) process.stdout.write(saida + "\n");
});
