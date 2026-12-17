import type { MetadataRoute } from 'next';
export default function robots():MetadataRoute.Robots{return {rules:{userAgent:'*',allow:'/'},sitemap:'https://inventra-hackeraw012-3200.vercel.app/sitemap.xml'};}
