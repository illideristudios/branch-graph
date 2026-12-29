import { request } from './client'

export interface Card {
  id: string
  title: string
  due: string
}

export function fetchCards(): Promise<Card[]> {
  return request<Card[]>('/cards')
}
