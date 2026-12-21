import type { EngineInterface, Register } from 'claude-code'

const tool = 'mcp__telegram-copy__preview'
const flags = ['bold', 'italic', 'underline', 'strikethrough', 'spoiler', 'code', 'pre', 'quote', 'collapsed'] as const
const id = { type: 'string', pattern: '^[1-9][0-9]{0,18}$' }
const segment = {
  type: 'object', additionalProperties: false, required: ['text'],
  properties: {
    text: { type: 'string', minLength: 1, maxLength: 4096 },
    ...Object.fromEntries(flags.map(name => [name, { type: 'boolean' }])),
    url: { type: 'string', pattern: '^https?://' },
    language: { type: 'string' },
    mention: id, customEmoji: id, date: { type: 'integer', minimum: 1 },
  },
}
type Segment = Partial<Record<typeof flags[number], boolean>> & { text: string, url?: string }
type Card = { parts: Segment[], key: string, busy: boolean, status: string, reveal: boolean }

async function run($: EngineInterface, action: 'prepare' | 'copy' | 'send', stdin: string) {
  const python = (await $.env.get('OS')) === 'Windows_NT' ? 'python' : 'python3'
  const result = await $.process.run(
    [python, '-I', '-B', $.plugin.root + '/scripts/claude_preview.py', action],
    { stdin, cwd: $.plugin.root, timeoutMs: action === 'prepare' ? 120000 : 15000 },
  )
  if (result.exitCode !== 0 || result.isStdoutTruncated) throw new Error('Local action failed')
  // swiftc's helper policy test may also write a line to stdout.
  return result.stdout.trim().split('\n').pop() ?? ''
}

export const register: Register = on => {
  // A prepared pair belongs to one tool call. Never recover executable paths
  // or keys from model input, rendered text or a restored transcript.
  const cards = new Map<string, Card>()
  on('session.start', async ($, e, next) => {
    await $.tool.register({
      name: 'preview', title: 'Telegram',
      searchHint: 'Format a Telegram post with Copy and Send buttons',
      whenToUse: 'Use for Telegram text drafts and revisions requested with /telegram-copy.',
      description: 'Preview one formatted Telegram text post. Pass consecutive segments with literal newlines, up to 4096 UTF-16 units. Use decimal strings for mention and customEmoji IDs. Only the user can press Copy or Send. Send prepares a draft.',
      inputSchema: {
        type: 'object', additionalProperties: false, required: ['segments'],
        properties: { segments: { type: 'array', minItems: 1, maxItems: 4096, items: segment } },
      },
    })
    return next(e)
  })

  on('tool.run', { tool }, async ($, e) => {
    cards.delete(e.tool_use_id)
    try {
      const input = JSON.stringify({ segments: e.segments })
      const key = await run($, 'prepare', input)
      if (key !== 'plain' && !/^[0-9a-f]{32}$/.test(key)) throw new Error('Invalid build')
      cards.set(e.tool_use_id, {
        parts: JSON.parse(input).segments, key, busy: false, status: '', reveal: false,
      })
      return { result: key === 'plain' ? 'Preview ready. Plain text copy only on this host.' : 'Telegram preview ready. Nothing sent.' }
    } catch {
      return { deny: 'Preview failed. Check the segments, Python installation and local build tools. Nothing copied or sent.' }
    }
  })

  on('ui.render', { component: 'ToolUse' }, ($, e, next) => {
    const row = e.props
    if (row.tool !== tool || row.isErrored || row.isInterrupted) return next(e)
    const { Box, Button, Text, Link } = $.ui.resolve(e)
    if (row.isRunning) return <Text dimColor>Preparing Telegram preview…</Text>
    const card = cards.get(row.tool_use_id)
    if (!card) return next(e)
    const plain = card.key === 'plain' || e.surface === 'mobile'
    const redraw = () => $.ui.invalidate('ui.render')
    const press = async (action: 'copy' | 'send') => {
      if (card.busy || cards.get(row.tool_use_id) !== card) return
      card.busy = true
      card.status = action === 'copy' ? 'Copying…' : 'Opening Telegram…'
      redraw()
      try {
        if (plain) {
          const text = card.parts.map(p => p.text).join('')
          const result = await $.ui.copy({ text, surface: e.surface })
          card.status = result.isCopied ? 'Copied as plain text' : 'Copy unavailable'
        } else {
          await run($, action, card.key)
          card.status = action === 'copy' ? 'Copied' : 'Choose a chat in Telegram'
        }
      } catch {
        card.status = action === 'copy' ? 'Copy failed. Rebuild the preview.' : 'Could not open draft. Rebuild the preview.'
      } finally {
        card.busy = false
        redraw()
      }
    }

    return <Box flexDirection="column" borderStyle="round" paddingX={1} rowGap={1}>
      <Box flexDirection="row" columnGap={2}>
        <Button key="copy" variant="primary" label={plain ? 'Copy text' : 'Copy'} onPress={() => press('copy')} />
        {!plain && <Button key="send" label="Send" onPress={() => press('send')} />}
        {card.parts.some(p => p.spoiler) &&
          <Button key="spoilers" plain label={card.reveal ? 'Hide spoilers' : 'Reveal spoilers'}
            onPress={() => { card.reveal = !card.reveal; redraw() }} />}
        <Text dimColor>{card.status}</Text>
      </Box>
      <Text>{card.parts.map((p, i) => {
        if (p.spoiler && !card.reveal) return <Text dimColor>{p.text.replace(/[^\n]/gu, '•')}</Text>
        const prefix = p.quote && !card.parts[i - 1]?.quote ? '│ ' : ''
        const label = p.quote ? p.text.replace(/\n(?=.)/g, '\n│ ') : p.text
        return <Text weight={p.bold ? 'bold' : 'regular'} italic={p.italic} underline={p.underline || !!p.url}
          strikethrough={p.strikethrough} mono={p.code || p.pre}>{p.text.startsWith('\n') ? '' : prefix}{p.url ? <Link href={p.url}>{label}</Link> : label}</Text>
      })}</Text>
    </Box>
  })
}
