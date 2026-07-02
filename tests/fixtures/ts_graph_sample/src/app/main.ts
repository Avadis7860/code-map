import { reticulate } from '@/lib/util'
import { HELP } from './helper'
import type { Widget } from '@/lib/types'
import { reticulate as r2 } from '@/lib'
import 'react'
import './style.css'

export async function boot(): Promise<void> {
  const mod = await import('./lazy')
  void reticulate(mod.LAZY)
  void HELP
  void r2
  const w: Widget = { id: 'x' }
  void w
}
