import type { Metadata } from 'next'

export async function generateMetadata({ params }: { params: Promise<{ ticker: string }> }): Promise<Metadata> {
  // Unlike a page, this function gets the ticker already decoded.
  const { ticker } = await params
  return { title: ticker.toUpperCase() }
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
