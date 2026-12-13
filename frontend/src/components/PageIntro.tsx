// Блок «Что здесь происходит»: 2–3 предложения о текущем экране, можно свернуть.

import { Alert, Anchor, Text } from '@mantine/core'
import { IconInfoCircle } from '@tabler/icons-react'
import { useState, type ReactNode } from 'react'

export function PageIntro({ id, children }: { id: string; children: ReactNode }) {
  const key = `intro-hidden-${id}`
  const [hidden, setHidden] = useState(() => localStorage.getItem(key) === '1')
  if (hidden)
    return (
      <Anchor size="sm" onClick={() => { localStorage.removeItem(key); setHidden(false) }}>
        Что здесь происходит?
      </Anchor>
    )
  return (
    <Alert
      variant="light" color="blue" icon={<IconInfoCircle />} title="Что здесь происходит"
      withCloseButton closeButtonLabel="Скрыть"
      onClose={() => { localStorage.setItem(key, '1'); setHidden(true) }}
    >
      <Text size="sm">{children}</Text>
    </Alert>
  )
}
