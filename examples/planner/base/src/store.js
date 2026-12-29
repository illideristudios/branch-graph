import { fetchCards } from './api'

let cards = []

export async function load() {
  cards = await fetchCards()
  return cards
}

export function all() {
  return cards
}
