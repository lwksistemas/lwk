// Mascara telefones e ids do WhatsApp no log (mantém os 4 últimos dígitos, horários e códigos de erro).
// Lê linha a linha e escreve na hora: nada fica preso em buffer.
const readline = require("readline");
const regras = [
  [/(\d{3,})(\d{4})@(s\.whatsapp\.net|lid|c\.us|g\.us)/g, "…$2@$3"],
  [/\b55\d{6,7}(\d{4})\b/g, "55…$1"],
  [/\b([1-9]\d)9\d{4}(\d{4})\b/g, "$1…$2"],
];
readline.createInterface({ input: process.stdin, terminal: false }).on("line", (linha) => {
  for (const [re, troca] of regras) linha = linha.replace(re, troca);
  process.stdout.write(linha + "\n");
});
