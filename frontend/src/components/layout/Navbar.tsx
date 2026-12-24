'use client'

import { useEffect, useRef } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'

const navItems = [
  { href: '/', label: 'Dashboard' },
  { href: '/daily', label: 'Daily' },
  { href: '/watchlist', label: 'Watchlist' },
  { href: '/chat', label: 'AI Chat' },
  { href: '/scenarios', label: 'Scenarios' },
  { href: '/decisions', label: 'Decisions' },
  { href: '/insider', label: 'Insider' },
  { href: '/journal', label: 'Journal' },
  { href: '/sizing', label: 'Sizing' },
  { href: '/calendar', label: 'Calendar' },
]

export function Navbar() {
  const pathname = usePathname()
  const activeLink = useRef<HTMLAnchorElement>(null)

  // On a narrow screen the links scroll sideways, and the current one can be out of sight.
  // scrollIntoView() would do it too, but can move the page as well.
  useEffect(() => {
    const link = activeLink.current
    const row = link?.parentElement
    if (link && row) row.scrollLeft = link.offsetLeft - (row.clientWidth - link.offsetWidth) / 2
  }, [pathname])

  return (
    <header
      className="flex flex-wrap items-center justify-between gap-x-8 px-4 sm:px-7 lg:flex-nowrap"
      style={{
        position: 'sticky',
        top: 'calc(var(--header-cover) - var(--header-height))',
        zIndex: 50,
        height: 'var(--header-height)',
        background: 'rgba(8,12,20,0.92)',
        backdropFilter: 'blur(20px)',
        borderBottom: '1px solid rgba(255,255,255,0.07)',
      }}
    >
      {/* Logo */}
      <Link href="/" style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0, textDecoration: 'none' }}>
        <div style={{
          width: 28,
          height: 28,
          borderRadius: 8,
          background: 'linear-gradient(135deg, #22c55e 0%, #16a34a 100%)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontSize: 13,
          fontWeight: 800,
          color: '#000',
        }}>S</div>
        <span style={{ fontSize: 16, fontWeight: 800, color: '#F0F4FF', letterSpacing: -0.3 }}>StockMind</span>
      </Link>

      {/* Nav links */}
      <nav className="order-last -mx-4 flex w-[calc(100%+2rem)] gap-0.5 overflow-x-auto px-4 sm:-mx-7 sm:w-[calc(100%+3.5rem)] sm:px-7 lg:order-none lg:mx-0 lg:w-auto lg:flex-1 lg:px-0">
        {navItems.map((item) => {
          const isActive = pathname === item.href
          return (
            <Link
              key={item.href}
              href={item.href}
              ref={isActive ? activeLink : undefined}
              className="px-3 py-2.5 sm:max-lg:grow sm:max-lg:px-1 sm:max-lg:text-center lg:py-1.5"
              style={{
                borderRadius: 8,
                fontSize: 13,
                fontWeight: isActive ? 600 : 400,
                color: isActive ? '#F0F4FF' : '#8B96B0',
                background: isActive ? 'rgba(255,255,255,0.07)' : 'transparent',
                textDecoration: 'none',
                whiteSpace: 'nowrap',
                transition: 'all 0.15s',
              }}
            >
              {item.label}
            </Link>
          )
        })}
      </nav>

      {/* Status dot */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
        <span style={{
          width: 7,
          height: 7,
          borderRadius: '50%',
          background: '#22c55e',
          boxShadow: '0 0 6px #22c55e',
          display: 'block',
        }} />
        <span style={{ fontSize: 11, color: '#8B96B0' }}>Live</span>
      </div>
    </header>
  )
}
