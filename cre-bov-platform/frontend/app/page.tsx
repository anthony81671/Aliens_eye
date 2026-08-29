'use client';

import { useEffect, useState } from 'react';
import { api, getToken, setToken } from '@/lib/api';

export default function Home() {
  const [loggedIn, setLoggedIn] = useState(false);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [orgName, setOrgName] = useState('');
  const [error, setError] = useState('');

  useEffect(() => setLoggedIn(Boolean(getToken())), []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      if (mode === 'register') {
        await api('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify({ email, password, organization_name: orgName }),
        });
      }
      const res = await api<{ access_token: string }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      setToken(res.access_token);
      setLoggedIn(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed');
    }
  }

  if (loggedIn) {
    return (
      <div className="card">
        <h2>Welcome</h2>
        <p>
          You are signed in. Head to <a href="/properties">Properties</a> to browse and create
          property records, or use the API docs at{' '}
          <a href={`${process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'}/docs`}>
            /docs
          </a>{' '}
          for CSV imports, comp search, and BOV generation.
        </p>
        <button
          onClick={() => {
            setToken(null);
            setLoggedIn(false);
          }}
        >
          Sign out
        </button>
      </div>
    );
  }

  return (
    <div className="card" style={{ maxWidth: 420 }}>
      <h2>{mode === 'login' ? 'Sign in' : 'Create an account'}</h2>
      <form onSubmit={submit} className="row" style={{ flexDirection: 'column', alignItems: 'stretch' }}>
        {mode === 'register' && (
          <label>
            Organization
            <input value={orgName} onChange={(e) => setOrgName(e.target.value)} required />
          </label>
        )}
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
          />
        </label>
        <button className="primary" type="submit">
          {mode === 'login' ? 'Sign in' : 'Register'}
        </button>
      </form>
      <p>
        <a
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setMode(mode === 'login' ? 'register' : 'login');
          }}
        >
          {mode === 'login' ? 'Need an account? Register' : 'Have an account? Sign in'}
        </a>
      </p>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
