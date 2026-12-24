# Terminal themes

A host-side selector for WezTerm, Ghostty embedded in Macuake, Rex on macOS, and native Neovim schemes.
Pure and fast-syntax-highlighting use the terminal's palette, so local and SSH shells follow its colors without separate named shell themes.

## Setup

From this dotfiles checkout, install only the new config-directory link:

```sh
make "$HOME/.config/terminal-themes"
```

The existing WezTerm, Ghostty, `~/zsh.d`, and `~/.zshrc` links should already point to this repository.
If those links are not installed on another machine, use the repository's existing linking targets as appropriate.
Do not run `make all` just to install the selector.
If you use `XDG_CONFIG_HOME` somewhere other than `~/.config`, link the relevant config directories there instead; the repository Makefile itself uses `~/.config`.

Open a new Zsh session to load the command, completion, and palette policy.
To enable them in an existing Zsh session instead:

```zsh
source ~/zsh.d/theme.sh
source ~/zsh.d/palette.sh
```

The selector needs Python 3 on the machine where you run it and on Macs receiving Rex palettes, with no third-party packages.
The palette-following shell configuration itself does not require Python, a selected theme ID, or an installed terminal GUI on an SSH node.
WezTerm and Ghostty provide the named terminal resources.
Neovim's existing MiniDeps setup installs missing editor plugins when Neovim starts, not during `theme set`.

## Usage

```sh
theme                     # usage and saved selection
theme list                # curated choices, descriptions, light/dark, aliases
theme current             # saved choice, not an assertion about live GUI colors
theme pick                # local previews; Enter applies once everywhere
theme sync                # resend to editors and attached hosts' Rex apps
theme doctor              # inspect adapters, Rex host IDs, and saved editor IDs
theme hosts               # list exact Rex labels accepted by theme exclude
theme exclude 'Rex host label'  # skip both Rex palette and editor delivery over Rex
theme exclusions          # list exclusions and stable server host IDs
theme include 'Rex host label'  # remove the saved exclusion; then run theme sync
theme set everforest
theme set carbonfox
theme set dawnfox
theme set github-dark-dimmed
theme set github-light-high-contrast
theme set custom-dark
theme set custom-light
```

Tab completion supports subcommands, IDs, and aliases.
All choices are explicit palettes, including light variants.
An explicit choice remains selected when system appearance changes.
Until you select anything, WezTerm retains its existing custom light/dark appearance rules and Ghostty retains its previous defaults.
No initial palette is selected by installation or by the test suite.

### Live picking

Run `theme pick` in an interactive host terminal with fzf installed (tested with 0.55.0).
If you have no saved theme yet, first use `theme set nord` or another starting ID.
The current theme comes first.
Filter by typing, then move with the arrow keys or Ctrl-N/Ctrl-P.
Focusing a result previews it locally after 150 ms without another focus event.
Rapid navigation coalesces to the last focused row instead of applying every intermediate theme.
Local previews change the saved selection, local Rex palette and local Neovim selection, and request the normal WezTerm reload.
Macuake still requires a manual reload to show its terminal palette.
**Enter** immediately applies the selected row locally and broadcasts it once to eligible remote accounts, without waiting for a pending debounce.
**Escape** or **Ctrl-C** discards pending previews and restores the starting theme locally only.
Picker errors also restore locally and never broadcast a restoration to remotes.
Remote palettes and Neovim selections are untouched while browsing or cancelling.
The picker holds the selection lock while open, so finish picking before using `theme set` or `theme sync` in another shell.

There is no remote preview queue or background delivery worker.
The accepted selection is sent synchronously, with independent host deliveries still running in parallel.
Restoration uses the host's original saved ID, not an individual snapshot of every editor or terminal.
If a host is unavailable when accepting, use `theme sync` once it reconnects.
A forced process kill or machine crash can leave the last applied local preview selected.
Simultaneous explicit selections from different sending machines are still last-writer-wins; atomic state writes prevent partial files, not stale deliveries.

### Sync and diagnostics

Run `theme sync` on the host to resend the saved ID to local and connected remote editors and to eligible remote Rex apps, without reimporting the local Rex palette or reloading WezTerm.
This is manual, not an automatic connection hook.
Run `theme doctor` to validate the catalog, inspect terminal configuration and fzf availability, compare editor IDs, and see the stable IDs of Rex hosts.
The same SSH and Rex eligibility rules apply as for selection.
Doctor invokes the receiver's read-only `--status` operation and does not write theme state.
It can contact configured Rex hosts and use a temporary detached block just like sync.
A mismatch or failed check produces a nonzero status.
A matching ID is not a guarantee that a GUI repainted or an editor successfully loaded a plugin.

