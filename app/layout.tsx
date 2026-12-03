import type { Metadata } from "next";
import { IBM_Plex_Mono, Inter } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { release, risk } from "@/lib/platform-status";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-plex-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "Nyeri Climate Intelligence",
    template: "%s · NCI",
  },
  description:
    "Nyeri Climate Intelligence (NCI) is a climate intelligence and environmental monitoring platform for Nyeri County, Kenya, developed by OmniTrust Africa.",
  applicationName: "Nyeri Climate Intelligence",
  authors: [{ name: "OmniTrust Africa" }],
  robots: { index: true, follow: true },
};

/**
 * Theme is applied before first paint from a stored preference, so a dark-mode
 * user never sees a light flash. Light remains the default.
 */
const themeScript = `(function(){try{var t=localStorage.getItem("nci-theme");if(t==="dark"||t==="light"){document.documentElement.dataset.theme=t;}}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-KE" className={`${inter.variable} ${plexMono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-dvh font-sans antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:border focus:border-deep focus:bg-deep focus:px-4 focus:py-2 focus:text-sm focus:text-on-brand"
        >
          Skip to content
        </a>
        <AppShell
          dataThrough={risk.latestObservation}
          release={`${release.stage} · v${release.version}`}
        >
          {children}
        </AppShell>
      </body>
    </html>
  );
}
