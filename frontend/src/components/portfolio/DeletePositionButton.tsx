'use client'

import { useState } from 'react'
import { useDeletePosition } from '@/lib/hooks'

export function DeletePositionButton({
  positionId,
  ticker,
  portfolioId,
}: {
  positionId: number
  ticker: string
  portfolioId: number
}) {
  const [confirming, setConfirming] = useState(false)
  const deletePosition = useDeletePosition(portfolioId)

  if (confirming) {
    return (
      <div className="flex flex-wrap items-center gap-x-2">
        <span className="text-yellow-400 text-xs">Remove {ticker}?</span>
        <div className="flex gap-x-2 max-md:-ml-3 max-md:gap-x-0">
          <button
            onClick={() => deletePosition.mutate(positionId)}
            disabled={deletePosition.isPending}
            className="text-red-400 hover:text-red-300 text-xs font-medium max-md:px-3 max-md:py-2"
          >
            Yes
          </button>
          <button
            onClick={() => setConfirming(false)}
            className="text-gray-500 hover:text-gray-300 text-xs max-md:px-3 max-md:py-2"
          >
            No
          </button>
        </div>
      </div>
    )
  }

  return (
    <button
      onClick={() => setConfirming(true)}
      className="text-gray-600 hover:text-red-400 transition-colors text-xs max-md:-m-2 max-md:p-2"
    >
      Remove
    </button>
  )
}
