'use client'

import { useQuery } from '@tanstack/react-query'
import type { AxiosError } from 'axios'

import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { portfolioApi } from '@/lib/api'

type CorrelationPair = {
  ticker_1: string
  ticker_2: string
  correlation?: number
}

type CorrelationResponse = {
  matrix: Record<string, Record<string, number | null>>
  tickers: string[]
  warning?: string | null
  note?: string | null
  average_correlation?: number
  high_correlation_pairs?: CorrelationPair[]
  failed_tickers?: string[]
}

export function CorrelationMatrix({ portfolioId }: { portfolioId: number }) {
  const { data, error } = useQuery<CorrelationResponse, AxiosError<{ detail?: unknown }>>({
    queryKey: ['correlation', portfolioId],
    queryFn: () => portfolioApi.correlation(portfolioId).then((r) => r.data),
    enabled: !!portfolioId,
    // Asking again does not change the server's reason, such as too few stocks.
    retry: (failures, error) => failures < 2 && (error.response?.status ?? 500) >= 500,
  })

  if (!data) {
    if (portfolioId && !error) return <LoadingSpinner size="sm" />
    const reason = error?.response?.data?.detail
    return (
      <div className="text-center py-4 text-gray-600 text-xs">
        {typeof reason === 'string' ? reason : 'Could not load the correlation. Try again in a moment.'}
      </div>
    )
  }

  const { tickers, matrix } = data
  const hasGaps = tickers.some((row) => tickers.some((col) => matrix[row][col] === null))

  const getColor = (value: number | null) => {
    if (value === null) return 'text-gray-600'
    if (value >= 0.8) return 'bg-red-500/30 text-red-300'
    if (value >= 0.5) return 'bg-yellow-500/20 text-yellow-300'
    if (value >= 0.2) return 'bg-blue-500/10 text-blue-300'
    if (value >= -0.2) return 'bg-gray-800 text-gray-400'
    return 'bg-green-500/10 text-green-300'
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between text-xs">
        <span className="text-gray-400">Correlation Matrix</span>
        {data.warning && (
          <span className="text-yellow-400 text-xs">{data.warning}</span>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr>
              <th className="w-16 pb-2" />
              {tickers.map((ticker) => (
                <th key={ticker} className="text-center pb-2 text-gray-500 font-medium px-1">
                  {ticker}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tickers.map((row) => (
              <tr key={row}>
                <td className="text-gray-500 font-medium pr-2 py-1">{row}</td>
                {tickers.map((col) => {
                  const value = matrix[row][col]
                  const color = row === col ? 'bg-gray-700 text-gray-500' : getColor(value)
                  return (
                    <td key={col} className="py-1 px-1">
                      <div className={`text-center rounded px-1 py-1 font-mono ${color}`}>
                        {value === null ? '–' : value.toFixed(2)}
                      </div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.average_correlation !== undefined && (
        <p className="text-gray-600 text-xs text-right">
          Avg correlation: {data.average_correlation.toFixed(3)}
        </p>
      )}

      {hasGaps && (
        <p className="text-gray-500 text-xs">
          “–” marks pairs that cannot be compared: too few common trading days, or a price that did not move.
        </p>
      )}
      {!!data.failed_tickers?.length && (
        <p className="text-gray-500 text-xs">
          Left out, because the prices could not be loaded: {data.failed_tickers.join(', ')}
        </p>
      )}
      {data.note && <p className="text-gray-500 text-xs">{data.note}</p>}

      {data.high_correlation_pairs && data.high_correlation_pairs.length > 0 && (
        <div className="bg-yellow-500/10 border border-yellow-500/20 rounded-lg p-3">
          <p className="text-yellow-400 text-xs font-medium mb-1">High Correlation Pairs</p>
          {data.high_correlation_pairs.map((pair) => (
            <p key={`${pair.ticker_1}-${pair.ticker_2}`} className="text-yellow-300 text-xs">
              {pair.ticker_1} ↔ {pair.ticker_2}: {pair.correlation?.toFixed(3)}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}
