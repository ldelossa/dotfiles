# Terminal themes

A shared, machine-local palette selector for WezTerm, Ghostty embedded in Macuake, and Rex on macOS.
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

The selector needs Python 3 on the machine where you run it, with no third-party packages.
The palette-following shell configuration itself does not require Python, a selected theme ID, or an installed terminal GUI on an SSH node.
WezTerm and Ghostty provide the named theme resources; no themes are downloaded at runtime.

## Usage

```sh
theme                     # usage and saved selection
theme list                # curated choices, descriptions, light/dark, aliases
theme current             # saved choice, not an assertion about live GUI colors
theme set everforest
theme set carbonfox
theme set dawnfox
theme set custom-dark
theme set custom-light
```

Tab completion supports subcommands, IDs, and aliases.
All choices are explicit palettes, including light variants.
An explicit choice remains selected when system appearance changes.
Until you select anything, WezTerm retains its existing custom light/dark appearance rules and Ghostty retains its previous defaults.
No initial palette is selected by installation or by the test suite.

### What a selection does

1. Resolve the ID or alias against `catalog.json`.
2. Update the dedicated Ghostty include when a managed local Ghostty config is present.
3. Save the canonical ID in local user state.
4. Import and select the matching palette in a running local Rex app when the Rex adapter is available.
5. Request WezTerm's normal automatic config reload by updating its main config file's timestamp, without rewriting its contents.
6. Explain that Macuake needs its existing reload control.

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
The command looks for one running local macOS Rex app and does not launch the app or server, target remote clients, or change the Remote Control setting.
If Rex is closed or live application fails, the shared selection is still saved.
Repeat `theme set <id>` when Rex is running to apply it there.
Rex manages its own light and dark appearance settings.

Rex imports Ghostty palette files from the local config or installed Ghostty or Macuake resources.
If `Everforest Dark Med` is missing, the Rex adapter uses the included Everforest Dark Medium palette exported from WezTerm.
This fallback is only for Rex and does not change Ghostty's theme lookup.

### SSH

The host terminal owns the background and palette even while its shell is on another machine.
Deploy the updated `zsh.d/zsh.sh`, `zsh.d/palette.sh`, and supporting dotfiles to the node, then open a new remote shell or source the palette file once.
Subsequent host palette switches recolor palette-relative remote output without another remote theme switch.

Running `theme` over SSH manages only the node's own config and state, never the host's settings.
It prints an SSH notice when a selection is saved.
No forwarding, terminal-control escape sequences, GUI keystroke injection, or remote reload protocol is used.
If you run a GUI terminal on that node separately, its own local config may use its own local selection.

## Inventory

| ID | Appearance | Family / variant | Aliases |
|---|---|---|---|
| `custom-dark` | Dark | Existing custom palette | `custom` |
| `custom-light` | Light | Existing custom palette | |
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
| `nightfox` | Dark | Nightfox | |
| `dayfox` | Light | Dayfox | |
| `dawnfox` | Light | Dawnfox | |
| `duskfox` | Dark | Duskfox | |
| `nordfox` | Dark | Nordfox | |
| `terafox` | Dark | Terafox | |
| `carbonfox` | Dark | Carbonfox | |

The entire seven-variant Nightfox family is included.
The two custom palettes preserve the existing foreground, background, cursor, and 16 ANSI colors.
Macuake currently forces libghostty's dark appearance branch, but choosing an explicit light theme here still works without modifying the app.

## Files and state

- `config/terminal-themes/catalog.json`: shared inventory and terminal-specific names.
- `config/terminal-themes/theme.py`: Python standard-library selector and local Rex adapter.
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
${XDG_STATE_HOME:-$HOME/.local/state}/terminal-themes/.lock
${XDG_CONFIG_HOME:-$HOME/.config}/ghostty/current-theme.conf
```

The selected ID is not tracked by Git.
The generated Ghostty include is ignored, including when `~/.config/ghostty` is a symlink into this checkout.
Writes are serialized with a local lock and use staged files plus atomic replacement.
On an ordinary state-write failure, the previous Ghostty include is restored where possible.
A failure to restore or request reload is reported explicitly rather than presented as a successful live switch.
Unexpected managed-file symlinks are refused.

To return to the prior no-selection behavior, remove only `terminal-themes/current` under your state directory and the generated `ghostty/current-theme.conf` under your config directory, then reload both terminal configurations.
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
for file in zshrc zsh.d/zsh.sh zsh.d/theme.sh zsh.d/palette.sh; do
    zsh -n "$file" || break
done
git diff --check
```

Tests use temporary HOME/XDG directories for state-changing operations.
They cover catalog validation, aliases, all Fox choices, state/permission errors, rollback, missing adapters, SSH behavior, shell completion, and palette-relative shell roles.
The Rex adapter tests mock client discovery, remote-target exclusion, and import refusal, so they never change a running app.
Headless integration tests exercise all 23 selections through the actual installed WezTerm and Ghostty CLIs when available.
They are skipped with an explicit reason on machines without those binaries.
The installed Pure and fast-syntax-highlighting integration is tested when Slimzsh is available, using an isolated cache that prevents secondary-theme downloads.

Headless tests verify config loading, selection notification timestamps, relative includes, and color contrast, but not pixels repainting in an already-running GUI.
The first user-initiated switch remains the live visual smoke test.
Macuake's reload control remains manual in this version.

## Scope

Kitty, Alacritty, Bat, Fzf, Chatblade, Neovim, K9s, Zed, Pi, and desktop themes are unchanged.
Macuake's own tab-bar styling is unchanged.
No Macuake app rebuild, new prompt framework, or third-party theme manager is required.
