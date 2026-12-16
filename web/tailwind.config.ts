import type { Config } from 'tailwindcss';
const config: Config = { content: ['./app/**/*.{js,ts,jsx,tsx}'], theme: { extend: { colors: { ink: '#090f0d', panel: '#111a16', line: '#25352d', muted: '#82938a', acid: '#c6f36b', emerald: '#1e7654' } } }, plugins: [] };
export default config;