### Delivery graph

Interactive `theme set`, `theme sync`, and the final picker apply show an ASCII network graph with a computer for each reached account.
Each adapter reports its own result: palette applied, editor selection saved, reload requested, manual reload needed, skipped, or failed.
Successful editor writes are retained in the graph even if the separate Rex palette import fails.
Excluded hosts and delivery failures remain visible instead of being counted as successes.
Piped output, `TERM=dumb`, and fzf's internal preview log retain the existing plain messages without session discovery.
The graph uses palette-relative ANSI status colors; set `NO_COLOR` to disable color without disabling the graph.
Narrow terminals use a compact tree and wrap long labels and diagnostics.

Session branches are a best-effort snapshot of placed Rex terminal panes on the same server account.
Discovery subscribes only the short-lived CLI connection and reads session views and process metadata, without selecting a GUI session, opening panes, capturing terminal contents, sending input or contacting Neovim.
Only executable names or paths identifying `nvim` count as detected editors, not session labels or command arguments.
Each host is checked against its stable ID, with at most 16 sessions, 64 inspected panes, and a two-second Rex request timeout.
Unavailable or limited discovery is shown as such and does not fail theme delivery.
Non-Rex editors, detached blocks and editor processes outside the reported terminal process chain are not enumerated.
A detected editor is not proof of a loaded scheme or a completed repaint.
The graph shows delivery edges from the sender, not the underlying SSH or network routing.
No update to a remote theme receiver is needed just for graph discovery: Rex runs the read-only script supplied by the sender.

### What a selection does

1. Resolve the ID or alias against `catalog.json`.
2. Update the dedicated Ghostty include when a managed local Ghostty config is present.
3. Save the canonical ID in local user state.
4. Import and select the matching palette in a running local Rex app when the Rex adapter is available.
5. Write the local Neovim selection and deliver the same ID to eligible remote accounts, including a palette import on attached Mac Rex hosts.
6. Request WezTerm's normal automatic config reload by updating its main config file's timestamp, without rewriting its contents.
7. Explain that Macuake needs its existing reload control.

In Macuake, use **Settings > Terminal Appearance > Reload Config**.
Existing shells and panes are preserved.
Changing the saved choice does not itself prove that every open terminal has reloaded.
The command therefore distinguishes saved configuration, a WezTerm reload request, and the pending Macuake reload.
WezTerm's Lua integration also watches the selection and catalog files.
The timestamp notification covers first selection and atomic replacement of the state file without depending on a watcher following a replaced inode.

The local terminals share one selection regardless of which terminal invokes the command.
Their ports of a palette family can differ slightly in exact RGB values.
If a terminal's managed config is absent, that adapter is skipped rather than creating an unrelated config.
If no adapter applies the selection, it is saved locally only and the command reports that no terminal was changed.

### Rex

Link `config/rex` using the repository's normal config links, put `rex` on `PATH`, and enable **Remote Control** in the Rex app if you want `theme set` to switch its palette.
The local import targets one running macOS Rex app and does not launch the app or change the Remote Control setting.
By default, an attached Mac host also imports the palette in its own Rex app, not in viewer apps connected from other devices.
One import covers every session displayed in that app.
The receiver checks the local process behind each candidate Unix peer and skips the import if it cannot identify exactly one running `Rex.app` for the account.
On each receiving Mac, update the checkout behind the `config/terminal-themes` link, ensure `python3` and `rex` are on the server account's `PATH`, and enable **Remote Control** in its local Rex app.
Receiving does not require replacing the Mac's Rex config.
A remote import does not rewrite `terminal-themes/current` or change that host's WezTerm or Ghostty config.
If Rex is closed or live application fails, the sender's selection is still saved.
Repeat `theme set <id>` for the local app or `theme sync` for remote apps once Rex is running.
Rex keeps separate light and dark themes and imports a palette into the slot matching its appearance.
Each import therefore also sets Rex's **Color Scheme** to the theme's mode, so an explicit light choice shows while macOS is dark, and vice versa.
Rex then no longer follows the system appearance; set **Settings > Interface > Appearance > Color scheme** back to Auto to restore that.
A receiving Mac pins its appearance only once its own checkout includes this change.

