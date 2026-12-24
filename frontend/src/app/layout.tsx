import type { Metadata } from 'next'
import { Navbar } from '@/components/layout/Navbar'
import { Providers } from '@/components/layout/Providers'
import { ErrorBoundary } from '@/components/ui/ErrorBoundary'
import './globals.css'

// A preview needs the full address of its picture, opengraph-image.png. Vercel tells each project its own.
const host = process.env.VERCEL_PROJECT_PRODUCTION_URL

// Browser tabs and link previews show these. The pages are client components, which cannot export
// metadata, so each has its title in a layout.tsx beside it.
export const metadata: Metadata = {
  metadataBase: new URL(host ? `https://${host}` : 'http://localhost:3000'),
  title: { default: 'StockMind – Stock portfolio analysis', template: '%s · StockMind' },
  description:
    'Tracks a stock portfolio with rule-based risk scores, correlation, news sentiment and an AI chat that knows the positions. A learning project, not investment advice.',
  // './' stands for the address of the page itself.
  openGraph: { siteName: 'StockMind', type: 'website', url: './' },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body style={{ background: '#080C14', color: '#F0F4FF', minHeight: '100dvh' }}>
        <Providers>
          <Navbar />
          <main>
            <ErrorBoundary>{children}</ErrorBoundary>
          </main>
        </Providers>
      </body>
    </html>
  )
}
