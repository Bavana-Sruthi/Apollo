# How ELSEWHERE looks and why

An observatory at night, and in it an instrument somebody built by hand and has looked after since. It is not a dashboard: it
does not show off what it can measure, it shows what was found.

## What was there

The first interface was a cyanotype chart, an enamelled console and a paper journal. Each was good and none knew of the others.
Kept: the chart, the engraved type, the sigils, the paper. Changed: one night sky behind everything, brass instead of orange, one
set of controls instead of one in each component, and eight equal buttons became a rail in the order they are needed.

## Colour

Defined once, in `app/globals.css`. Contrast is measured by `npm run contrast`, which fails below 4.5 for text and 3 for lines that matter.

| Name | Value | For |
|---|---|---|
| `night` | `#0c1424` | the sky, behind everything |
| `deep` | `#070c17` | wells: address field, tab bar |
| `panel` | `#131d30` | the instrument itself |
| `raised` | `#1d2a42` | what lies on it, or is pointed at |
| `rule` | `#3d4c68` | engraved lines |
| `edge` | `#6f7f9c` | borders of things that can be used |
| `ivory` | `#ede6d6` | text |
| `faded` | `#b3b7bd` | text that can wait |
| `gold` | `#d3ad66` | the one thing to do here, what is chosen, what was found |
| `sky` | `#93b8cf` | signals, and whatever comes from elsewhere |
| `rust` | `#e79a7c` | what went wrong |
| `paper`, `soot` | `#e6e0cf`, `#2a2723` | the journal, which is an object and not part of the instrument |

Gold is rationed. If two things on a screen are filled with it, one of them is wrong.

A fictional website keeps its own colours. The instrument never tints a page, and pages, letters, the chronicle and search take the
palette of their universe.

## Type

- **IM Fell Double Pica**, italic for names and headings: whatever a person would have engraved or written.
- **Martian Mono**, small: whatever a machine reports. Numbers, addresses, states.
- Five sizes: `text-dial` 11.5 px, `text-note` 16, `text-body` 19, `text-title` 28, `text-name` 44 to 72.

## Parts (`components/ui.tsx`)

`Button` (*main*, *plain*, *quiet*), `IconButton` with a name for those who cannot see it, `Icon`, `Drawer`, `Dialog`, `Choice`, `Switch`, `Meter`. No cards,
no shadows, no blur, no gradients except the glass of the chart. Things are separated by space first, by a line second.

Icons are drawn on a 20 unit field with one 1.5 unit line, like the marks on a dial.

## Movement

Things move because something happens: the instrument hunts while it searches, a name settles when it is found, a page arrives.
Nothing moves for decoration for longer than it takes to notice it, except the two rings of the chart. Only `transform` and `opacity` are
animated. *Less movement* in the settings, or in the system, stops all of it, and nothing depends on having seen it.

## Words

The instrument speaks plainly and a little drily. It says what happened, then what can be done. It never says *AI*, *generate*, *loading* or
*oops*, never congratulates, and does not pretend: the door says that every world is invented.

## Sound

Off until somebody turns it on. Made in the browser from a few oscillators, no files: a low room tone that shifts with the universe, and small
sounds for things that happen. Nothing sounds that cannot also be seen.