Run `theme hosts` on the sending machine to list exact labels from Rex's configured host list without probing individual hosts.
Use `theme exclude '<exact Rex host label>'` to skip both Rex palette and Neovim delivery over Rex to that host.
The command resolves the label to the server's stable host ID, so alternate labels for the same server cannot bypass the exclusion.
You can pass the stable ID from `theme doctor` instead, including when that host is offline.
`theme exclusions` lists the saved entries, and `theme include '<saved label or host ID>'` removes one.
Changes apply to future sends and do not undo already applied themes.
Plain SSH delivery uses its existing rules and is not affected by Rex exclusions.

Rex imports Ghostty palette files from the local config or installed Ghostty or Macuake resources.
If `Everforest Dark Med` is missing, the Rex adapter uses the included Everforest Dark Medium palette exported from WezTerm.
This fallback is only for Rex and does not change Ghostty's theme lookup.

### SSH

The host terminal owns the background and palette even while its shell is on another machine.
Deploy the updated `zsh.d/zsh.sh`, `zsh.d/palette.sh`, and supporting dotfiles to the node, then open a new remote shell or source the palette file once.
Subsequent host palette switches recolor palette-relative remote output without another remote theme switch.

Running `theme` over SSH manages only the node's own config and state, never the host's settings.
It prints an SSH notice when a selection is saved.
Shell colors need no messages or reload protocol.
Neovim uses the separate opt-in-by-setup paths below.
If you run a GUI terminal on that node separately, its own local config may use its own local selection.

### Neovim

Use the same checkout on each participating machine, including `config/ghostty/themes` for the two custom palettes.
Link `~/.config/nvim` and `~/.config/terminal-themes` on each machine, or use the equivalent `$XDG_CONFIG_HOME` paths.
Update the checkout on both ends, then restart existing editors once to load the watcher.
Only the host selector needs Python 3.
The receiver uses Bash and standard Unix utilities, not Python, a Neovim CLI or a running editor.
On the Mac, disable **Settings > Terminal > Colors > Force Theme Palette for Text** to preserve RGB syntax colors.
The dotfiles preferences action now disables that setting, but reapplying the entire action also changes other preferences and imports Nord.

The host and both remote transports invoke `bash …/terminal-themes/write-nvim-theme.sh <canonical-id>` for Neovim.
It checks the ID against the receiving catalog, then atomically replaces the local `terminal-themes/nvim` file in the state directory.
The editor writer itself never changes a terminal palette or forwards an update.
The state directory must be the same for the receiving command and the editor on that machine.
No file is shared between machines.

Each editor watches the directory through libuv, not the file inode replaced by the writer.
It reads the latest ID after a burst of notifications and checks again on focus and resume in case an event was missed.
No polling, editor socket discovery or per-editor RPC is involved.
This covers editors launched by Rex session restore or a program invoking Neovim directly as well as shell aliases.
`Neovim: Rex louis@linux: saved carbonfox.` confirms the remote write, not that every editor has repainted.
Scheme load errors appear in the affected editor.
Use `:lua require("terminal_theme").reload()` to retry a scheme in that editor.

The most recent selection wins across all sessions of that account, even sessions from another laptop.
New editors read `terminal-themes/nvim`, falling back to `terminal-themes/current` from older installations, then the existing desktop light/dark preference if neither exists.
The catalog names the native scheme alongside `mode`; the two custom choices use mini.base16 with the original Ghostty accents.

**Rex remote hosts:** When the sender detects a managed local Rex app, the selector queries the configured `rex hosts` entries using `rex -S`.
Discovery can contact servers even if no session is attached, using Rex's own transport (including SSH for `ssh://` entries).
Only non-excluded servers with a connected Mac app matching the sender's label and an attached session receive the helper.
Keep client labels unique and consistent between servers.
One detached block per stable server ID writes Neovim state and, on macOS, separately attempts the palette import, without opening a tab, moving focus or sending text to a pane.
Rex captures the helper summary or error before closing that block.
Linux Rex hosts still only need the Bash editor writer.

**Ordinary SSH:** Open a new local Zsh or source `~/zsh.d/ssh.sh` and reconnect using `ssh [user@]host` or `s [user@]host`.
Only interactive logins with an existing OpenSSH control socket at switch time participate.
Check `ssh -G HOST | grep '^controlpath '` and `ssh -O check HOST` if unsure.
These dotfiles do not enable multiplexing; without a configured socket, shell colors still follow the terminal but the remote editor will not receive a new ID via plain SSH.
The wrapper recognizes simple logins and common separate options such as `-p 2222`, `-l user` and `-J jump`.
Remote commands, unsupported argument forms and noninteractive invocations bypass registration.
The wrapper records only the expanded socket path while the login is open.
Updates use that socket with config disabled and a failing proxy command, never a fallback login.
No Neovim socket is forwarded.

