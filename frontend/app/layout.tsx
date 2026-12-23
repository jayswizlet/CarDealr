import type { Metadata } from "next";
import { Barlow, Barlow_Condensed } from "next/font/google";
import Link from "next/link";
import "./globals.css";

// Barlow is drawn from California's license plates and highway signs.
const body = Barlow({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-body" });
const display = Barlow_Condensed({ subsets: ["latin"], weight: ["600"], variable: "--font-display" });

export const metadata: Metadata = {
  title: { default: "CarDealr: Bay Area GR86, M3 and Type R deals", template: "%s | CarDealr" },
  description: "Finds Bay Area GR86, M3 and Civic Type R listings priced below comparable cars.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${body.variable} ${display.variable}`}>
      <body className="min-h-screen flex flex-col">
        <header className="bg-ink text-white">
          <div className="wrap h-14 flex items-center justify-between">
            <Link href="/" className="font-display font-semibold text-2xl">CarDealr</Link>
            <nav className="flex gap-6 text-base">
              <Link href="/" className="py-2 hover:underline underline-offset-4">Cars</Link>
              <Link href="/how-it-works" className="py-2 hover:underline underline-offset-4">How it works</Link>
            </nav>
          </div>
        </header>
        <main className="flex-1 pb-20">{children}</main>
        <footer className="border-t-2 border-ink">
          <div className="wrap py-6 flex flex-wrap justify-between gap-x-8 gap-y-2 text-base text-soft">
            <p>A personal project by Jason Nguyen. Check price and condition with the dealer.</p>
            <a href="https://github.com/jayswizlet/CarDealr" className="link">Code on GitHub</a>
          </div>
        </footer>
      </body>
    </html>
  );
}
