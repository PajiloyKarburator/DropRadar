// Термин с пояснением: подчёркнут пунктиром, при наведении — простое объяснение из глоссария.

import { ActionIcon, HoverCard, Text } from '@mantine/core'
import { IconHelpCircle } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { GLOSSARY } from '../glossary'

export function Term({ id, children }: { id: string; children?: ReactNode }) {
  const g = GLOSSARY[id]
  if (!g) return <>{children}</>
  return (
    <HoverCard width={320} shadow="md" withArrow openDelay={150}>
      <HoverCard.Target>
        <span style={{ borderBottom: '1px dashed currentColor', cursor: 'help' }}>{children ?? g.term}</span>
      </HoverCard.Target>
      <HoverCard.Dropdown>
        <Text fw={600} size="sm" mb={4}>{g.term}</Text>
        <Text size="sm">{g.text}</Text>
      </HoverCard.Dropdown>
    </HoverCard>
  )
}

// inline — значок встраивается в строку текста и не переносится отдельно от подписи
export function Help({ id, text, title, inline }: { id?: string; text?: string; title?: string; inline?: boolean }) {
  const g = id ? GLOSSARY[id] : undefined
  return (
    <HoverCard width={320} shadow="md" withArrow openDelay={100}>
      <HoverCard.Target>
        <ActionIcon variant="subtle" color="gray" size="sm" radius="xl" aria-label="Пояснение" component="span"
          style={inline ? { display: 'inline-flex', verticalAlign: 'middle', marginLeft: 2, marginTop: -2 } : undefined}>
          <IconHelpCircle size={16} />
        </ActionIcon>
      </HoverCard.Target>
      <HoverCard.Dropdown>
        {(title || g) && <Text fw={600} size="sm" mb={4}>{title ?? g!.term}</Text>}
        <Text size="sm">{text ?? g?.text}</Text>
      </HoverCard.Dropdown>
    </HoverCard>
  )
}