**Smoke test:** Leave an editor in Insert mode on the Mac, a remote Rex server and a multiplexed SSH host.
From another local shell run `theme set nightfox`, `theme set carbonfox`, then `theme set dawnfox`.
Check that all three editors change without losing input mode or focus.
Use `:echo g:colors_name` and `:set background?` to confirm `dawnfox` and `light` in each editor and a new one.
After connecting a previously offline host, run `theme sync` to push the latest choice.

## Workstation

Run `theme pick` and type `workstation` to compare five original dark schemes inspired by 1990s workstations.
For an editor-only preview, try `:colorscheme workstation-ibm` in Neovim.
This does not write a selection.
Use `:lua require("terminal_theme").reload()` to return to the saved theme.

Each scheme reads the same file in `config/ghostty/themes` as the terminal adapters.
Neovim uses the existing mini.base16 integration for UI and plugin highlights, with dedicated Vim syntax, Tree-sitter, LSP and diagnostic groups in `config/nvim/lua/workstation.lua`.
Brick red marks errors, steel blue marks functions, teal marks types, and sage marks strings.

## Inventory

| ID | Appearance | Family / variant | Aliases |
|---|---|---|---|
| `custom-dark` | Dark | Existing custom palette | `custom` |
| `custom-light` | Light | Existing custom palette | |
| `workstation` | Dark | Graphite, ivory keycaps and dusty steel blue | |
| `workstation-solaris` | Dark | Blue spruce, sun-faded teal and pale sandstone | |
| `workstation-irix` | Dark | Granite slate, smoky indigo and aluminum | |
| `workstation-nt` | Dark | Deep navy, control-panel gray and file-folder yellow | |
| `workstation-ibm` | Dark | Warm charcoal, beige keycaps and muted corporate blue | |
| `monokai` | Dark | Monokai Classic representative | |
| `everforest` | Dark | Everforest Dark Medium | `everforest-dark-medium` |
| `everforest-light` | Light | Everforest Light Medium | `everforest-light-medium` |
| `nord` | Dark | Nord | |
| `gruvbox` | Dark | Gruvbox Dark | `gruvbox-dark` |
| `catppuccin-mocha` | Dark | Catppuccin Mocha | `catppuccin` |
| `catppuccin-latte` | Light | Catppuccin Latte | |
| `tokyo-night` | Dark | Tokyo Night | `tokyonight` |
| `rose-pine` | Dark | Rose Pine | |
| `rose-pine-dawn` | Light | Rose Pine Dawn | |
| `kanagawa` | Dark | Kanagawa Wave representative | `kanagawa-wave` |
| `dracula` | Dark | Dracula | |
| `one-dark` | Dark | One Dark representative | `onedark` |
| `solarized-dark` | Dark | Solarized Dark | `solarized` |
| `catppuccin-frappe` | Dark | Catppuccin Frappé |  |
| `catppuccin-macchiato` | Dark | Catppuccin Macchiato |  |
| `tokyo-night-storm` | Dark | Tokyo Night Storm |  |
| `tokyo-night-moon` | Dark | Tokyo Night Moon |  |
| `tokyo-night-day` | Light | Tokyo Night Day |  |
| `kanagawa-dragon` | Dark | Kanagawa Dragon |  |
| `kanagawa-lotus` | Light | Kanagawa Lotus |  |
| `rose-pine-moon` | Dark | Rose Pine Moon |  |
| `gruvbox-light` | Light | Gruvbox Light |  |
| `solarized-light` | Light | Solarized Light |  |
| `dracula-soft` | Dark | Dracula Soft |  |
| `monokai-pro` | Dark | Monokai Pro |  |
| `monokai-soda` | Dark | Monokai Soda |  |
| `monokai-ristretto` | Dark | Monokai Ristretto |  |
| `ayu-dark` | Dark | Ayu Dark | `ayu` |
| `ayu-mirage` | Dark | Ayu Mirage |  |
| `ayu-light` | Light | Ayu Light |  |
| `oxocarbon-dark` | Dark | Oxocarbon Dark | `oxocarbon` |
| `oxocarbon-light` | Light | Oxocarbon Light |  |
| `modus-vivendi` | Dark | Modus Vivendi |  |
| `modus-operandi` | Light | Modus Operandi |  |
| `melange-dark` | Dark | Melange Dark | `melange` |
| `melange-light` | Light | Melange Light |  |
| `sonokai` | Dark | Sonokai | `sonokai-default` |
| `sonokai-atlantis` | Dark | Sonokai Atlantis |  |
| `sonokai-andromeda` | Dark | Sonokai Andromeda |  |
| `sonokai-shusia` | Dark | Sonokai Shusia |  |
| `sonokai-maia` | Dark | Sonokai Maia |  |
| `sonokai-espresso` | Dark | Sonokai Espresso |  |
| `gruvbox-material-dark` | Dark | Gruvbox Material Dark | `gruvbox-material` |
| `gruvbox-material-light` | Light | Gruvbox Material Light |  |
| `poimandres` | Dark | Poimandres |  |
| `vague` | Dark | Vague |  |
| `github-dark` | Dark | GitHub Dark | |
| `github-dark-default` | Dark | GitHub Dark Default | |
| `github-dark-dimmed` | Dark | GitHub Dark Dimmed | |
| `github-dark-high-contrast` | Dark | GitHub Dark High Contrast | |
| `github-dark-colorblind` | Dark | GitHub Dark Colorblind | |
| `github-dark-tritanopia` | Dark | GitHub Dark Tritanopia | |
| `github-light` | Light | GitHub Light | |
| `github-light-default` | Light | GitHub Light Default | |
| `github-light-high-contrast` | Light | GitHub Light High Contrast | |
| `github-light-colorblind` | Light | GitHub Light Colorblind | |
| `github-light-tritanopia` | Light | GitHub Light Tritanopia | |
| `nightfox` | Dark | Nightfox | |
| `dayfox` | Light | Dayfox | |
| `dawnfox` | Light | Dawnfox | |
| `duskfox` | Dark | Duskfox | |
| `nordfox` | Dark | Nordfox | |
| `terafox` | Dark | Terafox | |
| `carbonfox` | Dark | Carbonfox | |

