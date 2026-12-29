import { fetchCards } from './api'
import { all, replace } from './store'

export async function sync(): Promise<number> {
  const before = all().length
  const next = await fetchCards()
  replace(next)
  return next.length - before
}
