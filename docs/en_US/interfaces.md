# 5. Interfaces [normative]

### Command line (`cli`) and web application (WebApp)

- When AT opens with no word at all, the binary brings the app itself up — the way `at-cli webapp` does — and opens the browser on it: the "Control Panel" is the WebApp, on an ephemeral port and behind a one-time token the process draws at boot. There is no Tkinter interface any more: what the person sees is the same page `at-cli webapp` serves, only opened by the binary itself, with nobody typing a port or a URL.

- Calling the binary straight from the terminal, with no word, loads this Panel in the browser. Any other parameter passed makes the program act as a `cli`. `at-cli help` (or `at-cli ajuda`) shows how to use the cli completely. `<word> help` (for example `at-cli backup help`, `at-deploy container help`) shows only that word's subtree, in the same format. And a refusal names what failed: the unknown sub-word, or the argument left over — never the group.

- The command line works for everything in AT. Any functionality it exposes, whether in the REST API (used by the WebApp frontend) or in the WebApp itself, is reachable from the command line.

- **`--json` is global** and changes only what is PRINTED: in any position on the line, the `cli` runs the word exactly as it does today — the same prompts, the same effects, the same exit codes (`0` done · `1` refused or failed · `2` usage) — and writes ONE JSON object to standard output, accents kept as they are: `{"ok", "code", "message"}`, where `ok` is `code == 0` and `message` is the text that would have been printed. The tables' format is the WebApp's, and not a second one: `list` carries `table` (the `table_payload`, with the rows the filter kept, such as `--project`), `view` and the writes (`create`, `edit`, `cancel`, `delete`) carry `record` (the row, in the page's record format); `version` carries `version` and `secret scan` carries `findings`. An error, a refusal and a wrong usage come out in the same object, with `ok` false and the same code. With no word at all the command opens the Panel, as it does without the flag, and prints no JSON. `webapp` does not wait for the end: the start object, with `url`, leaves the moment the server announces its address and the process keeps serving; on exit it prints again only if it failed.

- This wordless Panel, on `at-cli`, comes up with Forms switched off — there is no actor to prove, and it is the token, not the gate, that separates "the person" from "the machine" on the loopback door. It keeps roles that do not move and that stay off the network for being too critical for it: today the **first start**, where the Working Folder is confirmed and the first admin is created. What else draws in there — what is enabled, what is running, what is installed — is TASK-130's, born as a page.

- **The first start happens in the PAGE**, and no longer only at the terminal: in a folder with no administrator at all, the WebApp serves the form that creates the first one — name and Main Key (16+, one phrase) —, and only on the loop (§3, [Access and exposure](rules.md#access-and-exposure)). The `cli` keeps the same door, and it is this section's rule that everything of the Panel is reachable from it: `at-cli admin` asks for the name and reads the Key with no echo, and the two say the SAME strings — the form's are the catalog's `admin` block, and not a second sentence that could drift.

- `at-deploy` carries its own Panel — the sequence of §7 (`up`, `credential`, `switch`) that installs the environment, returns AT to Forms mode and reads the Main Key when the gate restarts (`at_deploy/wizard.py`) — and lost its window the same way: the sequence stays in the code, with no screen drawing it, until the screen TASK-130 brings for it too.

- The `cli` runs only locally, except when it is communicating with external APIs for the due configuration. And it is it, through the same words either Panel walks, that returns AT to Forms mode.

- Role and permission are **not** either Panel's business: that is a WebApp screen, and the friction of doing admin there does not pay off. Each Panel keeps what only it can do, off the network.

### The interpretation layer

- Natural language comes in as a **resource** of the WebApp and the `cli`, and not as a fourth surface: nothing becomes possible merely by speaking. What the person types becomes a proposal, and what they can propose is what they can already do.

- **The interpreter is deterministic, and the remote Jev is an optional reader.** What writes and what runs is code with data: the LLM helps to **write** the vocabulary, and no model runs inside AT. Jev, a remote service, only **reads** the sentence and suggests a rewrite in the vocabulary's own words; whoever resolves and executes is always the deterministic engine, and every write asks the person to confirm. AT works whole without it: with no network, no key, or Jev down nothing breaks, and the sentence falls back to the deterministic interpreter. That is what keeps AT free of any mandatory third-party token, and without a video card to understand a sentence.

- What the interpreter consults is the **vocabulary**, per language, packed into the product alongside the `i18n` blocks, because translating vocabulary and translating text are the same task. The vocabulary is dumb data: pairs of expression → canonical expression, with language and region, and nothing conditional. What depends on context is grammar, and grammar is the product's code.

- **The interpreter proposes; the core validates and writes.** One action per request while there is no batch API; the day there is one, the batch is an action, with a permission of its own. The unit of everything is the operation of the core API, and the REST API is one of the doors to it.

- **The access ceiling is what the actor may do; the risk threshold is what it may do without asking.** Every demand has a **risk**, measured by the core from what the product declares per action and per argument — never by the interpreter, because whoever asks does not assess their own risk. The **threshold** lives in the settings: below it the action runs, above it the person approves. The risk of each action is adjustable in `settings.json`, and that of an extension is accepted at the moment of installing.

- The approval arrives by notification, and the notification is **a doorbell, not a key**: the tap opens AT and the approval happens inside it, with the session in force. The credential does not live in the notification center. A job that runs on its own can be approved this way: the demand that could not run waits as a row of the `job` table (§4, Tables), the approval is a **line of its own in the audit**, with the actor and the via it came through, separate from the job that waited — and it is an act with a permission of its own, `job:approve` and `job:refuse`, which no machine actor carries.

- **The agent function is switchable**, and switching it off is taking the interpreter out of the core API: whoever does not want the language layer uses AT without it and loses nothing beyond it.

- Since the interpreter is deterministic, **the responsibility goes back to whoever asked**: a misunderstanding is our defect or a badly written sentence, and the trail says who asked. The `FAQ.md` says that in so many words, along with the advice that writing well is the best remedy.

### The WebApp application

The WebApp serves three things and nothing else: **the built page**, **the look** (`base.css`, the themes, the drawings, the hosted typefaces and the renderer) and the **JSON** the page reads. The page owns no rule — the server decides, the page draws.

**The shell and the page.** On the desktop the sidebar is a 56px rail that pushes the content (its width is not animated), with a 56px top bar and, inside `#body`, a single `.page`: it owns the margin (32px gutter, 24px up to 960px, 16px up to 640px) and the 1200px maximum width. Every screen opens with a page header (the title). No component carries an outer margin of its own.

The panel has the entries:

| entry | what it is |
|---|---|
| **Tarefas** | the **projects tree** — a project with the count of the tasks that name it, the subprojects indented, and last the **"no project"** node, which opens the tasks no project claims. A project opens a **page** carrying the tasks of its whole subtree, each row saying which subproject it came from. |
| **Biblioteca** | the tree of `prose/`, and the page of one file — read, and written in place when the server says it may be. |
| **Tabelas** | the vocabulary: every declared table, with its count. |
| **Pessoas** | the actors and the roles: who may act, with which ceiling. Only the admin opens it. |
| **Serviços** | every configured service, its state and the tokens it needs. |
| **Extensões** | the plugins found in the folder, each one's hash, the review mode and the blockers. This is where one installs. |
| **Postura** | the security grade, function by function, and **which functions are stopping it from rising**. |
| **Configurações** | the foot of the panel: the language, the theme, the motion, the risk threshold and the adjustments the core API exposes. |

**There is no separate "Projetos" entry.** The Tarefas fold *is* the projects tree: a project is a scope of tasks, and the tree is how one reaches them — a second line would be the same door with another name.

- **The drawings, the typefaces and the renderer are served BY NAME**, through `/icons/<name>` and `/vendor/<key>`. Nothing is embedded as `data:` — the page runs under `default-src 'self'`, and an embedded drawing would simply never paint.
- **The hosted dependencies are pinned**: `vendor/manifest.json` names the package, the version and the sha256 of every file, and the server checks the hash against what was installed (§3, External dependency).
- **The theme is a LOOKUP, never a path**: an id that names no theme falls back to the default, so a query string can never reach a file the registry does not name.

#### People: where the ceiling is moved

The **People** entry holds the two system tables of the access ceiling, each row opening its own screen. Nothing here is free text: the permission is `objeto:ação` over a **closed list**, and what a person picks is picked from it.

- **The `role` screen draws the closed list as checks** — the objects, and the actions each one accepts — and writes the set back through the table route the `cli` already walks. A role that names a permission the catalogue does not have **does not take AT down**: §4's saying is drawn on the screen, beside the role, until somebody takes it out.
- **The `actor` screen is where a machine's credential is minted.** A token is not something a person types, so AT draws it, the row keeps the derivation and the token is shown **once** — it is never read back. The same screen gives a machine a new token, which is what a lost or leaked one costs, and **revokes** it: the row stays, because an actor is the name the audit will carry, and the door simply stops opening.
- **None of it is a second rule.** The screens are reachable by whoever carries the permission — the administrator's role carries the whole catalogue by construction — and everyone else is refused by the server, in the server's words.

#### Design System and themes

- The Design System is the LLM's development. Gradual growth of components.

- Theme support is a structural part of AT. Several themes help me test the strength of the Design System over different views. At the same time they make me happy to use the system. Theme PRs are welcome, but they are entirely subject to my personal judgement and I will be glad to share my terrible taste if I do not want to accept a PR. But do not be shy!

- **Type by role, one interface family**: Nunito Sans (hosted) is the only interface family, with the system mono stack for code (`--font-mono`); Quicksand leaves the interface. The scale is `--type-caption` 12, `--type-body-sm` 13, `--type-body` 14 (the body of the whole interface), `--type-body-lg` / `--type-title` 16, `--type-page` 20 and `--type-display` 28; weights are 400, 500 and 600, and a block title is 16/600. `base.css` has no literal font size (only the `.caret` glyph's `font-size: 0`); the frozen themes keep their own `--font-sans` and `--font-display`.
- **The brand in the WebApp is the official art of the 2026 identity, and the ink follows the surface**: the panel, the entrances (login and first run) and the folder dialog show `AT_LogoPrincipal_1.svg` on the dark side and `AT_LogoPrincipal_2.svg` on the light side, declared by the theme as `--brand-logo` — the whole logo, which already carries the name, and a screen reader reads it from the `aria-label`. The rail (the 56px panel) keeps the symbol alone (`--brand-mark`). Nothing is redrawn or recoloured: the files are copies of the arts. The PWA icons are the symbol on `#f6f1ff` (192, 512 and the maskable with the symbol in the central 80%), the `apple-touch-icon` is the same drawing, the tab uses the identity's `favicon-32.png`, and Authelia keeps reading `icon-192.png`. The arts are MIT, like the code; the name is not (`TRADEMARK.md`).
- **Text has three roles, and only three**: `--text-primary`, `--text-secondary` and `--text-tertiary`. Every theme declares all three, and each one's contrast holds on **every** surface of the theme (light: 15.6 / 9.2 / 6.1 at the worst; dark: 16.3 / 8.2 / 6.4). No text uses a border colour, and `test_design.py` computes these ratios straight from the theme's hex values. The text of a state (`--success-text`, `--warning-text`, `--danger-text`, `--info-text`) is distinct from the state's fill (`--success` etc., for bars and dots) and reads on its `-soft` ground at 4.5:1 or better.

- **Controls share one height**: `--control-h` (36px; 44px on a coarse pointer) applies to `.btn`, `.input` and `select`, so a field and a button on one line align. `.btn` has `-sm`/`-lg` sizes and a `-desktop` variant; the field is a single block (`.input` plus the form, dialog and popover families); `.check` and `.radio` are drawn by the system, with no native checkbox; and focus is one, `--focus-ring`.

- **Motion uses only `opacity` and `transform`**, as tokens: `--dur-1..4` (80, 120, 180 and 240ms) and `--ease-enter`, `--ease-exit`, `--ease-move`. Everything that enters also leaves (popover, dialog, scrim, toast and hint have an exit animation, shorter than the entrance); a screen change is a fade (`<Transition mode="out-in">` over the page only, never the `nav`); the switch and the bars animate by `transform`, and every control's hover and focus has a transition. The one declared exception is `.foldable`. Under `prefers-reduced-motion` everything is instant.
- **Density and empty state.** Density is a preference of this browser (`at.density`, like motion), chosen in Settings > Appearance: comfortable (default, 46px table rows) or compact (36px, 32px controls on a fine pointer). It lives in `html[data-density="compact"]` in `base.css`, which only overrides the `--density-*`, `--cell-pad*` and `--control-h` tokens; `boot.js` applies it before first paint. Every empty state of orphans, project, reminders and notes is the `EmptyState` component (icon, title, one line of text and the action, already visible on screen).

- **The specimen (`/design`).** An internal page that shows every token and component of the system (text roles, type scale, colour ramps, buttons, inputs, check and radio, state chips, cards, table, popover, dialog, toast, empty state, density) on the theme and side worn, with the theme, side and density switchers on top. It has an address and no row in the panel; `base.css` keeps its comments under 10% of its lines, so the system is reviewed there and not screen by screen.

- The theme holds for the whole WebApp, **the login screen included**: there is no page of AT that escapes the Design System, and the entrance is the first impression it has to make.

- The Authelia portal is **not** an AT screen, and there is no way to dress it with the Design System: Authelia accepts a logo, a favicon, translated texts and one of four palettes, and nothing beyond that. What the AT writes into the `asset_path` is `logo.png`, `favicon.ico` and, under `locales/en` and `locales/pt-BR`, only the title (`Login - AT · {{authelia}}` / `Entrar - AT · {{authelia}}`): Authelia requires `{{authelia}}` in every text, so its name stays and the AT sits beside it. So its theme stays as neutral as possible, and the `FAQ.md` says whose screen that is — educating about what the person is actually using is part of the product.

#### Templates

- AT uses `Vue`. As much as I dislike using many external dependencies because of the Supply Chain risk, and as much as most of that comes from JavaScript libraries, I like `Vue`. I find it a valid loss for the template management it brings. Even though I am not writing that code, it does not please me to see the LLM creating individual JavaScript files for pages. It hurts my legibility and I am very much in favor of good legibility.

#### TypeScript and frameworks

- AT's WebApp is written in TypeScript and _transpiled_ using `ViteJS`. The TypeScript is well written, respecting modules and domains, making human management easier.