All 11 variants from `projekt0n/github-nvim-theme` are included, along with the seven Nightfox variants.
The GitHub IDs use hyphens in the CLI and underscores in Neovim, e.g. `github-dark-default` selects `github_dark_default`.
Both GitHub “Default” variants come from the plugin, not Neovim's built-in themes.
GitHub Light and Light Default share the same terminal colors in the current plugin version but select distinct editor schemes.

The `Dotfiles GitHub *` files in `config/ghostty/themes/` contain the plugin's Normal foreground/background, visual selection background and 16 terminal slots from commit `c106c9472154d6b2c74b74565616b877ae8ed31d` (see `GITHUB-LICENSE`).
Rex imports these files directly from the checkout.
WezTerm and Ghostty/Macuake read the same palettes from the linked `~/.config/ghostty/themes/` directory, even if the terminal has similarly named built-ins.
Link `config/ghostty` for WezTerm's bundled selections even if you do not use Ghostty.
The [additional palette sources](PALETTES.md) cover the 33 new choices, including all six Sonokai styles.
On each participating machine deploy the matching checkout and reopen Neovim so MiniDeps can install the eight new theme plugins before browsing.
The old macOS and Way Shell desktop scripts no longer inject Neovim commands, delete sockets or forward OS appearance changes over SSH.
No running Neovim instance is needed to apply the terminal palettes.

The two custom palettes preserve the existing foreground, background, cursor, and 16 ANSI colors.
Macuake currently forces libghostty's dark appearance branch, but choosing an explicit light theme here still works without modifying the app.

## Files and state

- `config/terminal-themes/catalog.json`: shared inventory and terminal-specific names.
- `config/terminal-themes/theme.py`: Python standard-library host selector, diagnostics and local Rex adapter.
- `config/terminal-themes/theme_picker.py`: debounced local fzf previews, acceptance and cancellation.
- `config/terminal-themes/theme_output.py`: interactive ASCII delivery graph and truthful adapter status.
- `config/terminal-themes/rex_theme_sessions.lua`: bounded read-only Rex session and editor discovery.
- `config/terminal-themes/write-nvim-theme.sh`: local and remote editor state writer.
- `config/terminal-themes/theme_transport.py` and `rex_apply_nvim.lua`: SSH and Rex delivery (editor state and remote Mac palettes).
- `config/nvim/lua/terminal_theme.lua`: startup, directory watcher, custom palettes and desktop fallback.
- `zsh.d/ssh.sh`: interactive control socket registration.
- `config/terminal-themes/rex-palettes/Everforest Dark Medium`: Rex-only fallback for Everforest Dark Medium.
- `config/wezterm/terminal_theme.lua`: read-only WezTerm selection and palette-derived chrome.
- `config/ghostty/config`: one optional `config-file = ?current-theme.conf` include.
- `config/ghostty/themes/Dotfiles Custom Dark` and `Dotfiles Custom Light`: custom fallback palettes.
- `zsh.d/theme.sh`: command wrapper and completion.
- `zsh.d/palette.sh`: Pure roles and in-memory fast-syntax-highlighting policy.
- `zsh.d/default.ini`: inactive legacy reference, not the active policy.

