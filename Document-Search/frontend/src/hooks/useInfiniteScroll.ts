import { useEffect, useRef } from 'react'

export function useInfiniteScroll(enabled: boolean, loadMore: () => void) {
  const sentinel = useRef<HTMLDivElement>(null)
  const latest = useRef(loadMore)
  useEffect(() => { latest.current = loadMore }, [loadMore])

  useEffect(() => {
    const target = sentinel.current
    if (!enabled || !target || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) latest.current()
    }, { rootMargin: '200px' })
    observer.observe(target)
    return () => observer.disconnect()
  }, [enabled])
  return sentinel
}
