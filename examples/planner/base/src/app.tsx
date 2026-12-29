import React from 'react'
import { Board } from './board'
import { load } from './store'

export async function start() {
  await load()
  return <Board />
}
