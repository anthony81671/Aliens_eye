'use client';

import { useCallback, useEffect, useState } from 'react';
import { api, Property } from '@/lib/api';

export default function PropertiesPage() {
  const [properties, setProperties] = useState<Property[]>([]);
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    property_name: '',
    address_line_1: '',
    city: '',
    state: '',
    property_type: 'Office',
    building_area_sf: '',
  });

  const load = useCallback(async () => {
    setError('');
    try {
      const params = query ? `?q=${encodeURIComponent(query)}` : '';
      setProperties(await api<Property[]>(`/api/properties${params}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load');
    }
  }, [query]);

  useEffect(() => {
    load();
  }, [load]);

  async function createProperty(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await api('/api/properties', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          building_area_sf: form.building_area_sf ? Number(form.building_area_sf) : null,
        }),
      });
      setForm({ ...form, property_name: '', address_line_1: '', building_area_sf: '' });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create');
    }
  }

  return (
    <>
      <div className="card">
        <h2>Add a property</h2>
        <form onSubmit={createProperty} className="row">
          <label>
            Name
            <input
              value={form.property_name}
              onChange={(e) => setForm({ ...form, property_name: e.target.value })}
            />
          </label>
          <label>
            Address
            <input
              value={form.address_line_1}
              onChange={(e) => setForm({ ...form, address_line_1: e.target.value })}
              required
            />
          </label>
          <label>
            City
            <input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} />
          </label>
          <label>
            State
            <input
              value={form.state}
              onChange={(e) => setForm({ ...form, state: e.target.value })}
              style={{ width: 60 }}
            />
          </label>
          <label>
            Type
            <select
              value={form.property_type}
              onChange={(e) => setForm({ ...form, property_type: e.target.value })}
            >
              <option>Office</option>
              <option>Industrial</option>
              <option>Retail</option>
              <option>Multifamily</option>
              <option>Land</option>
            </select>
          </label>
          <label>
            Building SF
            <input
              type="number"
              value={form.building_area_sf}
              onChange={(e) => setForm({ ...form, building_area_sf: e.target.value })}
              style={{ width: 110 }}
            />
          </label>
          <button className="primary" type="submit">
            Add
          </button>
        </form>
      </div>

      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <h2 style={{ margin: 0 }}>Properties</h2>
          <input
            placeholder="Search name / address / city"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ minWidth: 260 }}
          />
        </div>
        {error && <p className="error">{error}</p>}
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Address</th>
              <th>City</th>
              <th>State</th>
              <th>Type</th>
              <th>SF</th>
            </tr>
          </thead>
          <tbody>
            {properties.map((p) => (
              <tr key={p.id}>
                <td>{p.property_name ?? '—'}</td>
                <td>{p.address_line_1}</td>
                <td>{p.city ?? '—'}</td>
                <td>{p.state ?? '—'}</td>
                <td>{p.property_type ?? '—'}</td>
                <td>{p.building_area_sf ? Number(p.building_area_sf).toLocaleString() : '—'}</td>
              </tr>
            ))}
            {properties.length === 0 && (
              <tr>
                <td colSpan={6}>No properties yet. Sign in on the home page, then add one above.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
