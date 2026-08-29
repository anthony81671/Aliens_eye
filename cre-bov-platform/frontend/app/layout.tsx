import './globals.css';

export const metadata = {
  title: 'CRE BOV Intelligence Platform',
  description: 'Comparable intelligence and Broker Opinion of Value workflow',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topbar">
          <strong>CRE BOV Platform</strong>
          <nav>
            <a href="/">Home</a>
            <a href="/properties">Properties</a>
          </nav>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
