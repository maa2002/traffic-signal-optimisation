import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { ModeProvider } from "@/lib/mode";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Tuple Trouble — AI Traffic Prediction & Adaptive Signal Control",
  description:
    "An end-to-end ML system that forecasts urban traffic 15 minutes ahead and uses those predictions to control adaptive traffic signals. UTS AI Studio, Autumn 2026.",
  authors: [
    { name: "Marinto Richee James" },
    { name: "Muhammad Abdullah Aamir" },
    { name: "Rithviknath Gali" },
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // Pre-hydration script: read the saved mode out of localStorage and apply
  // it to <html data-mode> before React renders. Without this, tech-mode users
  // get a brief story-mode (lime) flash on every cold load while React's
  // useEffect waits to run after paint.
  const setInitialMode = `(function(){try{var m=localStorage.getItem('tt-mode');if(m==='story'||m==='tech'){document.documentElement.setAttribute('data-mode',m);}}catch(e){}})();`;

  return (
    <html
      lang="en"
      data-mode="story"
      className={`${geistSans.variable} ${geistMono.variable} antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: setInitialMode }} />
      </head>
      <body className="min-h-screen text-foreground">
        <ModeProvider>{children}</ModeProvider>
      </body>
    </html>
  );
}