Runtime locations:

```text
${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/current
${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/nvim
${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/connections/ssh-*
${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/rex-exclusions.json
${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/.lock
${XDG_CONFIG_HOME:-$HOME/.config}/ghostty/current-theme.conf
```

The selected ID is not tracked by Git.
The generated Ghostty include is ignored, including when `~/.config/ghostty` is a symlink into this checkout.
The host selector serializes its writes with a local lock.
The Bash writer uses a same-directory temporary file and atomic rename, so independent receivers never expose partial contents.
On an ordinary state-write failure, the previous Ghostty include is restored where possible.
A failure to restore or request reload is reported explicitly rather than presented as a successful live switch.
Unexpected managed-file symlinks are refused.

To return to the prior no-selection behavior, remove `terminal-themes/current` and `terminal-themes/nvim` under your state directory and the generated `ghostty/current-theme.conf` under your config directory, then reload both terminal configurations.
Do not remove `catalog.json` or the main Ghostty/WezTerm config files.
Alternatively, keep the selector enabled and choose `custom-dark` or `custom-light` as a fixed fallback.

## Shell color policy

Pure retains its layout, timestamps, shell-level/container markers, and keymaps.
Path/navigation use blue/cyan, success uses green, errors use red, and Git changes use magenta/yellow.
Secondary text uses terminal default foreground instead of fixed 256-color grays.
Comments use default foreground plus italics instead of black-on-dark text.

Fast-syntax-highlighting's primary and nested command-substitution styles use an in-memory `dotfiles` prefix.
This avoids its cached secondary theme reintroducing fixed colors such as foreground 113 or background 18.
No `fast-theme` cache or external plugin source file is rewritten by this policy.
A new shell loads the policy once; subsequent terminal palette switches do not require a shell restart.

## Validation

From the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s config/terminal-themes/tests -v
bash -n config/terminal-themes/write-nvim-theme.sh
for file in zshrc zsh.d/zsh.sh zsh.d/theme.sh zsh.d/palette.sh zsh.d/ssh.sh; do
    zsh -n "$file" || break
done
git diff --check
```

Tests use temporary HOME/XDG directories for state-changing operations.
The editor tests use disposable headless processes without the socket alias with installed MiniDeps plugins, a fake SSH executable, and mocked remote transports.
They never run a command on a remote machine or change a running Rex app.
They cover catalog validation, aliases, all Fox choices, state/permission errors, rollback, missing adapters, SSH behavior, shell completion, and palette-relative shell roles.
The Rex tests mock client discovery, alias deduplication, host exclusions, and import refusal, so they never change a running app.
With the GitHub Neovim plugin installed, the headless editor test compares all 11 native schemes against their bundled foreground, background and 16 ANSI slots.
Picker tests exercise focus-event debounce, immediate acceptance, pending-preview cancellation, local restoration and exactly one remote broadcast on Enter without targeting real applications.
Graph tests cover isolated interactive integration, partial delivery failures, discovery failures, ANSI safety, width handling and plain-output compatibility.
Lua discovery tests mock Rex APIs, including the subscription required to read multiple sessions, and reject non-read-only calls.
Headless integration tests exercise all 72 selections through the actual installed WezTerm and Ghostty CLIs when available.
They are skipped with an explicit reason on machines without those binaries.
The installed Pure and fast-syntax-highlighting integration is tested when Slimzsh is available, using an isolated cache that prevents secondary-theme downloads.

Headless tests verify config loading, selection notification timestamps, relative includes, and color contrast, but not pixels repainting in an already-running GUI.
The first user-initiated switch remains the live visual smoke test.
Macuake's reload control remains manual in this version.

## Scope

The picker uses fzf without changing its global settings.
Kitty, Alacritty, Bat, Chatblade, K9s, Zed, Pi, and desktop palettes are unchanged.
Macuake's own tab-bar styling is unchanged.
No Macuake app rebuild, new prompt framework, or third-party theme manager is required.
