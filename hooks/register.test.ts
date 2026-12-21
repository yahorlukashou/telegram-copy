import { test, expect, mock, type Engine } from 'claude-code/testing'
import type { On, RenderSurface } from 'claude-code'

const tool = 'mcp__telegram-copy__preview'
const segments = [
  { text: '🔗 Title', bold: true, url: 'https://example.org/' },
  { text: '\nItalic', italic: true }, { text: '\nHidden', spoiler: true },
  { text: '🔥', customEmoji: '5240207462813765770' },
]

async function setup($: Engine, on: On, output = ['a'.repeat(32)], fail = false) {
  const calls: string[] = []
  mock.env(on, {})
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('tool.register', (_, e) => ({ value: { tool: 'mcp__telegram-copy__' + e.name } }))
  on('process.run', (_, e) => {
    const action = e.argv.at(-1)!
    const data = e.init?.stdin ?? ''
    calls.push(action + ' ' + data)
    const prepare = action === 'prepare'
    return { value: {
      exitCode: !prepare && fail ? 1 : 0,
      stdout: prepare ? 'Picker safeguards passed\n' + output.shift() + '\n' : '',
      stderr: '', isStdoutTruncated: false, isStderrTruncated: false,
    } }
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  return calls
}

async function preview($: Engine, tool_use_id: string, input = { segments }) {
  const reply = await $.tool.call({ tool, tool_use_id, ...input })
  expect(reply.result).toBeDefined()
  return { tool, tool_use_id, input, output: reply.result, isRunning: false, isErrored: false, isInterrupted: false }
}

function mount($: Engine, surface: RenderSurface, props: Awaited<ReturnType<typeof preview>>) {
  return $.ui.mount({ plugin: 'telegram-copy', surface, component: 'ToolUse', requestId: props.tool_use_id, props })
}

for (const surface of ['desktop', 'terminal', 'vscode'] as const) {
  test(surface + ' draws the formatted post and waits for clicks', async ($, on) => {
    const calls = await setup($, on)
    const ui = await mount($, surface, await preview($, 'first'))
    expect((await ui.find({ key: 'copy' }))?.props.label).toBe('Copy')
    expect((await ui.find({ key: 'send' }))?.props.label).toBe('Send')
    expect((await ui.find({ type: 'Link' }))?.props.href).toBe('https://example.org/')
    expect(await ui.find({ text: /Hidden/ })).toBeUndefined()
    await ui.press({ key: 'spoilers' })
    expect(await ui.find({ text: /Hidden/ })).toBeDefined()
    expect(calls).toEqual(['prepare ' + JSON.stringify({ segments })])
    await ui.press({ key: 'copy' })
    expect(await ui.find({ text: 'Copied' })).toBeDefined()
    await ui.press({ key: 'send' })
    expect(calls.slice(1)).toEqual(['copy ' + 'a'.repeat(32), 'send ' + 'a'.repeat(32)])
  })
}

test('revisions keep separate, immutable action pairs', async ($, on) => {
  const keys = ['1'.repeat(32), '2'.repeat(32)]
  const calls = await setup($, on, keys.slice())
  const first = await mount($, 'desktop', await preview($, 'one'))
  const last = await mount($, 'desktop', await preview($, 'two', { segments: segments.slice(1) }))
  await last.press({ key: 'send' })
  await first.press({ key: 'copy' })
  expect(calls.slice(2)).toEqual(['send ' + keys[1], 'copy ' + keys[0]])
})

test('failed actions never report success', async ($, on) => {
  await setup($, on, undefined, true)
  const ui = await mount($, 'terminal', await preview($, 'failed'))
  await ui.press({ key: 'copy' })
  expect(await ui.find({ text: /Copy failed/ })).toBeDefined()
  await ui.press({ key: 'send' })
  expect(await ui.find({ text: /Could not open draft/ })).toBeDefined()
})

test('a running preview hides the raw payload and cannot be pressed', async ($, on) => {
  const calls = await setup($, on)
  const props = await preview($, 'running')
  const ui = await mount($, 'desktop', { ...props, isRunning: true })
  expect(await ui.find({ text: /Preparing Telegram/ })).toBeDefined()
  expect(await ui.find({ key: 'send' })).toBeUndefined()
  expect(await ui.find({ key: 'copy' })).toBeUndefined()
  expect(calls.length).toBe(1)
})

test('rejects invalid build output', async ($, on) => {
  await setup($, on, ['../app'])
  const reply = await $.tool.call({ tool, tool_use_id: 'bad', segments })
  expect(reply.isError).toBe(true)
})

test('plain text fallback has no Send and preserves the entire post', async ($, on) => {
  let copied = ''
  on('ui.copy', (_, e) => {
    copied = e.text
    return { value: { isCopied: true } }
  })
  const calls = await setup($, on, ['plain'])
  const ui = await mount($, 'terminal', await preview($, 'plain'))
  expect(await ui.find({ key: 'send' })).toBeUndefined()
  await ui.press({ key: 'copy' })
  expect(copied).toBe('🔗 Title\nItalic\nHidden🔥')
  expect(calls.length).toBe(1)
})
