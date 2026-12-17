import type { MetadataRoute } from 'next';
const base='https://inventra-hackeraw012-3200.vercel.app';
export default function sitemap():MetadataRoute.Sitemap{return ['','/product','/research','/pricing','/faq','/contact','/privacy','/terms'].map(path=>({url:base+path,lastModified:new Date(),changeFrequency:path===''?'weekly':'monthly',priority:path===''?1:0.6}));}
