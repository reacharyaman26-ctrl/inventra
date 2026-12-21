'use client';

import { useId } from 'react';
import type { CSSProperties } from 'react';
import { useRegion, COUNTRIES, CURRENCIES } from '@/components/RegionProvider';

const selectStyle: CSSProperties = {
  maxWidth: 118, minWidth: 0, border: '1px solid #35483a', borderRadius: 7,
  background: '#101a13', color: '#cbd8cc', padding: '7px 8px', fontSize: 10,
};

export function RegionSelector() {
  const id = useId();
  const { country, currency, setCountry, setCurrency } = useRegion();
  return (
    <div aria-label="Regional preferences" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
      <label className="sr-only" htmlFor={`${id}-country`}>Country or region</label>
      <select id={`${id}-country`} value={country.code} onChange={event => setCountry(event.target.value)} style={selectStyle}>
        {COUNTRIES.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
      </select>
      <label className="sr-only" htmlFor={`${id}-currency`}>Display currency</label>
      <select id={`${id}-currency`} value={currency} onChange={event => setCurrency(event.target.value as typeof CURRENCIES[number])} style={{ ...selectStyle, maxWidth: 76 }}>
        {CURRENCIES.map(code => <option key={code} value={code}>{code}</option>)}
      </select>
    </div>
  );
}
