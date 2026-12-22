import type { ChatLine, ReasoningLine } from '../types'
import { ChatFeed } from './ChatFeed'
import { ReasoningPanel } from './ReasoningPanel'
import { Panel } from './ui'

export function TableFeeds({
  chat,
  reasoning,
  showReasoning,
  onToggleReasoning,
}: {
  chat: ChatLine[]
  reasoning: ReasoningLine[]
  showReasoning: boolean
  onToggleReasoning: () => void
}) {
  return (
    <div className="grid gap-4 md:grid-cols-2 md:gap-5">
      <Panel>
        <ChatFeed lines={chat} />
      </Panel>
      <Panel>
        <ReasoningPanel lines={reasoning} open={showReasoning} onToggle={onToggleReasoning} />
      </Panel>
    </div>
  )
}
