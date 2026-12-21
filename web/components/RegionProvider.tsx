'use client';

import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';

export const COUNTRIES = [
  { name: 'India', code: 'IN', currency: 'INR', locale: 'en-IN' },
  { name: 'United States', code: 'US', currency: 'USD', locale: 'en-US' },
  { name: 'United Kingdom', code: 'GB', currency: 'GBP', locale: 'en-GB' },
  { name: 'United Arab Emirates', code: 'AE', currency: 'AED', locale: 'en-AE' },
  { name: 'Canada', code: 'CA', currency: 'CAD', locale: 'en-CA' },
  { name: 'Australia', code: 'AU', currency: 'AUD', locale: 'en-AU' },
  { name: 'Singapore', code: 'SG', currency: 'SGD', locale: 'en-SG' },
  { name: 'Germany', code: 'DE', currency: 'EUR', locale: 'de-DE' },
  { name: 'France', code: 'FR', currency: 'EUR', locale: 'fr-FR' },
  { name: 'Ireland', code: 'IE', currency: 'EUR', locale: 'en-IE' },
  { name: 'Netherlands', code: 'NL', currency: 'EUR', locale: 'nl-NL' },
  { name: 'Spain', code: 'ES', currency: 'EUR', locale: 'es-ES' },
  { name: 'Italy', code: 'IT', currency: 'EUR', locale: 'it-IT' },
  { name: 'Portugal', code: 'PT', currency: 'EUR', locale: 'pt-PT' },
  { name: 'Japan', code: 'JP', currency: 'JPY', locale: 'ja-JP' },
  { name: 'China', code: 'CN', currency: 'CNY', locale: 'zh-CN' },
  { name: 'Hong Kong', code: 'HK', currency: 'HKD', locale: 'zh-HK' },
  { name: 'New Zealand', code: 'NZ', currency: 'NZD', locale: 'en-NZ' },
  { name: 'Switzerland', code: 'CH', currency: 'CHF', locale: 'de-CH' },
  { name: 'Sweden', code: 'SE', currency: 'SEK', locale: 'sv-SE' },
  { name: 'Norway', code: 'NO', currency: 'NOK', locale: 'nb-NO' },
  { name: 'Denmark', code: 'DK', currency: 'DKK', locale: 'da-DK' },
  { name: 'South Africa', code: 'ZA', currency: 'ZAR', locale: 'en-ZA' },
  { name: 'Brazil', code: 'BR', currency: 'BRL', locale: 'pt-BR' },
  { name: 'Mexico', code: 'MX', currency: 'MXN', locale: 'es-MX' },
  { name: 'Saudi Arabia', code: 'SA', currency: 'SAR', locale: 'en-SA' },
  { name: 'Qatar', code: 'QA', currency: 'QAR', locale: 'en-QA' },
  { name: 'Kuwait', code: 'KW', currency: 'KWD', locale: 'en-KW' },
  { name: 'Malaysia', code: 'MY', currency: 'MYR', locale: 'ms-MY' },
  { name: 'Indonesia', code: 'ID', currency: 'IDR', locale: 'id-ID' },
  { name: 'Thailand', code: 'TH', currency: 'THB', locale: 'th-TH' },
  { name: 'Philippines', code: 'PH', currency: 'PHP', locale: 'en-PH' },
  { name: 'South Korea', code: 'KR', currency: 'KRW', locale: 'ko-KR' },
  { name: 'Turkey', code: 'TR', currency: 'TRY', locale: 'tr-TR' },
  { name: 'Poland', code: 'PL', currency: 'PLN', locale: 'pl-PL' },
  { name: 'Israel', code: 'IL', currency: 'ILS', locale: 'he-IL' },
] as const;

export const CURRENCIES = ['INR','USD','GBP','EUR','AED','CAD','AUD','SGD','JPY','CNY','HKD','NZD','CHF','SEK','NOK','DKK','ZAR','BRL','MXN','SAR','QAR','KWD','MYR','IDR','THB','PHP','KRW','TRY','PLN','ILS'] as const;
type Currency = typeof CURRENCIES[number];
type Country = typeof COUNTRIES[number];
type RegionValue = { country: Country; currency: Currency; setCountry: (code: string) => void; setCurrency: (currency: Currency) => void; formatMoney: (amount: number, options?: Intl.NumberFormatOptions) => string };
const RegionContext = createContext<RegionValue | null>(null);

export function RegionProvider({ children }: { children: React.ReactNode }) {
  const [country, setCountryState] = useState<Country>(COUNTRIES[0]);
  const [currency, setCurrencyState] = useState<Currency>('INR');

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('inventra-region') || 'null');
      if (saved?.country) {
        const match = COUNTRIES.find(item => item.code === saved.country);
        if (match) setCountryState(match);
      }
      if (CURRENCIES.includes(saved?.currency)) setCurrencyState(saved.currency);
    } catch { /* Keep the safe India/INR default when storage is unavailable. */ }
  }, []);

  const value = useMemo<RegionValue>(() => ({
    country,
    currency,
    setCountry: (code) => {
      const next = COUNTRIES.find(item => item.code === code);
      if (!next) return;
      setCountryState(next);
      setCurrencyState(next.currency);
      try { localStorage.setItem('inventra-region', JSON.stringify({ country: next.code, currency: next.currency })); } catch { /* Storage is optional. */ }
    },
    setCurrency: (next) => {
      if (!CURRENCIES.includes(next)) return;
      setCurrencyState(next);
      try { localStorage.setItem('inventra-region', JSON.stringify({ country: country.code, currency: next })); } catch { /* Storage is optional. */ }
    },
    formatMoney: (amount, options = {}) => new Intl.NumberFormat(country.locale, { style: 'currency', currency, maximumFractionDigits: currency === 'JPY' || currency === 'KRW' ? 0 : 2, ...options }).format(amount),
  }), [country, currency]);

  return <RegionContext.Provider value={value}>{children}</RegionContext.Provider>;
}

export function useRegion() {
  const value = useContext(RegionContext);
  if (!value) throw new Error('useRegion must be used inside RegionProvider');
  return value;
}
