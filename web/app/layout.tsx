import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'INVENTRA | Inventory Intelligence', description: 'Inventory, procurement and working-capital intelligence.' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body>{children}</body></html>; }
