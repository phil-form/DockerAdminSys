import { useEffect, useState } from 'react';

// Toutes les requêtes passent par /api : le navigateur ne connaît pas le service "back",
// c'est nginx (dans le conteneur front) qui relaie vers http://back:3000
const API = '/api';

export default function App() {
  const [quote, setQuote] = useState(null);
  const [info, setInfo] = useState(null);
  const [error, setError] = useState('');
  const [text, setText] = useState('');
  const [author, setAuthor] = useState('');

  async function loadRandom() {
    try {
      const res = await fetch(`${API}/quotes/random`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setQuote(await res.json());
      setError('');
    } catch (e) {
      setError(`API injoignable (${e.message})`);
    }
  }

  async function loadInfo() {
    try {
      const res = await fetch(`${API}/info`);
      if (res.ok) setInfo(await res.json());
    } catch {
      setInfo(null);
    }
  }

  async function addQuote(e) {
    e.preventDefault();
    const res = await fetch(`${API}/quotes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, author }),
    });
    if (res.ok) {
      setQuote(await res.json());
      setText('');
      setAuthor('');
      loadInfo();
    } else {
      setError(`Ajout impossible (HTTP ${res.status})`);
    }
  }

  useEffect(() => {
    loadRandom();
    loadInfo();
  }, []);

  return (
    <main>
      <h1>Citations</h1>

      {error && <p className="error">{error}</p>}

      {quote && (
        <figure>
          <blockquote>« {quote.text} »</blockquote>
          <figcaption>— {quote.author} <span className="id">#{quote.id}</span></figcaption>
        </figure>
      )}
      <button onClick={loadRandom}>Une autre !</button>

      <form onSubmit={addQuote}>
        <h2>Ajouter une citation</h2>
        <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Texte" required />
        <input value={author} onChange={(e) => setAuthor(e.target.value)} placeholder="Auteur (facultatif)" />
        <button type="submit">Ajouter</button>
      </form>

      <footer>
        {info
          ? `back v${info.version} · conteneur ${info.hostname} · base ${info.database} · ${info.quotes} citations`
          : 'back : informations indisponibles'}
      </footer>
    </main>
  );
}
