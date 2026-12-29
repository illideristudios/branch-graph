import { fetchCards, type Card } from './api'

let cards: Card[] = []

export async function load(): Promise<Card[]> {
  cards = await fetchCards()
  return cards
}

export function all(): Card[] {
  return cards
}

export function replace(next: Card[]): void {
  cards = next
}
