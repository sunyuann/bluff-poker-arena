import { useEffect, useRef } from 'react'
import { profileForName } from '../characters'
import { play, playVoice } from '../sound'
import type { TableViewState } from '../types'

/**
 * Plays table sounds by watching how the view state changes: cards dealt,
 * board flips, each seat's action, pots won, and (for a seated human) the
 * "your turn" ping. The first state it sees is the baseline and stays silent.
 */
export function useTableSounds(state: TableViewState, humanSeat: number | null): void {
  const prev = useRef<TableViewState | null>(null)

  useEffect(() => {
    const before = prev.current
    prev.current = state
    if (!before || before.players.length !== state.players.length) return

    if (state.handNumber !== before.handNumber) {
      if (state.handNumber > 0) {
        // Four quick card snaps: two hole cards each, heads-up feel at any size.
        for (let i = 0; i < 4; i++) window.setTimeout(() => play('deal'), i * 70)
      }
      return
    }

    const newBoard = state.board.length - before.board.length
    if (newBoard > 0) {
      for (let i = 0; i < Math.min(newBoard, 3); i++) {
        window.setTimeout(() => play('flip'), i * 110)
      }
    }

    state.lastActions.forEach((action, seat) => {
      if (!action || action === before.lastActions[seat]) return
      const kind = action.split(' ')[0]
      if (state.allIn[seat] && !before.allIn[seat]) play('allin')
      else if (kind === 'fold') play('fold')
      else if (kind === 'check') play('check')
      else if (kind === 'bet' || kind === 'raise') play('raise')
      else play('chip') // call, blinds
    })

    const potAwarded = before.pot > 0 && state.pot === 0
    if (potAwarded) {
      const winner = state.stacks.findIndex((s, i) => s > (before.stacks[i] ?? s))
      if (winner >= 0) play(winner === humanSeat ? 'win' : 'winOther')
    }

    // A new line of table talk: the speaker's animal cry. Compared by content,
    // because replays rebuild every line (and its id) on each step.
    const said = state.chat[state.chat.length - 1]
    const was = before.chat[before.chat.length - 1]
    if (said && said.seat >= 0 && (said.text !== was?.text || said.seat !== was?.seat)) {
      playVoice(
        profileForName(state.players[said.seat] ?? '', said.seat === humanSeat).animal,
        said.mood,
      )
    }

    if (state.awaiting && !before.awaiting && state.awaiting.seat === humanSeat) play('turn')
    if (state.pendingBluffSeat != null && state.pendingBluffSeat !== before.pendingBluffSeat) {
      play('bluff')
    }
  }, [state, humanSeat])
}
