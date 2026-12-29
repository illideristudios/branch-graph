import React from 'react'
import { dueLabel } from './format.js'
import { all } from './store'

export function Board() {
  return (
    <ul>
      {all().map((card) => (
        <li key={card.id}>{card.title}, {dueLabel(card)}</li>
      ))}
    </ul>
  )
}
