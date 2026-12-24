import type { Metadata } from 'next'

export const metadata: Metadata = { title: 'Portfolio Analysis' }

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
