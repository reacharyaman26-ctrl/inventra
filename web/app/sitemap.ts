import type { MetadataRoute } from 'next';
const base = 'https://inventra-hackeraw012-3200.vercel.app';
export default function sitemap(): MetadataRoute.Sitemap {
  const pages = [
    ['', 1], ['/product', 0.9], ['/research', 0.8], ['/pricing', 0.7],
    ['/faq', 0.6], ['/contact', 0.5], ['/privacy', 0.3], ['/terms', 0.3],
    ['/dynamic-lab', 0.7], ['/portfolio-lab', 0.7], ['/supplier-intelligence', 0.7], ['/scenario-lab', 0.7],
  ] as const;
  return pages.map(([path, priority]) => ({
    url: base + path,
    lastModified: new Date(),
    changeFrequency: path === '' ? 'weekly' : 'monthly',
    priority,
  }));
}
