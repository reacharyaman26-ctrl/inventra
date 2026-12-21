import type { Metadata } from 'next';
import './globals.css';
import './marketing.css';
import AuthProvider from '@/components/AuthProvider';
import { RegionProvider } from '@/components/RegionProvider';

const siteUrl = 'https://inventra-beta-seven.vercel.app';

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: { default: 'INVENTRA | Inventory Decision Intelligence', template: '%s | INVENTRA' },
  description: 'An early-access research workspace for demand forecasting, inventory policy experiments and working-capital analysis.',
  applicationName: 'INVENTRA',
  openGraph: {
    type: 'website',
    siteName: 'INVENTRA',
    title: 'INVENTRA | Inventory Decision Intelligence',
    description: 'Explore inventory decisions with transparent assumptions, chronological forecast validation and reproducible research workflows.',
    url: siteUrl,
  },
  twitter: {
    card: 'summary_large_image',
    title: 'INVENTRA | Inventory Decision Intelligence',
    description: 'An early-access research edition for exploring demand, inventory and working-capital decisions.',
  },
  robots: { index: true, follow: true },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><RegionProvider><AuthProvider>{children}</AuthProvider></RegionProvider></body></html>;
}