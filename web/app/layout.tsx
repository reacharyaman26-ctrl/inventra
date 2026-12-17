import type { Metadata } from 'next';
import './globals.css';
import './marketing.css';
export const metadata: Metadata = { title: 'INVENTRA | Inventory Intelligence', description: 'Demand forecasting, inventory optimisation, supplier intelligence and working-capital decision support.' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body>{children}</body></html>; }
