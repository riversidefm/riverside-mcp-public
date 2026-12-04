---
name: studio-prep
description: Use when the user wants to import or paste a prep doc, outline, run of show, or talking points into the teleprompter script of a Riverside studio, or to read, replace, or add to that script before a recording. Host only. Not for finding recordings or transcripts (see content-discovery), and not for editing a recorded video (see video-editing).
---

# Studio prep

Puts a prep doc into the teleprompter script of a Riverside studio. The tools
carry the `studio_` prefix, and only a host of the studio can call them.

| Tool | Purpose |
|---|---|
| `studio_get_script` | Read the script that a studio, or one of its events, loads |
| `studio_set_script` | Write that script |

**The live tool schemas are the authority.** Read the schema, then call.

## Steps

1. **Find the studio slug.** If the user did not give it, call
   `platform_list_studios` and take the `slug` of the studio they name. If more
   than one studio fits, ask. Never pass a studio id, a recording id, or a take
   id as the slug.
2. **Read what is there.** Call `studio_get_script` with the slug. If a script
   is saved, show the user its `plainText`, so nothing is overwritten by
   surprise. If the answer has an `eventId` that is not null, that script
   belongs to that event.
3. **Write the script.** Call `studio_set_script` with the slug and exactly one
   of:
   - `text`: plain text. Each line becomes one paragraph. Text in square
     brackets shows on the prompter as a cue, not as words to read.
   - `html`: prompter HTML, the same shape as `script.text` in the answer of
     `studio_get_script`. Use it to keep headings, lists, and bold text. To
     change part of a saved script, edit that HTML and pass all of it back.

   Pick a `mode`:
   - `replace` (the default) overwrites the saved script. If a script is
     already saved, ask the user before you replace it.
   - `append` adds the new paragraphs after the saved script. Each call adds
     them again, so call it once.
4. **Pick where it goes.**
   - `scope` set to `studio`, with no `eventId`: writes the studio default
     script, which the studio loads when it opens with no event. Use it only
     when the user asks to change the studio itself. It is refused while the
     studio records or streams.
   - An `eventId`: writes the script of one scheduled event, once event prep is
     enabled for the studio. The studio default does not change. The `eventId`
     is the 24-character hex id of an event of this studio. Take it from the
     user or from the prep handoff, and never guess it.
   - Neither: while event prep is not enabled, this writes the one script of
     the studio. While it is enabled, the tool refuses and asks for an
     `eventId`.

   Never send an event's script (a read with an `eventId` that is not null) as
   the `html` of a `studio` scope write.
5. **Report.** The tool returns the saved HTML as `script`. Tell the user where
   it was saved: the studio default, or which event.

## When a call fails

- **Not a host:** say that only a host of the studio can change its script. Do
  not retry.
- **Input refused** (too long, a tag the prompter does not support, both or
  neither of `text` and `html`): show the message, fix the input, and call once
  more. Nothing was saved.
- **Refused while recording or streaming:** ask the user to try again after the
  session ends.
