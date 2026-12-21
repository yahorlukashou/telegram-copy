# Script guide

Run commands from the repository root. Use a fresh output directory outside the checkout for each post.

## Standalone preview

Save the following as `post.json` in your output directory.

```json
{"segments":[
  {"text":"Release notes","url":"https://example.org/","bold":true},
  {"text":"\n\n• "},
  {"text":"Drafts","italic":true},
  {"text":" are ready.\n• "},
  {"text":"A small surprise","spoiler":true}
]}
```

With `out` set to that directory, run the following command and open the resulting HTML file in a browser.

```sh
python3 -B scripts/portable.py "$out/post.json" "$out/preview.html" --standalone
```

## Components

- `card.py` builds the action row and the inline preview from one post.
- `build.py` validates segments and builds Mac actions. `verify.py` checks the native payload.
- `windows.py` prepares Telegram Desktop clipboard formats and builds Windows actions.
- `portable.py` renders the mobile and standalone previews.

See [the skill](../SKILL.md) for native build commands and testing precautions.
