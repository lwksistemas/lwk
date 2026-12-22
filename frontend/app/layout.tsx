import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";
import { InstallPWA } from "@/components/pwa/InstallPWA";

const inter = Inter({ subsets: ["latin"] });

export const viewport: Viewport = {
  themeColor: "#46cce4ff",
  viewportFit: "cover",
  colorScheme: "only light",
};

const appFinanceiro = process.env.LWK_FRONTEND_APP === "financeiro" || process.env.NEXT_PUBLIC_LWK_FRONTEND_APP === "financeiro";

export const metadata: Metadata = {
  title: appFinanceiro ? "LWK Financeiro" : "LWK Sistemas - Gestão de Lojas",
  description: appFinanceiro ? "LWK Financeiro" : "Sistema de gestão multi-loja: clínica estética, agenda, financeiro",
  manifest: appFinanceiro ? "/manifest-financeiro.json" : "/manifest.json",
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: appFinanceiro ? "LWK Financeiro" : "LWK Sistemas",
  },
  icons: {
    icon: [{ url: appFinanceiro ? "/icons/financeiro-192.png" : "/icons/icon.svg" }],
    apple: [{ url: appFinanceiro ? "/icons/financeiro-192.png" : "/icons/icon.svg" }],
  },
  other: {
    "cache-control": "no-cache, no-store, must-revalidate",
    "pragma": "no-cache",
    "expires": "0",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="pt-BR" suppressHydrationWarning className="scroll-smooth w-full min-w-full m-0 p-0 overflow-x-hidden">
      <head>
        <meta name="apple-mobile-web-app-capable" content="yes" />
        <meta name="apple-mobile-web-app-status-bar-style" content="default" />
        <meta httpEquiv="Cache-Control" content="no-cache, no-store, must-revalidate" />
        <meta httpEquiv="Pragma" content="no-cache" />
        <meta httpEquiv="Expires" content="0" />
        <script
          dangerouslySetInnerHTML={{
            __html: `
              (function() {
                try {
                  var path = location.pathname || '';
                  var root = document.documentElement;
                  function aplicar(isDark) {
                    root.classList.toggle('dark', isDark);
                    root.style.colorScheme = isDark ? 'dark' : 'only light';
                  }
                  if (path.indexOf('/confirmar-agendamento') === 0 || path.indexOf('/assinar') === 0 || path.indexOf('/agendamento-online') === 0 || /\\/loja\\/[^/]+\\/agendamento-online(?:\\/|$)/.test(path)) {
                    aplicar(false);
                    return;
                  }
                  if (/\\/loja\\/[^/]+\\/agenda(?:\\/|$)/.test(path) || path.indexOf('clinica-beleza') !== -1) {
                    aplicar(localStorage.getItem('lwk-clinica-dark') === 'true');
                    return;
                  }
                  var theme = localStorage.getItem('theme');
                  // Padrão: sempre modo CLARO, inclusive no celular.
                  // Só ativa dark se o usuário tiver escolhido explicitamente.
                  aplicar(theme === 'dark');
                } catch (e) {}
              })();
            `,
          }}
        />
      </head>
      <body className={`${inter.className} bg-white dark:bg-gray-900 transition-colors duration-200 w-full min-w-full m-0 p-0 overflow-x-hidden antialiased`}>
        <Providers>{children}</Providers>
        <InstallPWA />
      </body>
    </html>
  );
}
