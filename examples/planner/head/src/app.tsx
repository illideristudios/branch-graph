import React from 'react'
import { Board } from './board'
import { load } from './store'
import { sync } from './sync'

export async function start() {
  await load()
  setInterval(sync, 60_000)
  return <Board />
}
