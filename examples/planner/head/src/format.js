import { all } from './store'

export function dueLabel(card) {
  const sameDay = all().filter((other) => other.due === card.due)
  return sameDay.length > 1 ? `due ${card.due} with ${sameDay.length - 1} more` : `due ${card.due}`
}
