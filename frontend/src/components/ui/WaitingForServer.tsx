'use client'

import { useIsFetching, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import { EmptyState } from './EmptyState'
import { LoadingSpinner } from './LoadingSpinner'

/** Fades in after a few seconds, so that it is only seen when an answer takes unusually long. */
export function SlowServerNote() {
  return (
    <p className="slow-server-note text-center text-sm text-gray-500">
      The server sleeps when nobody uses it. Waking it up takes about a minute.
    </p>
  )
}

/** Stands in for data that has not arrived yet, or could not be loaded. */
export function WaitingForServer({ failed }: { failed: boolean }) {
  const queryClient = useQueryClient()
  const isFetching = useIsFetching() > 0  // also after a click on "Try again"

  if (failed && !isFetching) {
    const address = api.defaults.baseURL
    return (
      <EmptyState
        title="Could not load your data"
        description={address?.includes('localhost')
          ? `Make sure the backend is running on ${address}.`
          : 'The server may still be waking up. Try again in a moment.'}
        action={{ label: 'Try again', onClick: () => queryClient.refetchQueries({ type: 'active' }) }}
      />
    )
  }
  return (
    <div role="status">
      <LoadingSpinner />
      <SlowServerNote />
    </div>
  )
}
